"""The sentences of the controls, told in the owner's language (ADR-0032)."""

from __future__ import annotations


from aistack.boot_checks.catalogue import evaluate_extra, settled_since
from aistack.boot_checks.controls import Reading, evaluate, evaluate_companion
from aistack.boot_checks.definition import BootChecksDefinition
from aistack.boot_checks.disks import DiskReading
from aistack.boot_checks.monitor import MonitorReading
from aistack.boot_checks.phrases import RULES, say
from aistack.i18n import translator_for
from tests.unit.boot_checks.test_controls import DEFINITION as BASE, LATER, facts
from tests.unit.boot_checks.test_systems import machine
from aistack.boot_checks.systems import SystemsReading
from tests.unit.boot_checks.test_disks import GOOD, OLD_REPORT, details, disks_of, entry

FR = translator_for("fr")
EN = translator_for("en")
WIDE = BootChecksDefinition(
    expected_containers=("web", "db", "olala"),
    expected_stopped=("olala",),
    mounts=("/", "/media/Data"),
    docker_user_rules=6,
    probes={"proxy": 200},
    database_containers=("app_db", "other_db"),
    expected_monitors=("Pi-hole",),
)


def _every_sentence() -> set[str]:
    """What the controls say across the situations that make them speak: good, bad, not read, not declared."""

    said: set[str] = set()
    cases = [
        (facts(), WIDE),
        (facts(failed_units=("a", "b"), mounts=("/",), containers=(), docker_user_rules=7, probes={"proxy": 502}, ups="OB DISCHRG", kvm_modules=True, previous_boot_clean=True), WIDE),
        (facts(failed_units=None, mounts=None, containers=None, docker_user_rules=None, probes=None, ups=None, kvm_modules=None, previous_boot_clean=None, sources={"ups": "error: x"}), WIDE),
        (facts(probes={}), WIDE),
        (facts(), BootChecksDefinition()),
        (facts(), BASE),
    ]

    for seen, definition in cases:
        for reading in (None, Reading(True, 0), Reading(True, 2), Reading(False, 0, ""), Reading(False, 0, "a note of its own")):
            for monitors in (None, MonitorReading(False, "refused"), MonitorReading(True, "", {"Pi-hole": 1, "x": 0, "y": 2}), MonitorReading(True, "", {"a": 1})):
                for result in evaluate(seen, definition, LATER, reading, reading, monitors):
                    said.update([result.summary, *result.details])

                settled = settled_since(seen, definition, LATER)

                for chosen in (("database_recovery", "kernel_disk_errors", "restart_cause", "backup_after_restart", "memory"),):
                    for extra in (
                        facts(database_recovery={"app_db": 1, "other_db": 0}, kernel_disk_errors=2, stop_reason="ups", memory_pressure=30.0, swap_used_percent=90),
                        facts(database_recovery={"app_db": 0, "other_db": 0}, kernel_disk_errors=0, stop_reason="requested", memory_pressure=1.0, swap_used_percent=1),
                        facts(database_recovery={"app_db": 0}, stop_reason="unknown"),
                        facts(database_recovery=None, kernel_disk_errors=None, stop_reason=None, memory_pressure=None, swap_used_percent=None),
                    ):
                        for result in evaluate_extra(chosen, extra, definition, reading, settled):
                            said.add(result.summary)

    for throttled in (0x50005, 0x50000, 0, None):
        for result in evaluate_companion("pi", facts(throttled=throttled, sources={"throttled": "ok"}), "", WIDE, LATER):
            said.update([result.summary, *result.details])

    said.update(result.summary for result in evaluate_companion("pi", None, "", WIDE, LATER))

    aged = BootChecksDefinition(disk_old_hours=50000)
    readings = (
        None,
        DiskReading(False, "refused"),
        DiskReading(True, "", ()),
        disks_of((entry(hours=60000), GOOD), (entry("sdb", status=2), details(**{"199": (9, 2)})), (entry("sdc"), details(**{"5": (3, 0)}))),
        disks_of((entry(), details(**{"9": (1, 1)})), (entry("sdb", collected=OLD_REPORT), GOOD), (entry("sdc"), None)),
        disks_of((entry(), GOOD)),
    )

    machines = (
        None,
        SystemsReading(False, "Beszel did not answer"),
        SystemsReading(True, "", ()),
        SystemsReading(True, "", (machine(), machine("pi", temp=61.8))),
        SystemsReading(True, "", (machine("a", status="down", last="2026-11-26 12:50:00Z"), machine("b", disk=95.0, memory=99.0, temp=85.0), machine("c", disk=None, memory=None, temp=None))),
        SystemsReading(True, "", (machine("c", disk=None, memory=None, temp=None),)),
    )

    for definition in (WIDE, BootChecksDefinition(severity={"system_down": "ignore", "system_pressure": "ignore"})):
        for systems in machines:
            for result in evaluate(facts(), definition, LATER, Reading(True, 0), Reading(True, 0), None, None, systems):
                said.update([result.summary, *result.details])

    for definition in (WIDE, aged, BootChecksDefinition(severity={"disk_attribute": "ignore", "disk_failing": "ignore"})):
        for disks in readings:
            for result in evaluate(facts(), definition, LATER, Reading(True, 0), Reading(True, 0), None, disks):
                said.update([result.summary, *result.details])

    said.update(_copy_and_restore_sentences())
    said.update(_recurrence_sentences())

    return said


def _recurrence_sentences() -> set[str]:
    from aistack.boot_checks.recurrence import Recurrence, RecurrenceReading

    said: set[str] = set()
    again = Recurrence("database_recovery", 3, "2026-11-24", True)
    past = Recurrence("backup", 4, "2026-11-20", False)
    readings = (
        None,
        RecurrenceReading(),
        RecurrenceReading((), "2026-11-26", 3, 60),
        RecurrenceReading((again, past), "2026-10-17", 3, 60),
        RecurrenceReading((past,), "2026-10-17", 3, 60),
    )

    for definition in (BootChecksDefinition(), BootChecksDefinition(severity={"anomaly_recurring": "ignore"})):
        for reading in readings:
            for result in evaluate(facts(), definition, LATER, recurrence=reading):
                said.update([result.summary, *result.details])

    return said


def _copy_and_restore_sentences() -> set[str]:
    from datetime import timedelta

    from aistack.boot_checks.controls import RestoreGap, RestoreReading
    from aistack.boot_checks.facts import Copy

    said: set[str] = set()
    declared = BootChecksDefinition(copies={"rescue": 9, "snapshots": 3, "gone": 5, "bad": 5, "unseen": 5})
    mixes = (
        facts(sources={"copies": "absent"}),
        facts(copies=None, sources={"copies": "error: boom"}),
        facts(copies={"rescue": Copy(LATER - timedelta(days=4), 1), "snapshots": Copy(LATER - timedelta(days=1), 3), "gone": Copy(LATER, 1), "bad": Copy(LATER, 1), "unseen": Copy(LATER, 1)}),
        facts(copies={"rescue": Copy(LATER - timedelta(days=20), 1), "snapshots": Copy(None, 0), "gone": Copy(None, 0, "denied"), "bad": Copy(LATER, 1)}),
        facts(copies={"rescue": Copy(LATER, 1), "snapshots": Copy(LATER, 1), "gone": Copy(None, 0, "denied"), "bad": Copy(LATER, 1)}),
    )

    for definition in (BootChecksDefinition(), declared, BootChecksDefinition(copies={"rescue": 1}, severity={"copy_late": "ignore", "copy_missing": "ignore"})):
        for seen in mixes:
            for result in evaluate(seen, definition, LATER):
                said.update([result.summary, *result.details])

    restores = (
        None,
        RestoreReading(declared=False),
        RestoreReading(reason="the restore test definition cannot be read (x)"),
        RestoreReading(tests=3),
        RestoreReading(tests=3, gaps=(RestoreGap("nextcloud", "failed", LATER, 90.0), RestoreGap("wordpress", "stale", LATER - timedelta(days=100), 90.0), RestoreGap("gigabyte", "untested", None, 90.0))),
        RestoreReading(tests=3, gaps=(RestoreGap("wordpress", "stale", LATER - timedelta(days=100), 90.0),)),
    )

    for definition in (BootChecksDefinition(), BootChecksDefinition(severity={"restore_test_failed": "ignore", "restore_test_old": "ignore"})):
        for restore in restores:
            for result in evaluate(facts(), definition, LATER, restore=restore):
                said.update([result.summary, *result.details])

    said.update(_expiry_sentences())

    return said


def _expiry_sentences() -> set[str]:
    from datetime import timedelta

    from aistack.boot_checks.expiry import Expiry, ExpiryReading

    said: set[str] = set()
    wide = BootChecksDefinition(certificates=("a",), domains={"d.example": ""})
    quiet = BootChecksDefinition(certificates=("a",), domains={"d.example": ""}, severity={name: "ignore" for name in ("certificate_soon", "certificate_urgent", "certificate_invalid", "domain_soon", "domain_urgent")})
    ends = lambda days, **more: Expiry("a", LATER + timedelta(days=days), **more)  # noqa: E731
    readings = (
        None,
        ExpiryReading((ends(90),), (ends(900),)),
        ExpiryReading((ends(15),), (ends(40),)),
        ExpiryReading((ends(3),), (ends(-4),)),
        ExpiryReading((ends(90, problem="self-signed certificate"),), ()),
        ExpiryReading((Expiry("a", None, "timed out"),), (Expiry("d.example", None, "the registry does not publish the expiry (RDAP)"),)),
    )

    for definition in (BootChecksDefinition(), wide, quiet):
        for reading in readings:
            for result in evaluate(facts(), definition, LATER, expiry=reading):
                said.update([result.summary, *result.details])

    return said


def test_every_sentence_the_controls_say_is_told_in_french() -> None:
    # Names of the host (mounts, containers, monitors) and a note that is not the program's own are shown as they are.
    names = {"/", "/media/Data", "Pi-hole", "ST2000DM008-2FR102 …ABCD", "raspberry", "pi", "c", "a", "b", "x", "y", "db", "olala", "web", "a note of its own", "refused", "msi"}
    unknown = sorted(text for text in _every_sentence() if say(FR, text) == text and text not in names)

    assert unknown == []


def test_in_english_a_sentence_comes_back_as_it_was_written() -> None:
    # A recurrence names its control by the title the page gives it (tested in test_recurrence), so it is the one sentence that is not told as written.
    assert all(say(EN, text) == text for text in _every_sentence() if ": back at " not in text)


def test_the_numbers_and_names_are_kept() -> None:
    assert say(FR, "6 database(s) recovered after the start") == "6 base(s) de données récupérée(s) après le démarrage"
    assert say(FR, "2 down (Gitea, Frigate)") == "2 en panne (Gitea, Frigate)"
    assert say(FR, "1 down, 3 missing or paused (a, b, c, d, +2)") == "1 en panne, 3 absente(s) ou en pause (a, b, c, d, +2)"
    assert say(FR, "7 down") == "7 en panne"
    assert say(FR, "3 missing or paused") == "3 absente(s) ou en pause"
    assert say(FR, "proxy: 502 instead of 200") == "proxy : 502 au lieu de 200"
    assert say(FR, "proxy: not read instead of 200") == "proxy : non lu au lieu de 200"
    assert say(FR, "declared 6, found 7") == "déclaré 6, trouvé 7"
    assert say(FR, "memory pressure 0.06 %, swap 41 % in use") == "pression mémoire 0.06 %, swap utilisé à 41 %"
    assert say(FR, "storage was not read") == "stockage non lu"
    assert say(FR, "under-voltage") == "sous-tension"


def test_a_sentence_that_is_not_the_program_s_own_is_shown_as_it_is() -> None:
    assert say(FR, "Uptime Kuma did not answer (TimeoutError)") == "Uptime Kuma did not answer (TimeoutError)"
    assert say(FR, "not read: error: nope") == "non lu : error: nope"
    assert say(FR, "") == ""


def test_the_catalogs_have_every_sentence_in_both_languages() -> None:
    for key, _ in RULES:
        for translate in (FR, EN):
            assert translate(f"boot_check.phrase.{key}", n=1, running=1, declared=1, found=1, label="x", got="y", want="z", says="s", hours="36", limit="90", name="x", days="30", pct="82.2", a="1", b="2", date="2026-11-02", temp="58", peak="62", left="10", rate="5.00", used="150", total="200", when="2026-11-26 12:50", hour="01:00", domain="d", reason="r", pressure="1", swap="2", control="x", files="1", dup="1", dupgb="1.0", wait="1", waitgb="1.0", exe="1", gb="1.0") != f"boot_check.phrase.{key}"
