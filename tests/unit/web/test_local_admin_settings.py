"""Settings' fallback-administrator password section (CADRAGE 2026-11-29,
gestion-utilisateurs): administrators only, changed without a restart,
and a link to Pocket ID's own admin screen for everything else."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from aistack.authentication.local_admin import verify_password
from aistack.i18n import Language, Languages
from aistack.instance.setup_wizard import MINIMUM_PASSWORD
from aistack.web.app import WebPaths, create_app
from aistack.web.exposure import Listeners
from tests.unit.web_signed_in import as_user, signed_in

LISTENERS = Listeners(public_port=8183, lan_port=8186)
LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))
NEW_PASSWORD = "a" * MINIMUM_PASSWORD


def client(tmp_path: Path, port: int = 8186) -> TestClient:
    app = create_app(tmp_path, LISTENERS, LANGUAGES, WebPaths())
    return TestClient(app, base_url=f"http://testserver:{port}", follow_redirects=False)


def test_a_short_password_is_refused(tmp_path: Path) -> None:
    web = signed_in(client(tmp_path))
    reply = web.post("/settings/local-admin/password", data={"password": "short", "again": "short"})

    assert reply.status_code == 303 and "local_admin=short" in reply.headers["location"]
    assert web.app.state.authentication.credentials.local_admin_hash == ""  # type: ignore[attr-defined]


def test_mismatched_passwords_are_refused(tmp_path: Path) -> None:
    web = signed_in(client(tmp_path))
    reply = web.post(
        "/settings/local-admin/password", data={"password": NEW_PASSWORD, "again": NEW_PASSWORD + "x"}
    )

    assert reply.status_code == 303 and "local_admin=differs" in reply.headers["location"]
    assert web.app.state.authentication.credentials.local_admin_hash == ""  # type: ignore[attr-defined]


def test_a_valid_change_is_saved_and_takes_effect_without_a_restart(tmp_path: Path) -> None:
    admin = client(tmp_path)
    web = signed_in(admin)

    reply = web.post("/settings/local-admin/password", data={"password": NEW_PASSWORD, "again": NEW_PASSWORD})
    assert reply.status_code == 303 and "local_admin=saved" in reply.headers["location"]

    authentication = web.app.state.authentication  # type: ignore[attr-defined]
    assert verify_password(NEW_PASSWORD, authentication.credentials.local_admin_hash)

    # Persisted, not only applied in memory: a fresh read of the store carries it too.
    from aistack.instance.setup_wizard import sign_in_values

    stored = sign_in_values(tmp_path)
    assert stored[authentication.definition.local_admin_env] == authentication.credentials.local_admin_hash

    # And the running process accepts it at once, on the very client that changed it
    # (same `Authentication`, no restart in between) — the local sign-in form itself.
    anonymous = TestClient(admin.app, base_url="http://testserver:8186", follow_redirects=False)
    form = anonymous.get("/login/local").text
    token = re.search(r'name="csrf" value="([^"]+)"', form)
    assert token is not None
    signed = anonymous.post("/login/local", data={"password": NEW_PASSWORD, "csrf": token.group(1)})
    assert signed.status_code == 303


def test_the_page_names_whether_a_password_is_set(tmp_path: Path) -> None:
    web = signed_in(client(tmp_path))
    assert "auth.local_admin_settings" not in web.get("/settings?lang=en").text  # keys resolved, not leaked

    page = web.get("/settings?lang=en").text
    assert 'id="local-admin"' in page
    assert "No fallback password is set" in page

    web.post("/settings/local-admin/password", data={"password": NEW_PASSWORD, "again": NEW_PASSWORD})
    assert "A fallback password is set." in web.get("/settings?lang=en").text


def test_the_section_links_to_pocket_id_s_own_admin_screen(tmp_path: Path) -> None:
    web = signed_in(client(tmp_path))
    authentication = web.app.state.authentication  # type: ignore[attr-defined]

    page = web.get("/settings?lang=en").text
    assert f'href="{authentication.definition.issuer}/settings/admin/users"' in page


def test_nobody_signed_out_sees_or_changes_the_fallback_password(tmp_path: Path) -> None:
    web = client(tmp_path)

    assert 'id="local-admin"' not in web.get("/settings").text
    reply = web.post("/settings/local-admin/password", data={"password": NEW_PASSWORD, "again": NEW_PASSWORD})
    assert reply.status_code in (303, 401, 403)


def test_a_non_admin_cannot_change_the_fallback_password(tmp_path: Path) -> None:
    web = as_user(client(tmp_path))

    reply = web.post("/settings/local-admin/password", data={"password": NEW_PASSWORD, "again": NEW_PASSWORD})

    assert reply.status_code in (303, 401, 403)
    assert 'id="local-admin"' not in web.get("/settings").text
    assert web.app.state.authentication.credentials.local_admin_hash == ""  # type: ignore[attr-defined]
