"""
What the download folders still hold (ADR-0032, slice D3).

A file that was downloaded and imported must not stay in the download folder (OPS-0005). With one mount for the
downloader and the importer, an import is a hard link: the file has two links and costs nothing. This reads the
declared folders of finished downloads, read-only (`lstat`, nothing is opened, moved or deleted), and says three things:

- a **duplicate**: a file of one link whose exact size is that of a file of a declared library: an import that copied
  instead of linking, space spent twice;
- a file **waiting**: one link, no twin in a library, unchanged for at least `downloads_waiting_hours`: it was never
  imported (grouped by the folder it sits in, so the music of one downloader does not hide the films of another);
- an **executable** (`.exe .scr .bat .com .msi`), of any size, in a folder where only media should arrive.

Only files of at least `downloads_min_mb` are judged as duplicates or waiting (the small files are subtitles and
covers). The age is that of the last change of the file (`ctime` or `mtime`, the later one): a hard link keeps the
`mtime` of its source, so `mtime` alone would age a file that was imported a minute ago.

Without a declared folder nothing is read and the control says so. A folder that is not there, or more files than
`downloads_max_files` (or more time than `DEADLINE_SECONDS`), is *not read*: it is never a clean folder.
"""

from __future__ import annotations

import os
import stat
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime

from aistack.boot_checks.definition import BootChecksDefinition

MB = 1024**2
GB = 1024**3
EXECUTABLES = (".exe", ".scr", ".bat", ".com", ".msi")
# The trash of the media manager: not a library.
SKIPPED_DIRECTORIES = (".deletedByTMM",)
DEADLINE_SECONDS = 20.0

# (path, size in bytes, number of links, last change in seconds since the epoch)
Entry = tuple[str, int, int, float]


@dataclass(frozen=True)
class Waiting:
    """The files of one folder that nobody imported: how many, how big (bytes), and the age of the oldest (hours)."""

    folder: str
    files: int
    size: int
    oldest_hours: float


@dataclass(frozen=True)
class DownloadsReading:
    """What the folders hold. `declared` is false without a folder; `reason` says why they could not be read."""

    declared: bool = True
    files: int = 0
    duplicates: tuple[tuple[str, int], ...] = ()
    waiting: tuple[Waiting, ...] = ()
    executables: tuple[str, ...] = ()
    reason: str = ""


def walk_files(root: str) -> Iterator[Entry]:
    """The regular files under `root`, with what `lstat` says of each; a file that goes away meanwhile is left out."""

    for base, directories, names in os.walk(root):
        directories[:] = sorted(name for name in directories if name not in SKIPPED_DIRECTORIES)

        for name in sorted(names):
            path = os.path.join(base, name)

            try:
                status = os.lstat(path)
            except OSError:
                continue

            if stat.S_ISREG(status.st_mode):
                yield path, status.st_size, status.st_nlink, max(status.st_ctime, status.st_mtime)


def read_downloads(
    definition: BootChecksDefinition,
    now: datetime,
    walk: Callable[[str], Iterator[Entry]] = walk_files,
    is_directory: Callable[[str], bool] = os.path.isdir,
    clock: Callable[[], float] = time.monotonic,
    deadline: float = DEADLINE_SECONDS,
) -> DownloadsReading:
    """The download folders now; never raises."""

    if not definition.downloads:
        return DownloadsReading(declared=False)

    for path in (*definition.downloads, *definition.downloads_libraries):
        if not is_directory(path):
            return DownloadsReading(reason=f"{path} is not a directory")

    started = clock()
    limit = definition.downloads_max_files
    minimum = definition.downloads_min_mb * MB
    now_seconds = now.timestamp()
    seen = 0
    sizes: set[int] = set()
    duplicates: list[tuple[str, int]] = []
    executables: list[str] = []
    groups: dict[str, list[tuple[int, float]]] = {}
    files = 0
    too_much = f"more than {limit} files, or more than {int(deadline)} s to read"

    try:
        for library in definition.downloads_libraries:
            for _, size, _, _ in walk(library):
                seen += 1

                if seen > limit or clock() - started > deadline:
                    return DownloadsReading(reason=too_much)

                if size >= minimum:
                    sizes.add(size)

        for folder in definition.downloads:
            for path, size, links, changed in walk(folder):
                seen += 1
                files += 1

                if seen > limit or clock() - started > deadline:
                    return DownloadsReading(reason=too_much)

                relative = os.path.relpath(path, folder)

                if path.lower().endswith(EXECUTABLES):
                    executables.append(relative)

                if links != 1 or size < minimum:
                    continue

                if size in sizes:
                    duplicates.append((relative, size))
                    continue

                age = (now_seconds - changed) / 3600

                if age >= definition.downloads_waiting_hours:
                    top = relative.split(os.sep, 1)[0] if os.sep in relative else os.path.basename(folder.rstrip(os.sep))
                    groups.setdefault(top, []).append((size, age))
    except OSError as error:
        return DownloadsReading(reason=f"the folders could not be read ({type(error).__name__})")

    waiting = tuple(
        sorted(
            (Waiting(name, len(items), sum(size for size, _ in items), max(age for _, age in items)) for name, items in groups.items()),
            key=lambda group: (-group.size, group.folder),
        )
    )

    return DownloadsReading(
        files=files,
        duplicates=tuple(sorted(duplicates, key=lambda item: (-item[1], item[0]))),
        waiting=waiting,
        executables=tuple(sorted(executables)),
    )
