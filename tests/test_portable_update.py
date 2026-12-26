"""Offline installer tests. The release workflow also uses the actual previous archives."""

import os
from pathlib import Path
import shutil
import subprocess
import zipfile

import pytest

from tools import build_portable_update as build
from tools import portable_update as update
from tools.musescore_bundle import linux_musescore_toc
from tools.portable_baseline import volumes
from tools.release_assets import update_assets

APP, BACK, FRONT = update.roles(update.SYSTEM)
EXE = "MusicToMidi.exe" if update.WINDOWS else "MusicToMidi"
MODEL = "_internal/models/current.bin"


@pytest.mark.skipif(update.WINDOWS, reason="Linux AppImage symlinks")
def test_musescore_manual_survives_relocation(tmp_path):
    root = tmp_path / "image"
    directory = root / "share/man/man1"
    manual = directory / "mscore4portable.1.gz"
    write(manual, b"manual")
    alias = directory / "musescore4portable.1.gz"
    original = Path("/build/MuseScore-4.7.6-x86_64.AppDir") / manual.relative_to(root)
    alias.symlink_to(original)
    folder = "resources/musescore/share/man/man1"
    files = [(str(p), folder) for p in (manual, alias)]
    result = linux_musescore_toc(root, files)
    assert result[1] == (f"{folder}/{alias.name}", manual.name, "SYMLINK")
    assert alias.readlink() == original
    with pytest.raises(ValueError, match="Missing"):
        linux_musescore_toc(root, files[1:])
    target = tmp_path / "installed"
    for role in (APP, BACK, FRONT):
        (target / role).mkdir(parents=True)
    for destination, source, kind in result:
        out = target / APP / destination
        out.parent.mkdir(parents=True, exist_ok=True)
        if kind == "SYMLINK":
            out.symlink_to(source)
        else:
            shutil.copy2(source, out)
    assert (target / APP / result[1][0]).read_bytes() == b"manual"
    assert update.inventory(target)[f"{APP}/{result[1][0]}"] == ["link", manual.name]


@pytest.mark.skipif(update.WINDOWS, reason="Linux AppImage symlinks")
@pytest.mark.parametrize("target", ["/etc/hosts", "../external", "missing", "loop"])
def test_musescore_rejects_invalid_links(tmp_path, target):
    path = tmp_path / "loop"
    path.symlink_to(target)
    with pytest.raises(ValueError, match="MuseScore symlink"):
        linux_musescore_toc(tmp_path, [(str(path), "resources/musescore")])


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(data)


def sample(root, version):
    app = root / APP
    write(app / EXE, version)
    write(root / BACK / "MusicToMidiBackend", version)
    write(root / FRONT / "MusicToMidiFrontend", version)
    write(app / MODEL, version)
    write(app / "_internal/reuse.bin", b"fixed")
    write(app / "_internal" / ("legacy.dll" if version == b"old" else "new.dll"), version)
    for path in (app / "_internal").rglob("*"):
        if path.is_file():
            target = root / BACK / path.relative_to(app)
            target.parent.mkdir(exist_ok=True, parents=True)
            os.link(path, target)
    if not update.WINDOWS:
        (app / EXE).chmod(0o755)
        (app / "_internal/lib.so").symlink_to(
            "reuse.bin" if version == b"old" else "models/current.bin"
        )


@pytest.fixture
def bundle(tmp_path):
    root = tmp_path / "音乐 & MIDI (test)!"
    target = tmp_path / "target"
    sample(root, b"old")
    sample(target, b"new")
    manifest = build.prepare(root, target, "v1.11.0", "v1.12.0", tmp_path)
    return root, manifest, tmp_path / "payload.zip"


def test_real_files_check_upgrade_preserve_repeat(bundle, capsys):
    root, manifest, archive = bundle
    with zipfile.ZipFile(archive) as zf:
        assert len(zf.namelist()) == 1
    fixed = root / APP / "_internal/reuse.bin"
    before = fixed.stat().st_ino
    update.apply_update(root, manifest, archive, check=True)
    assert update.inventory(root) == manifest["old"]
    users = [
        root / BACK / "MusicToMidiBackend.json",
        root / FRONT / "MusicToMidiFrontend.json",
        root / APP / "MidiOutput/user.mid",
        root / APP / "runtime/projects/data",
        root / APP / "_internal/custom.bin",
    ]
    for path in users:
        write(path, b"user")
    update.apply_update(root, manifest, archive)
    update.apply_update(root, manifest, archive)
    assert "已经是目标版本" in capsys.readouterr().out
    assert (root / APP / MODEL).samefile(root / BACK / MODEL)
    assert fixed.stat().st_ino == before
    assert not (root / APP / "_internal/legacy.dll").exists()
    assert not (root / update.TRANSACTION).exists()
    assert all(p.read_bytes() == b"user" for p in users)
    for p in users:
        p.unlink()
    assert update.inventory(root) == manifest["new"]


@pytest.mark.parametrize("role", [APP, BACK, FRONT])
def test_independently_copied_role(bundle, tmp_path, role):
    root, manifest, archive = bundle
    dest = tmp_path / "separate" / role
    shutil.copytree(root / role, dest, symlinks=True)
    update.apply_update(dest, manifest, archive)
    assert all(
        update.entry(dest.parent / name, {}) == record
        for name, record in manifest["new"].items()
        if name.startswith(role + "/")
    )
    assert not any((dest.parent / r).exists() for r in (APP, BACK, FRONT) if r != role)


@pytest.mark.parametrize(
    "case", ["wrong", "missing", "corrupt", "collision", "platform", "traversal", "symlink", "disk"]
)
def test_no_destructive_fallback(bundle, case, monkeypatch, tmp_path):
    root, manifest, archive = bundle
    exe = root / APP / EXE
    if case == "wrong":
        exe.write_bytes(b"locally edited")
    elif case == "missing":
        (root / BACK / MODEL).unlink()
    elif case == "corrupt":
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr(manifest["new"][APP + "/" + MODEL][0], b"bad")
    elif case == "collision":
        write(root / BACK / "_internal/new.dll", b"user")
    elif case == "platform":
        manifest["platform"] = "other"
    elif case == "traversal":
        manifest["new"][APP + "/../../escape"] = manifest["new"][APP + "/" + EXE]
    elif case == "symlink":
        original = root / APP / "_internal/models"
        original.rename(tmp_path / "outside")
        if update.WINDOWS:
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(original), str(tmp_path / "outside")], check=True
            )
        else:
            original.symlink_to(tmp_path / "outside", target_is_directory=True)
    elif case == "disk":
        monkeypatch.setattr(shutil, "disk_usage", lambda p: type("Disk", (), {"free": 1}))
    with pytest.raises((ValueError, OSError)):
        update.apply_update(root, manifest, archive)
    assert exe.read_bytes() == (b"locally edited" if case == "wrong" else b"old")
    assert not (root / update.TRANSACTION).exists()
    assert not (tmp_path / "escape").exists()
    if case == "symlink":
        assert (tmp_path / "outside/current.bin").read_bytes() == b"old"
    if case == "collision":
        assert (root / BACK / "_internal/new.dll").read_bytes() == b"user"


def test_lock_and_diagnostic(bundle):
    root, manifest, archive = bundle
    with update.exclusive(root):
        with pytest.raises(RuntimeError, match="正在运行"):
            update.apply_update(root, manifest, archive)
    assert "权限" in update.explain(PermissionError())
    assert "临时" not in update.explain(KeyboardInterrupt())


def test_detect_running_executable(bundle):
    root, manifest, archive = bundle
    executable = root / APP / ("busy.exe" if update.WINDOWS else "busy")
    shutil.copy2(
        (
            shutil.which("sleep")
            if not update.WINDOWS
            else Path(os.environ["WINDIR"]) / "System32/ping.exe"
        ),
        executable,
    )
    args = ["-n", "30", "127.0.0.1"] if update.WINDOWS else ["30"]
    with subprocess.Popen([str(executable), *args], stdout=subprocess.DEVNULL) as proc:
        try:
            assert proc.poll() is None
            with pytest.raises(RuntimeError, match="PID"):
                update.apply_update(root, manifest, archive)
        finally:
            if proc.poll() is None:
                proc.terminate()


@pytest.mark.parametrize("interrupt_restore", [False, True])
def test_partial_install_rollback_and_recovery(bundle, monkeypatch, interrupt_restore):
    root, manifest, archive = bundle
    replace = os.replace

    def fault(src, dst):
        if Path(dst) == root / BACK / MODEL and Path(src).name.startswith("n"):
            raise PermissionError("locked")
        if interrupt_restore and Path(src).name.startswith("b"):
            raise PermissionError("recovery blocked")
        replace(src, dst)

    monkeypatch.setattr(os, "replace", fault)
    with pytest.raises((PermissionError, RuntimeError)):
        update.apply_update(root, manifest, archive)
    assert (root / update.TRANSACTION).exists() == interrupt_restore
    monkeypatch.setattr(os, "replace", replace)
    if not interrupt_restore:
        assert update.inventory(root) == manifest["old"]
    update.apply_update(root, manifest, archive)
    assert update.inventory(root) == manifest["new"]


@pytest.mark.skipif(update.WINDOWS, reason="Linux v1.12.0 audio compatibility fix")
def test_audio_script_rejects_unknown_versions_and_links(tmp_path):
    script = build.HERE / "fix_linux_audio_v112.sh"
    parent = tmp_path / "音频 & MIDI!"
    runtime = parent / APP / "_internal/resources/fluidsynth"
    (runtime / "bin").mkdir(parents=True)
    (runtime / "lib").mkdir()
    cli = parent / APP / "MusicToMidiCLI"
    cli.write_bytes(b"another version")
    env = {**os.environ, "TMPDIR": str(tmp_path)}
    for expected in ["File differs", "Missing file or symlink"]:
        result = subprocess.run(
            ["bash", str(script), "--root", str(parent), "--yes"],
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
        assert result.returncode == 1 and expected in result.stderr
        assert not list((runtime / "lib").iterdir())
        if not cli.is_symlink():
            cli.rename(parent / "other")
            cli.symlink_to(parent / "other")
    assert (parent / "other").read_bytes() == b"another version"


@pytest.mark.skipif(update.WINDOWS, reason="Linux v1.12.0 audio compatibility fix")
@pytest.mark.parametrize("condition", ["stock", "fixed", "partial", "modified", "duplicate", "lost"])
def test_next_update_preserves_audio_fix_checks(bundle, condition):
    root, manifest, archive = bundle
    manifest.update(base="v1.12.0", target="v1.13.0")
    path = root / APP / "_internal/resources/fluidsynth/lib/libc.so.6"
    write(path, b"original")
    manifest["old"] = update.inventory(root)
    saved = path.with_name(path.name + ".mtm-v112")
    if condition != "stock":
        path.rename(saved)
    if condition == "modified":
        saved.write_bytes(b"custom")
    elif condition == "duplicate":
        write(path, b"original")
    elif condition == "lost":
        saved.unlink()
    elif condition == "partial":
        other = root / BACK / path.relative_to(root / APP)
        write(other, b"original")
        manifest["old"][other.relative_to(root).as_posix()] = update.entry(other, {})
    if condition in {"modified", "duplicate", "lost"}:
        before = update.inventory(root)
        with pytest.raises(ValueError):
            update.apply_update(root, manifest, archive)
        assert update.inventory(root) == before
        return
    update.apply_update(root, manifest, archive, check=True)
    update.apply_update(root, manifest, archive)
    update.apply_update(root, manifest, archive)
    assert update.inventory(root) == manifest["new"]


@pytest.mark.skipif(update.WINDOWS, reason="Linux v1.12.0 audio compatibility fix")
def test_next_update_recovers_relocated_audio_library(bundle, monkeypatch):
    root, manifest, archive = bundle
    manifest.update(base="v1.12.0", target="v1.13.0")
    original = root / APP / "_internal/resources/fluidsynth/lib/libpthread.so.0"
    write(original, b"original")
    manifest["old"] = update.inventory(root)
    saved = original.with_name(original.name + ".mtm-v112")
    original.rename(saved)
    replace = os.replace

    def interrupt(source, dest):
        if Path(source).name.startswith("b") and Path(dest) == saved:
            raise PermissionError("restore blocked")
        replace(source, dest)
        if Path(source) == saved:
            raise PermissionError("interrupted after backup")

    monkeypatch.setattr(os, "replace", interrupt)
    with pytest.raises(RuntimeError):
        update.apply_update(root, manifest, archive)
    assert not saved.exists() and (root / update.TRANSACTION / "applying").exists()
    monkeypatch.setattr(os, "replace", replace)
    update.apply_update(root, manifest, archive)
    assert update.inventory(root) == manifest["new"]


@pytest.mark.skipif(not update.WINDOWS, reason="Windows file sharing")
def test_locked_file_rolls_back(bundle):
    root, manifest, archive = bundle
    with (root / BACK / "MusicToMidiBackend").open("rb"):
        with pytest.raises(PermissionError):
            update.apply_update(root, manifest, archive)
    assert update.inventory(root) == manifest["old"]


@pytest.mark.skipif(
    update.WINDOWS or getattr(os, "geteuid", lambda: 0)() == 0, reason="requires non-root Linux"
)
def test_unwritable_folder_fails_preflight_and_install(bundle):
    root, manifest, archive = bundle
    blocked = root / BACK / "_internal"
    blocked.chmod(0o555)
    try:
        with pytest.raises(PermissionError):
            update.apply_update(root, manifest, archive, check=True)
        with pytest.raises(PermissionError):
            update.apply_update(root, manifest, archive)
        assert update.inventory(root) == manifest["old"]
    finally:
        blocked.chmod(0o755)


def test_damaged_or_incomplete_base():
    asset = {
        "name": "MusicToMidi-Windows-GPU-Portable.wim.002",
        "state": "uploaded",
        "size": 1000,
        "digest": "sha256:" + "1" * 64,
    }
    data = {"draft": False, "prerelease": False, "tag_name": "v1.11.0", "assets": [asset]}
    with pytest.raises(ValueError):
        volumes(data, "v1.11.0", "Windows")


@pytest.mark.parametrize("system,suffix", [("Windows", ".zip"), ("Linux", ".tar.gz")])
def test_update_split_and_acceptance(tmp_path, system, suffix):
    name = f"MusicToMidi-{system}-GPU-Update-v1.11.0-to-v1.12.0{suffix}"
    path = tmp_path / name
    path.write_bytes(b"123456789")
    assert update_assets({name}, system, "v1.12.0") == ("v1.11.0", {name})
    parts = build.split_archive(path, 4)
    names = {p.name for p in parts}
    assert b"".join(p.read_bytes() for p in parts) == b"123456789"
    assert update_assets(names, system, "v1.12.0")[1] == names
    for invalid in (set(), names - {parts[1].name}, names | {name}, {name.replace("1.11", "1.10")}):
        with pytest.raises(ValueError):
            update_assets(invalid, system, "v1.12.0")


def test_launcher_missing_files_never_silent(tmp_path):
    source = build.HERE / ("update_windows.cmd" if update.WINDOWS else "update_linux.sh")
    name = tmp_path / source.name
    name.write_bytes(
        source.read_text("utf-8").replace("\n", "\r\n" if update.WINDOWS else "\n").encode()
    )
    cmd = ["cmd", "/d", "/c", source.name] if update.WINDOWS else ["bash", source.name]
    result = subprocess.run(cmd, cwd=tmp_path, input=b"\r\n", capture_output=True, timeout=10)
    assert result.returncode != 0
    assert b"extract" in (result.stdout + result.stderr).lower()


def test_native_offline_package_with_spaces(tmp_path, monkeypatch):
    monkeypatch.setenv("PYINSTALLER_CONFIG_DIR", str(tmp_path / "pyi"))
    for variable in ("TEMP", "TMP", "TMPDIR"):
        monkeypatch.setenv(variable, str(tmp_path))
    old = tmp_path / "旧程序 (old) & MIDI!"
    new = tmp_path / "new"
    sample(old, b"old")
    sample(new, b"new")
    parts = build.build_update(old, new, "v1.11.0", "v1.12.0", tmp_path, tmp_path, cli=False)
    folder = old / parts[0].name.split(".zip")[0].split(".tar.gz")[0]
    command = ["cmd", "/d", "/c", "Update.cmd"] if update.WINDOWS else ["bash", "./Update.sh"]
    result = subprocess.run(
        command + ["--lang", "en_US", "--yes"], cwd=folder, capture_output=True, timeout=60
    )
    assert result.returncode == 0
    assert b"Already up to date" in result.stdout
    result = subprocess.run(
        command, cwd=folder, input=b"n\r\n\r\n", capture_output=True, timeout=60
    )
    assert result.returncode == 2
    output = result.stdout.decode("utf-8")
    assert "已取消" in output and "旧程序" in output and "日志" in output
