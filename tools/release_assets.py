"""Verify complete release assets and publish one draft after all checks pass."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

ROLES = ("Windows", "Linux", "Docker")


def validate_identity(tag: str, revision: str) -> None:
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError(f"Invalid stable release tag: {tag!r}")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Release requires an exact 40-character source commit")


def update_assets(names: set[str], role: str, tag: str) -> tuple[str, set[str]]:
    """Accept exactly one update or all consecutive parts for this target."""
    if tuple(map(int, tag[1:].split("."))) < (1, 12, 0):
        return "", set()
    prefix = f"MusicToMidi-{role}-GPU-Update-"
    suffix = "-to-" + tag + (".zip" if role == "Windows" else ".tar.gz")
    pattern = re.escape(prefix) + r"(v\d+\.\d+\.\d+)" + re.escape(suffix) + r"(?:\.\d{3})?"
    found = {name for name in names if name.startswith(prefix)}
    bases = {m[1] for name in found if (m := re.fullmatch(pattern, name))}
    if len(bases) != 1:
        raise ValueError(f"Missing or mixed {role} update for {tag}")
    base = bases.pop()
    if (tuple(map(int, base[1:].split("."))) >= tuple(map(int, tag[1:].split(".")))
            or (tag == "v1.12.0" and base != "v1.11.0")):
        raise ValueError(f"Invalid update base: {base}")
    archive = prefix + base + suffix
    expected = {archive} if len(found) == 1 else {
        f"{archive}.{i:03}" for i in range(1, len(found) + 1)
    }
    if found != expected:
        raise ValueError(f"Invalid or missing {role} update volumes")
    return base, expected


def role_assets(root: Path, role: str, tag: str) -> list[Path]:
    """Reject missing volumes and unexpected reports instead of glob-uploading."""
    if role not in ROLES:
        raise ValueError(f"Unknown release role: {role}")
    prefix = f"MusicToMidi-{role}-"
    files = sorted(
        path
        for path in root.iterdir()
        if path.name.startswith(prefix) and (not path.is_dir() or path.is_symlink())
    )
    if any(not path.is_file() or path.is_symlink() or path.stat().st_size == 0 for path in files):
        raise ValueError(f"{role} assets must be nonempty regular files")
    names = {path.name for path in files}
    if role == "Docker":
        expected = {f"MusicToMidi-Docker-{tag}.zip", f"MusicToMidi-Docker-{tag}.tar.gz"}
    else:
        if role == "Windows":
            volume_prefix = "MusicToMidi-Windows-GPU-Portable.wim."
            volume_pattern = re.escape(volume_prefix) + r"([0-9]{3})"
            frontend = "MusicToMidi-Windows-WebFrontend-Portable.zip"
        else:
            volume_prefix = "MusicToMidi-Linux-GPU-Portable.tar.gz.part"
            volume_pattern = re.escape(volume_prefix) + r"([a-z]{2})"
            frontend = "MusicToMidi-Linux-WebFrontend-Portable.tar.gz"
        volumes = sorted(name for name in names if re.fullmatch(volume_pattern, name))
        if not volumes:
            raise ValueError(f"Missing {role} full portable volumes")
        if role == "Windows":
            expected_volumes = [
                f"{volume_prefix}{index:03}" for index in range(1, len(volumes) + 1)
            ]
        else:
            expected_volumes = [
                f"{volume_prefix}{chr(97 + index // 26)}{chr(97 + index % 26)}"
                for index in range(len(volumes))
            ]
        if volumes != expected_volumes:
            raise ValueError(f"Missing or misnumbered {role} volume")
        _, updates = update_assets(names, role, tag)
        expected = set(expected_volumes) | {frontend} | updates
    if names != expected:
        raise ValueError(
            f"{role} asset mismatch: missing={expected - names}, unexpected={names - expected}"
        )
    return files


def file_record(path: Path) -> dict:
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"name": path.name, "size": path.stat().st_size, "sha256": digest}


def record_assets(root: Path, role: str, tag: str, revision: str) -> Path:
    validate_identity(tag, revision)
    payload = {
        "role": role,
        "tag": tag,
        "revision": revision,
        "assets": [file_record(path) for path in role_assets(root, role, tag)],
    }
    output = root / f"release-manifest-{role}.json"
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return output


def verify_assets(root: Path, tag: str, revision: str) -> list[dict]:
    validate_identity(tag, revision)
    records = []
    allowed = {f"release-manifest-{role}.json" for role in ROLES} | {"SHA256SUMS.txt"}
    for role in ROLES:
        manifest = json.loads((root / f"release-manifest-{role}.json").read_text("utf-8"))
        if (manifest.get("role"), manifest.get("tag"), manifest.get("revision")) != (
            role,
            tag,
            revision,
        ):
            raise ValueError(f"{role} artifact came from another tag or source commit")
        actual = [file_record(path) for path in role_assets(root, role, tag)]
        if manifest.get("assets") != actual:
            raise ValueError(f"{role} artifact hash/size/name differs from its build manifest")
        records.extend(actual)
        allowed.update(item["name"] for item in actual)
    unexpected = {path.name for path in root.iterdir()} - allowed
    if unexpected:
        raise ValueError(f"Unexpected release files: {sorted(unexpected)}")
    if update_assets(allowed, "Windows", tag)[0] != update_assets(allowed, "Linux", tag)[0]:
        raise ValueError("Windows and Linux update bases differ")
    records.sort(key=lambda item: item["name"])
    checksum = root / "SHA256SUMS.txt"
    checksum.write_text(
        "".join(f"{item['sha256']}  {item['name']}\n" for item in records), encoding="utf-8"
    )
    return records + [file_record(checksum)]


def gh(*arguments: str, timeout: int = 60) -> str:
    result = subprocess.run(
        ["gh", *arguments],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
    )
    return result.stdout.strip()


def read_release(repository: str, tag: str) -> dict | None:
    # The by-tag endpoint only returns published releases. Authenticated release
    # listings include drafts; paginate so an existing draft can never be missed.
    pages = json.loads(
        gh("api", f"repos/{repository}/releases?per_page=100", "--paginate", "--slurp")
    )
    matches = [item for page in pages for item in page if item.get("tag_name") == tag]
    if len(matches) > 1:
        raise ValueError(f"Multiple releases match tag {tag}")
    return matches[0] if matches else None


def visibility_checks(label: str):
    """Allow GitHub listings to catch up. Never repeat a write or swallow API errors."""
    yield
    for delay in (2, 4, 8, 16, 30):
        print(f"Waiting {delay}s for GitHub to list {label}", flush=True)
        time.sleep(delay)
        yield


def read_written_release(repository: str, tag: str, published_id: int | None = None) -> dict:
    for _ in visibility_checks(tag):
        release = read_release(repository, tag)
        if release is None:
            continue
        if published_id is None:
            return release
        if release["id"] != published_id:
            raise ValueError("Release ID changed after publication")
        if release["draft"] is False:
            return release
    raise ValueError(f"GitHub did not confirm the expected release state for {tag}")


def remote_assets(repository: str, release_id: int) -> list[dict]:
    pages = json.loads(
        gh(
            "api",
            f"repos/{repository}/releases/{release_id}/assets?per_page=100",
            "--paginate",
            "--slurp",
        )
    )
    return [item for page in pages for item in page]


def matches_remote(remote: dict, expected: dict) -> bool:
    return (
        remote.get("name") == expected["name"]
        and remote.get("size") == expected["size"]
        and remote.get("digest") == f"sha256:{expected['sha256']}"
        and remote.get("state") == "uploaded"
    )


def verified_names(repository: str, release_id: int, expected: dict) -> set[str]:
    names = set()
    for item in remote_assets(repository, release_id):
        name = item["name"]
        if name in names:
            raise ValueError("Draft contains duplicate asset names")
        if name not in expected:
            raise ValueError(f"Draft contains an unexpected or mismatched asset: {name}")
        if not matches_remote(item, expected[name]):
            raise ValueError(f"Remote release asset digest/size/state verification failed: {name}")
        names.add(name)
    return names


def publish_assets(root: Path, tag: str, revision: str, repository: str, notes: Path) -> None:
    records = verify_assets(root, tag, revision)
    if not notes.is_file() or not notes.read_text("utf-8").strip():
        raise ValueError("Release notes are missing or empty")
    if gh("api", f"repos/{repository}/commits/{tag}", "--jq", ".sha") != revision:
        raise ValueError("Remote tag does not point to the verified source commit")
    release = read_release(repository, tag)
    if release is None:
        gh(
            "release",
            "create",
            tag,
            "--repo",
            repository,
            "--verify-tag",
            "--draft",
            "--title",
            tag,
            "--notes-file",
            str(notes),
        )
        release = read_written_release(repository, tag)
    if not release.get("draft"):
        raise ValueError("Refusing to overwrite an already published release")
    expected_by_name = {item["name"]: item for item in records}
    uploaded = verified_names(repository, release["id"], expected_by_name)
    for item in records:
        if item["name"] not in uploaded:
            # A failed upload leaves the release private. Do not hide it with retries.
            gh(
                "release",
                "upload",
                tag,
                str(root / item["name"]),
                "--repo",
                repository,
                timeout=1800,
            )
    for _ in visibility_checks(f"all {tag} assets"):
        if verified_names(repository, release["id"], expected_by_name) == set(expected_by_name):
            break
    else:
        raise ValueError("Remote release asset set is incomplete")
    gh(
        "release",
        "edit",
        tag,
        "--repo",
        repository,
        "--draft=false",
        "--latest",
        "--notes-file",
        str(notes),
    )
    published = read_written_release(repository, tag, published_id=release["id"])
    print(published["html_url"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("record", "verify", "publish"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--role", choices=ROLES)
    parser.add_argument("--repository")
    parser.add_argument("--notes", type=Path)
    args = parser.parse_args()
    if args.command == "record":
        if not args.role:
            parser.error("record requires --role")
        print(record_assets(args.directory, args.role, args.tag, args.revision))
    elif args.command == "verify":
        print(
            f"Verified {len(verify_assets(args.directory, args.tag, args.revision))} release assets"
        )
    else:
        if not args.repository or not args.notes:
            parser.error("publish requires --repository and --notes")
        publish_assets(args.directory, args.tag, args.revision, args.repository, args.notes)


if __name__ == "__main__":
    main()
