"""The download folders: what is left of what was imported, what nobody imported, and the executables (ADR-0032, D3)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

from aistack.boot_checks.controls import (
    CRITICAL,
    OK,
    SKIPPED,
    UNKNOWN,
    WARNING,
    Reading,
    Result,
    evaluate,
)
from aistack.boot_checks.definition import BootChecksDefinition
from aistack.boot_checks.downloads import (
    GB,
    MB,
    DownloadsReading,
    Entry,
    Waiting,
    read_downloads,
)
from aistack.boot_checks.phrases import say
from aistack.i18n import translator_for
from tests.unit.boot_checks.test_controls import DEFINITION, LATER, facts

NOW = LATER
DL = "/media/Video/Downloads/completed"
FILMS = "/media/Video/Films"
MUSIC = "/media/Multimedia/Music"
DECLARED = replace(DEFINITION, downloads=(DL,), downloads_libraries=(FILMS, MUSIC), downloads_waiting_hours=72)
OLD = NOW.timestamp() - 100 * 3600
YOUNG = NOW.timestamp() - 2 * 3600


def disk(tree: dict[str, list[Entry]]):
    def walk(root: str) -> Iterator[Entry]:
        yield from tree.get(root, [])

    return walk


def read(tree: dict[str, list[Entry]], definition: BootChecksDefinition = DECLARED, **more: Any) -> DownloadsReading:
    return read_downloads(definition, NOW, disk(tree), lambda path: True, **more)


def judged(reading: DownloadsReading | None, definition: BootChecksDefinition = DECLARED) -> Result | None:
    results = evaluate(facts(), definition, NOW, Reading(True, 0), Reading(True, 0), downloads=reading)

    return {result.control: result for result in results}.get("downloads")


def must(reading: DownloadsReading | None, definition: BootChecksDefinition = DECLARED) -> Result:
    result = judged(reading, definition)
    assert result is not None

    return result


def entry(path: str, size_mb: float, links: int = 1, changed: float = OLD) -> Entry:
    return f"{DL}/{path}", int(size_mb * MB), links, changed


# --- reading ----------------------------------------------------------------------------------------------------------


def test_without_a_declared_folder_nothing_is_read() -> None:
    assert read_downloads(DEFINITION, NOW, disk({}), lambda path: True).declared is False


def test_a_hard_linked_import_is_not_a_duplicate_nor_waiting() -> None:
    found = read({DL: [entry("radarr/Film/Film.mkv", 2000, links=2)], FILMS: [(f"{FILMS}/Film.mkv", 2000 * MB, 2, OLD)]})

    assert found.reason == "" and found.duplicates == () and found.waiting == ()
    assert found.files == 1


def test_a_copy_with_the_exact_size_of_a_library_file_is_a_duplicate() -> None:
    found = read({DL: [entry("radarr/Film/Film.mkv", 2000)], FILMS: [(f"{FILMS}/Film (2020).mkv", 2000 * MB, 1, OLD)]})

    assert found.duplicates == (("radarr/Film/Film.mkv", 2000 * MB),)
    assert found.waiting == ()


def test_a_duplicate_of_music_is_found_in_the_music_library() -> None:
    found = read({DL: [entry("lidarr/Album/01.flac", 150)], MUSIC: [(f"{MUSIC}/Artist/Album/01.flac", 150 * MB, 1, OLD)]})

    assert [name for name, _ in found.duplicates] == ["lidarr/Album/01.flac"]


def test_an_old_file_nobody_imported_is_waiting_and_grouped_by_folder() -> None:
    found = read({DL: [entry("lidarr/A/01.flac", 150), entry("lidarr/A/02.flac", 160), entry("radarr/Film/F.mkv", 4000)]})

    assert found.waiting == (
        Waiting("radarr", 1, 4000 * MB, 100.0),
        Waiting("lidarr", 2, 310 * MB, 100.0),
    )


def test_a_file_changed_a_moment_ago_is_not_waiting_yet() -> None:
    assert read({DL: [entry("radarr/F/F.mkv", 4000, changed=YOUNG)]}).waiting == ()


def test_small_files_are_never_judged_but_an_executable_is_whatever_its_size() -> None:
    found = read({DL: [entry("radarr/F/sub.srt", 0.1), entry("radarr/F/crack.EXE", 0.2), entry("tv/x/setup.msi", 3)]})

    assert found.waiting == () and found.duplicates == ()
    assert found.executables == ("radarr/F/crack.EXE", "tv/x/setup.msi")


def test_a_file_at_the_root_of_the_folder_is_grouped_under_the_folder_name() -> None:
    assert read({DL: [(f"{DL}/loose.mkv", 500 * MB, 1, OLD)]}).waiting[0].folder == "completed"


def test_a_folder_that_is_not_there_is_not_read() -> None:
    found = read_downloads(DECLARED, NOW, disk({}), lambda path: path != FILMS)

    assert found.reason == f"{FILMS} is not a directory"


def test_too_many_files_is_not_read_rather_than_judged_on_a_part() -> None:
    many = {DL: [entry(f"radarr/{index}.mkv", 200) for index in range(6)]}

    assert read(many, replace(DECLARED, downloads_max_files=5)).reason.startswith("more than 5 files")


def test_too_long_is_not_read_either() -> None:
    ticks = iter(range(0, 1000, 30))

    assert read({DL: [entry("radarr/a.mkv", 200)]}, clock=lambda: float(next(ticks))).reason.startswith("more than")


def test_a_failing_disk_is_a_reason_never_a_crash() -> None:
    def broken(root: str) -> Iterator[Entry]:
        raise OSError("stale handle")
        yield  # pragma: no cover

    assert "OSError" in read_downloads(DECLARED, NOW, broken, lambda path: True).reason


def test_on_a_real_filesystem_links_sizes_and_executables_are_read(tmp_path: Path) -> None:
    library, folder = tmp_path / "Films", tmp_path / "completed"
    (library).mkdir()
    (folder / "radarr").mkdir(parents=True)
    imported = library / "Film.mkv"
    imported.write_bytes(b"x" * 2 * MB)
    os.link(imported, folder / "radarr" / "Film.mkv")
    (folder / "radarr" / "copy.mkv").write_bytes(b"x" * 2 * MB)
    (folder / "radarr" / "other.mkv").write_bytes(b"y" * 3 * MB)
    (folder / "radarr" / "run.bat").write_text("echo")
    definition = replace(DECLARED, downloads=(str(folder),), downloads_libraries=(str(library),), downloads_min_mb=1, downloads_waiting_hours=1)

    found = read_downloads(definition, NOW + timedelta(days=36500))

    assert found.reason == ""
    assert [name for name, _ in found.duplicates] == [os.path.join("radarr", "copy.mkv")]
    assert [group.folder for group in found.waiting] == ["radarr"] and found.waiting[0].files == 1
    assert found.executables == (os.path.join("radarr", "run.bat"),)


# --- judging ----------------------------------------------------------------------------------------------------------


def test_nothing_declared_is_skipped_and_says_so() -> None:
    result = judged(DownloadsReading(declared=False))

    assert result is not None and result.status == SKIPPED and result.summary == "no download folder declared"


def test_without_a_reading_the_control_is_absent() -> None:
    assert judged(None) is None


def test_a_clean_folder_passes() -> None:
    result = judged(DownloadsReading(files=731))

    assert result is not None and result.status == OK
    assert result.summary == "731 file(s) read, no duplicate, nothing waiting for more than 72 h, no executable"


def test_a_folder_that_could_not_be_read_is_unknown_never_clean() -> None:
    result = judged(DownloadsReading(reason="/x is not a directory"))

    assert result is not None and result.status == UNKNOWN and result.summary == "not read: /x is not a directory"


def test_waiting_files_are_to_watch_with_a_line_per_folder() -> None:
    reading = DownloadsReading(files=731, waiting=(Waiting("lidarr", 60, 24 * GB, 653.0), Waiting("radarr", 2, 5 * GB, 100.0)))
    result = judged(reading)

    assert result is not None and result.status == WARNING and result.finding == "downloads_waiting"
    assert result.summary == "731 file(s) read: 0 duplicate(s) (0.0 GB), 62 waiting for more than 72 h (29.0 GB), 0 executable(s)"
    assert result.details == (
        "lidarr: 60 file(s) waiting, 24.0 GB, the oldest for 27 day(s)",
        "radarr: 2 file(s) waiting, 5.0 GB, the oldest for 4 day(s)",
    )


def test_duplicates_are_told_once_they_weigh_the_declared_volume() -> None:
    big = DownloadsReading(files=3, duplicates=(("radarr/F/F.mkv", 4 * GB),))
    small = DownloadsReading(files=3, duplicates=(("radarr/F/F.mkv", GB // 4),))

    assert must(big).finding == "downloads_duplicates"
    assert must(small).status == OK


def test_an_executable_is_to_fix_and_comes_first() -> None:
    reading = DownloadsReading(files=9, executables=("radarr/F/crack.exe",), waiting=(Waiting("radarr", 1, 4 * GB, 100.0),))
    result = judged(reading)

    assert result is not None and result.status == CRITICAL and result.finding == "downloads_executable"
    assert result.details[0] == "executable: radarr/F/crack.exe"


def test_the_owner_may_ignore_a_finding_and_the_others_still_count() -> None:
    severity = {**DECLARED.severity, "downloads_waiting": "ignore"}
    waiting = DownloadsReading(files=3, waiting=(Waiting("lidarr", 2, GB, 100.0),))

    ignored = judged(waiting, replace(DECLARED, severity=severity))
    mixed = judged(replace(waiting, executables=("a.exe",)), replace(DECLARED, severity=severity))

    assert ignored is not None and ignored.status == SKIPPED and ignored.summary == "download findings are ignored"
    assert mixed is not None and mixed.status == CRITICAL


# --- the sentences ----------------------------------------------------------------------------------------------------


def test_every_sentence_of_the_control_is_told_in_french_and_in_english() -> None:
    reading = DownloadsReading(
        files=731, duplicates=(("radarr/F/F.mkv", 4 * GB),), waiting=(Waiting("lidarr", 60, 24 * GB, 653.0),), executables=("radarr/F/crack.exe",)
    )
    result = judged(reading)
    assert result is not None
    texts = (result.summary, *result.details, "no download folder declared", "download findings are ignored",
             "731 file(s) read, no duplicate, nothing waiting for more than 72 h, no executable")

    for lang in ("fr", "en"):
        t = translator_for(lang)

        for text in texts:
            assert say(t, text) != text or lang == "en", text

    t = translator_for("fr")
    assert say(t, "lidarr: 60 file(s) waiting, 24.0 GB, the oldest for 27 day(s)") == "lidarr : 60 fichier(s) en attente, 24.0 Go, le plus ancien depuis 27 jour(s)"
    assert say(t, "executable: radarr/F/crack.exe") == "exécutable : radarr/F/crack.exe"
    assert say(t, "no download folder declared") == "aucun dossier de téléchargement déclaré"
    assert say(t, result.summary).startswith("731 fichier(s) lu(s) : 1 doublon(s) (4.0 Go)")
