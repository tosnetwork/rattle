# Copyright 2026 TOS Network
"""Export the committed Rattle tree with ordinary files instead of symbolic links."""

import argparse
import ntpath
import shutil
import stat
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path, PureWindowsPath
from zipfile import ZipFile


def reserved(part):
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(part)
    return PureWindowsPath(part).is_reserved()


def target(name, link):
    """Resolve a link in the archive namespace, never on the host filesystem."""
    if not link or "\\" in link or ":" in link or link.startswith("/"):
        raise ValueError(f"invalid link {name} -> {link}")
    parts = name.split("/")[:-1]
    for part in link.split("/"):
        if part == "..":
            if not parts:
                raise ValueError(f"link leaves the tree: {name}")
            parts.pop()
        elif part not in {"", "."}:
            parts.append(part)
    return "/".join(parts)


def materialize(archive, destination):
    entries = {}
    children = defaultdict(list)
    links = {}
    for item in archive.infolist():
        name = item.filename.removesuffix("/")
        parent, _, leaf = name.rpartition("/")
        if name in entries or any(
            not part
            or part in {".", ".."}
            or part.endswith((" ", "."))
            or "\\" in part
            or ":" in part
            or reserved(part)
            for part in name.split("/")
        ):
            raise ValueError(f"invalid archive path: {name}")
        entries[name] = item
        children[parent].append((leaf, name))
        if stat.S_ISLNK(item.external_attr >> 16):
            links[name] = target(name, archive.read(item).decode())

    for directory in children:
        if directory and (directory not in entries or not entries[directory].is_dir()):
            raise ValueError(f"invalid directory: {directory}")
    for name, referent in links.items():
        if referent not in entries:
            raise ValueError(f"unresolved link: {name} -> {referent}")

    def emit(name, path, parents):
        if name in parents:
            raise ValueError(f"cycle at {name}")
        if name in links:
            emit(links[name], path, parents | {name})
        elif not name or entries[name].is_dir():
            path.mkdir()
            for leaf, child in children[name]:
                emit(child, path / leaf, parents | {name})
        else:
            with archive.open(entries[name]) as source, path.open("xb") as out:
                shutil.copyfileobj(source, out)

    emit("", destination, set())
    return len(links)


def export(repo, destination):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        snapshot = Path(tmp) / "source.zip"
        subprocess.run(
            [
                "git",
                "-C",
                repo,
                "-c",
                "core.autocrlf=false",
                "archive",
                "--format=zip",
                "-0",
                "-o",
                snapshot.resolve(),
                "HEAD",
            ],
            check=True,
        )
        tree = Path(tmp) / "tree"
        with ZipFile(snapshot) as archive:
            count = materialize(archive, tree)
            revision = archive.comment.decode("ascii")
        tree.rename(destination)
    print(f"Exported {revision} with {count} links materialized to {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "destination", type=Path, help="new directory under an existing parent"
    )
    export(Path(__file__).resolve().parents[2], parser.parse_args().destination)
