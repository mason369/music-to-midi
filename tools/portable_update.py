"""Offline updater for the Windows and Linux GPU portable releases (stdlib only)."""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import errno
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import traceback
import zipfile
from pathlib import Path, PurePosixPath

WINDOWS = os.name == "nt"
SYSTEM = "Windows" if WINDOWS else "Linux"
TRANSACTION = ".MusicToMidi-update"
LANG = "zh_CN"
LOG = None


def tr(zh, en):
    return en if LANG == "en_US" else zh


def report(message):
    print(message, flush=True)
    if LOG:
        try:
            print(time.strftime("%F %T"), message, file=LOG, flush=True)
        except OSError:
            print(tr("无法继续写日志。", "Cannot append to log."), flush=True)


def roles(platform):
    root = "MusicToMidi-" + platform
    return (root + "-GPU-App", root + "-GPU-WebBackend", root + "-WebFrontend")


def linked(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 1024)


def safe_parent(root, path):
    """Never follow a directory junction, even when restoring a backup."""
    current = root
    for name in path.relative_to(root).parts[:-1]:
        current /= name
        try:
            st = current.lstat()
        except FileNotFoundError:
            break
        if linked(st) or not stat.S_ISDIR(st.st_mode) or st.st_dev != root.stat().st_dev:
            raise ValueError(
                tr("不能通过链接、挂载点或文件写入目录 ", "Unsafe directory, mount or link: ")
                + str(current)
            )


def check_name(name, platform):
    parts = name.split("/")
    if (
        len(parts) < 2
        or parts[0] not in roles(platform)
        or any(p in ("", ".", "..") for p in parts)
        or (platform == "Windows" and (":" in name or any(p.endswith((" ", ".")) for p in parts)))
        or "\\" in name
        or "\0" in name
        or parts[1].casefold()
        in {"runtime", "midioutput", "musictomidibackend.json", "musictomidifrontend.json"}
    ):
        raise ValueError(tr("清单路径无效 ", "Invalid manifest path: ") + name)


def check_link(name, target):
    path = PurePosixPath(target)
    # Linux PyInstaller libraries often have relative symlinks to other directories.
    if WINDOWS or path.is_absolute() or not target or "\\" in target:
        raise ValueError(tr("无效的链接 ", "Invalid symlink: ") + name)
    depth = len(name.split("/")) - 2
    for part in path.parts:
        depth += -1 if part == ".." else 1
        if depth < 0:
            raise ValueError(tr("链接超出安装目录 ", "Symlink outside role: ") + name)


def entry(path, cache):
    st = path.lstat()
    if linked(st):
        if WINDOWS or not stat.S_ISLNK(st.st_mode):
            raise ValueError(tr("不支持重解析点 ", "Unsupported reparse point: ") + str(path))
        return ["link", os.readlink(path)]
    if not stat.S_ISREG(st.st_mode):
        raise ValueError(tr("需要普通文件 ", "Expected regular file: ") + str(path))
    key = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
    if not st.st_ino or key not in cache:
        with path.open("rb") as fp:
            cache[key] = hashlib.file_digest(fp, "sha256").hexdigest()
    return [cache[key], st.st_size, 0 if WINDOWS else stat.S_IMODE(st.st_mode) & 0o777]


def inventory(root, platform=SYSTEM):
    items = {}
    cache = {}
    for role in roles(platform):
        folder = root / role
        if linked(folder.lstat()) or not folder.is_dir():
            raise ValueError(f"Missing or linked role: {folder}")

        def visit(directory):
            for path in sorted(directory.iterdir()):
                if not linked(path.lstat()) and path.is_dir():
                    visit(path)
                    continue
                name = path.relative_to(root).as_posix()
                check_name(name, platform)
                record = entry(path, cache)
                if record[0] == "link":
                    check_link(name, record[1])
                    path.resolve(strict=True).relative_to(folder.resolve())
                items[name] = record

        visit(folder)
    return items


def changes(old, new):
    return sorted(p for p in old.keys() | new.keys() if old.get(p) != new.get(p))


def validate(manifest):
    import re

    if manifest["format"] != 1 or manifest["platform"] != SYSTEM:
        raise ValueError(tr("更新包与本机平台不符。", "Wrong update format or operating system."))
    for tree in (manifest["old"], manifest["new"]):
        for name, record in tree.items():
            check_name(name, SYSTEM)
            if record[0] == "link":
                check_link(name, record[1])
            elif (
                not re.fullmatch("[0-9a-f]{64}", record[0])
                or record[1] < 0
                or not 0 <= record[2] <= 0o777
            ):
                raise ValueError(tr("文件清单损坏 ", "Damaged file inventory: ") + name)
        for role in roles(SYSTEM):
            if not any(p.startswith(role + "/") for p in tree):
                raise ValueError(tr("清单缺少目录 ", "Missing role in inventory: ") + role)


def running_executables():
    if not WINDOWS:
        for pid in Path("/proc").glob("[0-9]*"):
            try:
                yield pid.name, Path(os.readlink(pid / "exe"))
            except OSError:
                continue
        return
    from ctypes import wintypes as wt

    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wt.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [
        wt.HANDLE,
        wt.DWORD,
        wt.LPWSTR,
        ctypes.POINTER(wt.DWORD),
    ]
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    pids = (wt.DWORD * 32768)()
    count = wt.DWORD()
    if not ctypes.WinDLL("psapi").EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(count)):
        raise ctypes.WinError()
    for pid in pids[: count.value // ctypes.sizeof(wt.DWORD)]:
        handle = kernel.OpenProcess(0x1000, False, pid)
        if handle:
            try:
                size = wt.DWORD(32768)
                buf = ctypes.create_unicode_buffer(size.value)
                if kernel.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    yield pid, Path(buf.value)
            finally:
                kernel.CloseHandle(handle)


def ensure_idle(root, installed):
    paths = tuple(root / role for role in installed)
    for pid, exe in running_executables():
        if any(exe.is_relative_to(folder) for folder in paths):
            raise RuntimeError(
                tr("请关闭正在使用便携包的程序后重试", "Close the running application and retry")
                + f" (PID {pid}) {exe}"
            )


@contextlib.contextmanager
def exclusive(root):
    name = root / (TRANSACTION + ".lock")
    if os.path.lexists(name) and (
        linked(name.lstat()) or not name.is_file() or name.stat().st_nlink > 1
    ):
        raise ValueError(tr("锁文件异常 ", "Unsafe lock file: ") + str(name))
    with name.open("a+b") as fp:
        try:
            if WINDOWS:
                import msvcrt

                fp.seek(0)
                msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(
                tr(
                    "另一个升级程序正在运行，请等待它完成。",
                    "Another updater is running. Wait for it to finish.",
                )
            ) from exc
        yield


def verify(root, tree, label):
    cache = {}
    checked_parents = set()
    last = 0
    for i, (name, record) in enumerate(tree.items(), 1):
        if time.monotonic() - last > 3:
            report(f"{label}  {i}/{len(tree)}  {name.split('/')[-1]}")
            last = time.monotonic()
        path = root / name
        if path.parent not in checked_parents:
            safe_parent(root, path)
            checked_parents.add(path.parent)
        try:
            found = entry(path, cache)
        except FileNotFoundError:
            found = None
        if found != record:
            raise ValueError(
                tr(
                    "文件缺失、内容或权限不符，请核对起始版本，必要时重新解压完整包到新目录。",
                    "Missing or changed file or permissions. Check the source version or extract a clean full package.",
                )
                + f"\n{path}"
            )
        if record[0] == "link":
            path.resolve(strict=True).relative_to(root / name.split("/")[0])
    report(f"{label}  {len(tree)}/{len(tree)} OK")


def check_destinations(root, plan, old):
    """Probe real write/delete access. os.access alone cannot check Windows ACLs."""
    checked = set()
    for name in plan:
        path = root / name
        safe_parent(root, path)
        if name not in old and os.path.lexists(path):
            raise FileExistsError(
                tr(
                    "新增路径已被占用，请先备份并移开 ",
                    "Back up and move this conflicting file first: ",
                )
                + str(path)
            )
        if (
            WINDOWS
            and name in old
            and path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY
        ):
            raise PermissionError(errno.EACCES, tr("文件只读", "Read-only file"), str(path))
        parent = path.parent
        while not parent.exists():
            parent = parent.parent
        if parent not in checked:
            with tempfile.NamedTemporaryFile(prefix=".mtm-probe-", dir=parent):
                pass
            checked.add(parent)


def key(name):
    return hashlib.sha256(name.encode()).hexdigest()


def stage(work, archive, new, plan):
    # Distinct paths with the same digest are copied, except matching App/backend paths.
    unique = {(p.split("/", 1)[1], tuple(new[p])) for p in plan if p in new and new[p][0] != "link"}
    required = sum(record[1] for _, record in unique) + 64 * 1024**2 + len(plan) * 8192
    free = shutil.disk_usage(work).free
    report(
        tr("暂存所需 / 可用空间 ", "Staging space needed / free ")
        + f"{required/2**20:.0f} / {free/2**20:.0f} MiB"
    )
    if free < required:
        raise OSError(errno.ENOSPC, tr("可用空间不足", "Insufficient free space"), str(work))
    shared = {}
    last = 0
    with zipfile.ZipFile(archive) as payload:
        for i, name in enumerate(plan, 1):
            if name not in new:
                continue
            if time.monotonic() - last > 3:
                report(tr("正在校验增量文件 ", "Checking update data ") + f"{i}/{len(plan)}")
                last = time.monotonic()
            record = new[name]
            target = work / ("n" + key(name))
            if record[0] == "link":
                target.symlink_to(record[1])
                continue
            identity = (name.split("/", 1)[1], tuple(record))
            if identity in shared:
                os.link(shared[identity], target)
                continue
            digest, size, mode = record
            if payload.getinfo(digest).file_size != size:
                raise ValueError(tr("增量文件大小不符 ", "Wrong payload size: ") + name)
            with payload.open(digest) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output, 1024 * 1024)
            if not WINDOWS:
                target.chmod(mode)
            if entry(target, {}) != record:
                raise ValueError(
                    tr("更新包校验失败，请重新下载 ", "Invalid update data. Download again: ")
                    + name
                )
            shared[identity] = target


def rollback(root, work, old, new, plan):
    report(
        tr(
            "正在恢复升级前的文件，请勿关闭窗口。",
            "Restoring the previous files. Keep this window open.",
        )
    )
    for name in reversed(plan):
        backup = work / ("b" + key(name))
        pending = work / ("n" + key(name))
        path = root / name
        safe_parent(root, path)
        if os.path.lexists(backup):
            if name not in old or entry(backup, {}) != old[name]:
                raise RuntimeError(tr("备份校验失败 ", "Backup verification failed: ") + name)
            if os.path.lexists(path) and (name not in new or entry(path, {}) != new[name]):
                raise RuntimeError(
                    tr(
                        "升级期间文件被修改，请保留备份 ",
                        "File changed during update. Keep backups: ",
                    )
                    + name
                )
            os.replace(backup, path)
        elif name not in old and not os.path.lexists(pending) and os.path.lexists(path):
            if entry(path, {}) != new[name]:
                raise RuntimeError(tr("新增文件已被修改 ", "New file changed: ") + name)
            path.unlink()
    verify(root, old, tr("检查恢复结果", "Checking restored files"))
    (work / "applying").unlink()
    report(tr("已恢复原版本。", "Previous version restored."))


def cleanup(work, plan):
    # Only discard files belonging to this specific transaction. Keep the marker
    # until all backups are gone so even an interruption during cleanup is safe.
    expected = {prefix + key(p) for p in plan for prefix in ("b", "n")}
    for path in work.iterdir():
        if path.name in expected:
            path.unlink()
    for marker in ("applying", "verified", "owner"):
        (work / marker).unlink(missing_ok=True)
    work.rmdir()


def transact(root, work, old, new, plan, installed, archive, owner):
    work.mkdir()
    with (work / "owner").open("xb") as fp:
        fp.write(owner)
        fp.flush()
        os.fsync(fp.fileno())
    try:
        stage(work, archive, new, plan)
        ensure_idle(root, installed)
        report(tr("正在安装，完成前请勿启动程序。", "Installing. Do not launch the app yet."))
        (work / "applying").touch(exist_ok=False)
        last = 0
        for i, name in enumerate(plan, 1):
            if time.monotonic() - last > 3:
                report(f"{i}/{len(plan)}  {name}")
                last = time.monotonic()
            path = root / name
            safe_parent(root, path)
            if name in old:
                os.replace(path, work / ("b" + key(name)))
            if name in new:
                if os.path.lexists(path):
                    raise FileExistsError(str(path))
                path.parent.mkdir(parents=True, exist_ok=True)
                os.replace(work / ("n" + key(name)), path)
        for name in old.keys() - new.keys():
            if os.path.lexists(root / name):
                raise RuntimeError(tr("旧文件仍被占用 ", "Obsolete file still present: ") + name)
        verify(root, new, tr("核对新版文件", "Verifying installed files"))
        (work / "verified").touch(exist_ok=False)
    except BaseException:
        if (work / "applying").exists() and not (work / "verified").exists():
            try:
                rollback(root, work, old, new, plan)
            except BaseException as exc:
                raise RuntimeError(
                    tr(
                        "恢复尚未完成。保留此目录，关闭占用程序并重新运行同一升级包。",
                        "Restore interrupted. Keep this folder, close the app and run the same update again.",
                    )
                    + f"\n{work}\n{exc}"
                ) from exc
        cleanup(work, plan)
        raise
    cleanup(work, plan)
    # No recursive removal of installed directories, including unknown user content.
    obsolete = {
        p
        for name in plan
        if name not in new
        for p in (root / name).parents
        if p.is_relative_to(root) and len(p.relative_to(root).parts) > 1
    }
    for folder in sorted(obsolete, key=lambda p: -len(p.parts)):
        with contextlib.suppress(OSError):
            folder.rmdir()


def linux_audio_baseline(root, old, work):
    """Accept the v1.12.0 audio fix only with the original file hashes and modes."""
    for role in roles("Linux")[:2]:
        for soname in ("libc.so.6", "libm.so.6", "libpthread.so.0"):
            name = f"{role}/_internal/resources/fluidsynth/lib/{soname}"
            if name not in old:
                continue
            saved = name + ".mtm-v112"
            safe_parent(root, root / saved)
            # An interrupted upgrade may already have moved the renamed file.
            if os.path.lexists(root / saved) or os.path.lexists(work / ("b" + key(saved))):
                if os.path.lexists(root / name) or saved in old:
                    raise ValueError(
                        tr("发现重复的试听组件文件 ", "Duplicate audio component files: ")
                        + str(root / name)
                    )
                old[saved] = old.pop(name)


def apply_update(root, manifest, archive, *, check=False):
    validate(manifest)
    root = Path(root).resolve(strict=True)
    if root.name in roles(SYSTEM):
        root = root.parent
    installed = [r for r in roles(SYSTEM) if os.path.lexists(root / r)]
    if not installed:
        raise ValueError(
            tr(
                "未找到便携包。请把升级文件夹放在原 App、WebBackend 或 WebFrontend 目录旁。",
                "Portable app not found. Place the update folder next to the original App, WebBackend or WebFrontend directory.",
            )
            + f"\n{root}"
        )
    report(f"{manifest['base']} → {manifest['target']}  {root}\n" + "\n".join(installed))
    old, new = (
        {p: data for p, data in manifest[k].items() if p.split("/")[0] in installed}
        for k in ("old", "new")
    )
    work = root / TRANSACTION
    identity = hashlib.sha256(json.dumps([manifest, installed], sort_keys=True).encode()).digest()
    with exclusive(root):
        ensure_idle(root, installed)
        if not WINDOWS and manifest["base"] == "v1.12.0" and not work.is_symlink():
            linux_audio_baseline(root, old, work)
        plan = changes(old, new)
        if os.path.lexists(work):
            if (
                linked(work.lstat())
                or not (work / "owner").is_file()
                or (work / "owner").read_bytes() != identity
            ):
                raise RuntimeError(
                    tr(
                        "发现其他未完成的升级，请使用原升级包恢复。请勿删除备份。",
                        "Unfinished update. Use the original updater to recover. Do not delete backups.",
                    )
                    + f"\n{work}"
                )
            if check:
                raise RuntimeError(
                    tr(
                        "请先运行升级程序恢复上次操作。",
                        "Run the updater to recover the interrupted transaction first.",
                    )
                )
            if (work / "verified").exists():
                verify(root, new, tr("核对已完成的升级", "Verifying completed update"))
            elif (work / "applying").exists():
                rollback(root, work, old, new, plan)
            cleanup(work, plan)

        # Check the entry points first so a wrong starting version fails quickly.
        probes = [
            p
            for p in plan
            if p in new
            and p in old
            and p.count("/") == 1
            and p.rsplit("/", 1)[1].startswith("MusicToMidi")
        ]
        if not probes:
            probes = [p for p in plan if p in new][:1]
        for p in probes:
            safe_parent(root, root / p)
        if all(os.path.lexists(root / p) and entry(root / p, {}) == new[p] for p in probes):
            if not any(os.path.lexists(root / p) for p in plan if p not in new):
                verify(root, new, tr("核对当前版本", "Checking current version"))
                report(tr("已经是目标版本，无需重复升级。", "Already up to date."))
                return
        verify(
            root,
            {p: old[p] for p in probes if p in old} | old,
            tr("检查原版文件", "Checking original files"),
        )
        check_destinations(root, plan, old)
        if check:
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                stage(Path(tmp), archive, new, plan)
            report(tr("升级前检查通过，未替换文件。", "Preflight passed. No files replaced."))
            return
        transact(root, work, old, new, plan, installed, archive, identity)
        report(
            tr("升级完成，已核对全部程序文件。", "Update complete. All application files verified.")
        )


def explain(exc):
    if isinstance(exc, PermissionError) or getattr(exc, "winerror", None) in (5, 32, 33):
        return tr(
            "无法读写或文件正被占用。请退出应用、命令行和前后端，检查目录权限及防护软件记录，或移到本人可写目录。",
            "Access denied or file in use. Close the app, CLI and servers. Check permissions and security software, or move to a writable folder.",
        )
    if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
        return tr(
            "空间不足，请清理所在磁盘后重试。",
            "Not enough disk space. Free space on this volume and retry.",
        )
    if isinstance(exc, OSError) and (
        exc.errno in (errno.EROFS, errno.EXDEV, errno.ENOTSUP)
        or getattr(exc, "winerror", None) in (1, 50)
    ):
        return tr(
            "目录只读或磁盘不支持所需链接。请使用本地可写的 NTFS 或 Linux 文件系统。",
            "Read-only volume or unsupported links. Use writable local NTFS or a Linux filesystem.",
        )
    if isinstance(exc, (KeyError, zipfile.BadZipFile, FileNotFoundError, json.JSONDecodeError)):
        return tr(
            "文件缺失或损坏，请检查路径并重新完整解压。",
            "File missing or damaged. Check the path and extract the complete archive again.",
        )
    if isinstance(exc, KeyboardInterrupt):
        return tr("已取消。", "Cancelled.")
    return tr("升级未完成。", "Update did not finish.")


def main():
    global LANG, LOG
    parser = argparse.ArgumentParser(description="Music to MIDI | 离线升级 / Offline update")
    parser.add_argument("--root", type=Path, help="便携包所在目录 / Portable parent directory")
    parser.add_argument("--check", action="store_true", help="仅检查 / Check only")
    parser.add_argument("--yes", action="store_true", help="确认升级 / Confirm update")
    parser.add_argument("--lang", choices=("zh_CN", "en_US"), default="zh_CN")
    args = parser.parse_args()
    LANG = args.lang
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", prefix="MusicToMidi-update-", suffix=".log", delete=False
    ) as fh:
        LOG = fh
        try:
            folder = Path(sys.executable).resolve().parent
            root = args.root or folder.parent
            manifest = json.loads(Path(__file__).with_name("inventory.json").read_text("utf-8"))
            report(f"Music to MIDI   {SYSTEM} GPU   {manifest['base']} → {manifest['target']}")
            report(tr("升级位置 ", "Location: ") + str(root.resolve()))
            report(tr("日志 ", "Log: ") + fh.name)
            if not args.check and not args.yes:
                answer = input(
                    tr(
                        "请先退出所有程序并备份项目。输入 Y 开始升级，回车取消  ",
                        "Close all app processes and back up projects. Type Y to update, Enter to cancel  ",
                    )
                )
                if answer.strip().lower() != "y":
                    report(tr("已取消。", "Cancelled."))
                    return 2
            apply_update(root, manifest, folder / "payload.zip", check=args.check)
            return 0
        except (Exception, KeyboardInterrupt) as exc:
            report(f"\n{explain(exc)}\n{exc}")
            traceback.print_exc(file=fh)
            return 1
        finally:
            report(tr("日志 ", "Log: ") + fh.name)
            LOG = None


if __name__ == "__main__":
    # PyInstaller ignores PYTHONUTF8. Windows pipes otherwise use the legacy
    # system code page, which can lose status text and non-ASCII filenames.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    code = 1
    try:
        code = main()
    except (Exception, KeyboardInterrupt) as error:
        print(explain(error), error, flush=True)
    if WINDOWS and not os.environ.get("MTM_UPDATE_WRAPPED") and sys.stdin.isatty():
        with contextlib.suppress(EOFError, KeyboardInterrupt):
            input("按回车键关闭 / Press Enter to close ")
    sys.exit(code)
