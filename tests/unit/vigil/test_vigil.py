"""The vigil and its Gotify notifications (2.0, 2026-10-09)."""

from __future__ import annotations

import json
from pathlib import Path

from aistack.cli import vigil
from aistack.dock import proposals as store
from aistack.health.cockpit import HealthCockpit, HealthDomain
from aistack.hosts.health import evaluate_silent_hosts
from aistack.contracts.host_silence import HostSilence
from aistack.i18n import translator_for
from aistack.vigil import notify, snapshot

T = translator_for("fr")


def _proposal(id_: str, status: str) -> store.Proposal:
    return store.Proposal(id_, "wordpress", [], "nouvelle version de sécurité", "fabrice", "2026-10-09T08:00:00+00:00", status)


def _snapshot(score: int, *findings: snapshot.SnapshotFinding) -> snapshot.Snapshot:
    return snapshot.Snapshot("2026-10-09T08:00:00+00:00", score, 70, findings)


def _finding(domain: str, subject: str, kind: str, message: tuple = ()) -> snapshot.SnapshotFinding:
    return snapshot.SnapshotFinding(snapshot.finding_key(domain, subject, kind), domain, subject, f"{subject} text", message)


def test_the_first_pass_only_takes_note() -> None:
    found, state = notify.events(T, notify.State(), _snapshot(81, _finding("Tests PRA", "vikunja", "x")), [_proposal("p1", store.PROPOSED)])
    assert found == []
    assert state.score == 81 and state.findings and state.proposals == {"p1": store.PROPOSED}


def test_a_new_silent_host_rings_and_is_said_once() -> None:
    previous = notify.State(known=True, score=81, findings=(), proposals={})
    (finding,) = evaluate_silent_hosts([HostSilence("raspberry", "/media/BACKUP/x", problem="not mounted")])
    cockpit = HealthCockpit(domains=(HealthDomain("Hôtes", True, (finding,)),))
    now = snapshot.take(cockpit, 81, 70)

    found, state = notify.events(T, previous, now, [])
    (event,) = found
    assert event.urgent and event.line.startswith("Hôte silencieux — Aucun relevé du collecteur de l'hôte raspberry")

    again, _ = notify.events(T, state, now, [])
    assert again == []


def test_a_failed_restore_test_rings() -> None:
    previous = notify.State(known=True, score=81, findings=(), proposals={})
    failed = _finding(
        "Tests PRA", "immich", notify.PRA_FAILED,
        message=((notify.PRA_FAILED, (("service", "immich"),)),),
    )
    found, _ = notify.events(T, previous, _snapshot(81, failed), [])
    (event,) = found
    assert event.urgent and "immich" in event.line and event.line.startswith("Test de restauration échoué")


def test_the_health_going_down_lists_its_new_findings() -> None:
    old = _finding("Services", "nginx", "a")
    previous = notify.State(known=True, score=81, findings=(old.key,), proposals={})
    new = _finding("Stockage", "/media", "b")
    found, state = notify.events(T, previous, _snapshot(76, old, new), [])
    assert [e.line for e in found] == ["Santé en baisse : 81 → 76/100.", "· /media text"]
    assert not any(e.urgent for e in found)
    message = notify.compose(T, found)
    assert message is not None and message.title == "AIStack — 1 nouveauté(s)" and message.priority == notify.NORMAL

    # Going back up says nothing.
    up, _ = notify.events(T, state, _snapshot(90, old), [])
    assert up == []


def test_the_dock_proposed_then_rolled_back() -> None:
    previous = notify.State(known=True, score=81, findings=(), proposals={})
    found, state = notify.events(T, previous, None, [_proposal("p1", store.PROPOSED)])
    assert [e.line for e in found] == ["Dock : mise à jour de wordpress proposée par fabrice, en attente de validation."]

    found, state = notify.events(T, state, None, [_proposal("p1", store.VALIDATED)])
    assert found == []
    found, state = notify.events(T, state, None, [_proposal("p1", store.ROLLED_BACK)])
    (event,) = found
    assert event.urgent and "revenue en arrière" in event.line


def test_gotify_gets_one_grouped_message_with_its_token() -> None:
    sent: list[tuple[str, dict, dict]] = []
    gotify = notify.Gotify.from_environment({notify.URL_VARIABLE: "https://gotify.example/", notify.TOKEN_VARIABLE: "s3cret"})
    assert gotify is not None
    message = notify.compose(T, [notify.Event("dock", "a"), notify.Event("host", "b", urgent=True)])
    assert message is not None
    gotify.send(message, click="http://gigabyte:8186/console.html", post=lambda url, data, headers: sent.append((url, json.loads(data), headers)))

    ((url, payload, headers),) = sent
    assert url == "https://gotify.example/message" and headers["X-Gotify-Key"] == "s3cret"
    assert payload["message"] == "a\nb" and payload["priority"] == notify.URGENT
    assert payload["extras"]["client::notification"]["click"]["url"].endswith("/console.html")


def test_no_gotify_without_both_variables() -> None:
    assert notify.Gotify.from_environment({notify.URL_VARIABLE: "https://g"}) is None


def test_a_pass_keeps_its_state_and_retries_when_gotify_fails(tmp_path: Path, capsys) -> None:
    snapshot.write(_snapshot(81), tmp_path)
    assert vigil.one_pass(tmp_path, None, dry_run=False, render=False) == 0
    assert "first pass" in capsys.readouterr().out

    snapshot.write(_snapshot(70, _finding("Services", "nginx", "a")), tmp_path)

    class Down(notify.Gotify):
        def send(self, message, click="", post=None):  # type: ignore[override]
            raise OSError("connection refused")

    assert vigil.one_pass(tmp_path, Down("https://g", "t"), dry_run=False, render=False) == 1
    assert notify.read_state(tmp_path).score == 81  # not noted: tried again
    assert vigil.one_pass(tmp_path, None, dry_run=False, render=False) == 0
    out = capsys.readouterr().out
    assert "Santé en baisse : 81 → 70/100." in out and "notifications off" in out
    assert notify.read_state(tmp_path).score == 70


def test_the_snapshot_round_trips(tmp_path: Path) -> None:
    taken = _snapshot(81, _finding("Tests PRA", "immich", "k", message=(("k", (("service", "immich"),)),)))
    snapshot.write(taken, tmp_path)
    assert snapshot.read(tmp_path) == taken


def test_gotify_is_called_as_aistack_and_a_refusal_says_why(monkeypatch) -> None:
    import io
    import urllib.error

    seen = {}

    def refuse(request, timeout):
        seen["agent"] = request.get_header("User-agent")
        raise urllib.error.HTTPError(
            request.full_url, 403, "Forbidden", {"Server": "cloudflare"}, io.BytesIO(b"error code: 1010")
        )

    monkeypatch.setattr(notify.urllib.request, "urlopen", refuse)
    gotify = notify.Gotify("https://gotify.example", "t")
    try:
        gotify.send(notify.Message("t", "m", notify.NORMAL))
    except notify.GotifyRefused as error:
        said = str(error)
    assert seen["agent"].startswith("AIStack-vigil")
    assert said == "HTTP 403 from https://gotify.example/message (server: cloudflare): error code: 1010"


def test_a_new_installation_gets_its_architecture_and_its_graph_once(tmp_path: Path):
    """2.0.0-rc1: nothing else renders them on a new installation."""

    from aistack.cli.vigil import first_renders

    ran: list[str] = []

    assert first_renders(tmp_path, ran.append) == ["aistack.cli.architecture_render", "aistack.cli.timemachine_rebuild"]

    (tmp_path / "architecture.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "timemachine" / "graph").mkdir(parents=True)
    assert first_renders(tmp_path, ran.append) == []
    assert len(ran) == 2


def _invalid(name: str = "hosts.yml") -> dict[str, str]:
    return {"name": name, "error": "ScannerError: not YAML (line 2, column 1)", "last_valid_copy": "/data/hosts.yml.avant-observe-1"}


def test_a_declaration_that_stops_being_read_is_said_once_and_urgently() -> None:
    previous = notify.State(known=True, score=81, findings=(), proposals={})

    found, state = notify.events(T, previous, None, [], [_invalid()])

    assert [event.kind for event in found] == ["declaration"]
    assert found[0].urgent
    assert "hosts.yml" in found[0].line and "line 2" in found[0].line and "avant-observe-1" in found[0].line
    again, _ = notify.events(T, state, None, [], [_invalid()])
    assert again == []


def test_a_declaration_read_again_and_broken_again_is_said_again() -> None:
    previous = notify.State(known=True, score=81, findings=(), proposals={}, invalid=("hosts.yml",))

    _, state = notify.events(T, previous, None, [], [])
    found, _ = notify.events(T, state, None, [], [_invalid()])

    assert state.invalid == ()
    assert [event.kind for event in found] == ["declaration"]


def test_the_first_pass_only_notes_what_is_invalid() -> None:
    found, state = notify.events(T, notify.State(), None, [], [_invalid()])

    assert found == [] and state.invalid == ("hosts.yml",)


def test_the_invalid_names_survive_the_state_file(tmp_path) -> None:
    notify.write_state(tmp_path, notify.State(known=True, invalid=("a.yml", "b.yml")))

    assert notify.read_state(tmp_path).invalid == ("a.yml", "b.yml")


def test_the_message_has_a_line_in_french_too() -> None:
    from aistack.i18n import translator_for

    fr = translator_for("fr")

    line = fr("notify.event.declaration_invalid", name="hosts.yml", error="x", copy="y")

    assert "hosts.yml" in line and "Déclaration" in line


def test_the_quality_loop_runs_every_pass() -> None:
    """CADRAGE 2026-11-29, boucle-qualite-reponses-ia, decision 3: automatic
    every pass, through the same `RENDERS` mechanism as the other renders."""

    assert "aistack.cli.ai_quality_loop" in vigil.RENDERS


# --------------------------------------------------------------------
# Self-monitoring of the render pipeline (CADRAGE 2026-11-29,
# auto-detection-pannes-pipeline-rendu, point 7)
# --------------------------------------------------------------------


def test_both_watched_renders_are_in_renders() -> None:
    from aistack.vigil import self_monitoring

    assert set(self_monitoring.WATCHED) <= set(vigil.RENDERS)


def test_render_records_a_watched_module_s_outcome_and_leaves_the_others_to_plain_run(
    monkeypatch, tmp_path: Path
) -> None:
    from aistack.vigil import self_monitoring

    monkeypatch.setattr(vigil, "first_renders", lambda generated: [])
    monkeypatch.setattr(vigil, "_assess", lambda generated: None)
    monkeypatch.setattr(vigil, "_boot_check", lambda generated: None)

    watched_calls = []
    plain_calls = []

    def fake_watched(module: str) -> tuple[bool, str]:
        watched_calls.append(module)
        return (module != "aistack.cli.console_render"), "ValueError: boom"

    monkeypatch.setattr(vigil, "_run_watched", fake_watched)
    monkeypatch.setattr(vigil, "_run", lambda module: plain_calls.append(module))

    vigil._render(tmp_path)

    assert set(watched_calls) == set(self_monitoring.WATCHED)
    assert "aistack.cli.declarations_observe" in plain_calls
    assert "aistack.cli.console_render" not in plain_calls

    state = self_monitoring.read_state(tmp_path / "self-monitoring.json")
    assert state["aistack.cli.console_render"]["ok"] is False
    assert state["aistack.cli.console_render"]["detail"] == "ValueError: boom"
    assert state["aistack.cli.health_render"]["ok"] is True


def test_run_watched_catches_a_timeout_as_a_failure(monkeypatch) -> None:
    import subprocess as subprocess_module

    def fake_run(*args, **kwargs):
        raise subprocess_module.TimeoutExpired(cmd="x", timeout=900)

    monkeypatch.setattr(vigil.subprocess, "run", fake_run)

    ok, detail = vigil._run_watched("aistack.cli.console_render")

    assert ok is False
    assert "900" in detail
