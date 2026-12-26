"""Collect MuseScore's private Linux runtime without links to the build host."""

import os
from pathlib import Path


def linux_musescore_toc(root, files):
    """Build the PyInstaller COLLECT entries and validate the links as shipped."""
    entries = []
    links = {}
    included = {Path(source).relative_to(root) for source, _ in files}
    for source, folder in files:
        path = Path(source)
        name = path.relative_to(root)
        destination = os.path.join(folder, path.name)
        if not path.is_symlink():
            kind = "BINARY" if os.access(source, os.X_OK) else "DATA"
            entries.append((destination, source, kind))
            continue

        target = path.readlink()
        # The pinned AppImage stored the upstream runner's full path here.
        # Its real manual is a sibling. Never open the host's absolute path.
        if name == Path("share/man/man1/musescore4portable.1.gz") and target.is_absolute():
            if target.parts[-5:] == (
                "MuseScore-4.7.6-x86_64.AppDir",
                "share",
                "man",
                "man1",
                "mscore4portable.1.gz",
            ):
                target = Path(target.name)
        if target.is_absolute() or ".." in target.parts:
            raise ValueError(f"Unsafe MuseScore symlink: {name} -> {target}")
        links[name] = name.parent / target
        entries.append((destination, str(target), "SYMLINK"))

    for name in links:
        seen = set()
        current = name
        while current in links:
            if current in seen:
                raise ValueError(f"Cyclic MuseScore symlink: {name}")
            seen.add(current)
            current = links[current]
        if current not in included:
            raise ValueError(f"Missing MuseScore symlink target: {name} -> {current}")
    return entries
