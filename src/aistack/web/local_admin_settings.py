"""Settings' "Administrateur de secours" section, for administrators on
both listeners (ADR-0023 § 5; CADRAGE 2026-11-29, gestion-utilisateurs).

The fallback administrator is one account, one password — not a list of
people, so it stays out of the Profiles section
(`aistack.web.profiles`), which only ever assigns a *profile* to a
Pocket ID identifier that already exists elsewhere. Changing this
password persists the new scrypt hash the same way the installation
assistant does at the very first boot
(`aistack.instance.setup_wizard.keep_sign_in`, the `secrets/sign_in.json`
store) and applies it to this process at once
(`aistack.web.authentication.set_local_admin_hash`) — no restart needed.

Pocket ID accounts themselves — creating one, changing *their*
password — are out of AIStack's reach: Pocket ID is the authority, not
AIStack. This section only links to Pocket ID's own admin screen for
that (`{issuer}/settings/admin/users` — Pocket ID's fixed path, the
same on every instance)."""

from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, Response

from aistack.authentication.local_admin import hash_password
from aistack.i18n import Translator
from aistack.instance import setup_wizard as wizard
from aistack.renderers.text import escape_text
from aistack.web.authentication import ADMIN_ACTION, Authentication, current_session, set_local_admin_hash
from aistack.web.exposure import PUBLIC

router = APIRouter(dependencies=[PUBLIC])
PASSWORD_PATH = "/settings/local-admin/password"
ANCHOR = "local-admin"

# Literal keys, so the catalog test sees every one of them.
NOTICES = {
    "saved": "auth.local_admin_settings.notice.saved",
    "short": "auth.local_admin_settings.notice.short",
    "differs": "auth.local_admin_settings.notice.differs",
}

_INPUT = (
    "min-height:32px;padding:0 .5rem;border:1px solid #c6d0dc;border-radius:6px;"
    "font-size:.85rem;min-width:14rem;box-sizing:border-box"
)


def _authentication(request: Request) -> Authentication:
    return request.app.state.authentication


def local_admin_section(request: Request, t: Translator) -> str:
    authentication = _authentication(request)
    session = current_session(request)
    token = escape_text(session.csrf) if session is not None else ""

    notice = request.query_params.get("local_admin", "")
    notice_html = ""
    if notice in NOTICES:
        colour = "#e8f5e9;border:1px solid #a5d6a7" if notice == "saved" else "#fdecea;border:1px solid #e0a0a0"
        notice_html = (
            f'<p role="status" style="padding:.6rem .9rem;border-radius:6px;background:{colour}">'
            f"{escape_text(t(NOTICES[notice]))}</p>"
        )

    state_key = (
        "auth.local_admin_settings.state.set"
        if authentication.credentials.local_admin_hash
        else "auth.local_admin_settings.state.unset"
    )
    pocket_id_admin = escape_text(authentication.definition.issuer + "/settings/admin/users")

    return "".join(
        [
            f'<section class="auth-settings" id="{ANCHOR}">',
            f'<h2>{escape_text(t("auth.local_admin_settings.heading"))}</h2>',
            f'<p>{escape_text(t("auth.local_admin_settings.intro"))}</p>',
            notice_html,
            f'<p>{escape_text(t(state_key))}</p>',
            f'<form method="post" action="{PASSWORD_PATH}" '
            'style="display:flex;gap:.4rem;align-items:center;flex-wrap:wrap">',
            f'<input type="hidden" name="csrf" value="{token}">',
            '<input type="password" name="password" autocomplete="new-password" '
            f'style="{_INPUT}" placeholder="{escape_text(t("auth.local_admin_settings.placeholder.password"))}" '
            f'title="{escape_text(t("auth.local_admin_settings.tooltip.password"))}">',
            '<input type="password" name="again" autocomplete="new-password" '
            f'style="{_INPUT}" placeholder="{escape_text(t("auth.local_admin_settings.placeholder.again"))}" '
            f'title="{escape_text(t("auth.local_admin_settings.tooltip.again"))}">',
            f'<button type="submit" title="{escape_text(t("auth.local_admin_settings.tooltip.save"))}">'
            f'{escape_text(t("auth.local_admin_settings.save"))}</button>',
            "</form>",
            f'<h3>{escape_text(t("auth.local_admin_settings.pocket_id_heading"))}</h3>',
            f'<p>{escape_text(t("auth.local_admin_settings.pocket_id_intro"))}</p>',
            f'<p><a href="{pocket_id_admin}" target="_blank" rel="noopener" '
            f'title="{escape_text(t("auth.local_admin_settings.tooltip.pocket_id"))}">'
            f'{escape_text(t("auth.local_admin_settings.pocket_id_link"))}</a></p>',
            "</section>",
        ]
    )


def _back(notice: str) -> RedirectResponse:
    return RedirectResponse(f"/settings?local_admin={notice}#{ANCHOR}", status_code=303)


@router.post(PASSWORD_PATH, include_in_schema=False, dependencies=[ADMIN_ACTION])
def change_password(request: Request, password: str = Form(""), again: str = Form("")) -> Response:
    if len(password) < wizard.MINIMUM_PASSWORD:
        return _back("short")
    if password != again:
        return _back("differs")

    authentication = _authentication(request)
    generated = request.app.state.generated_dir
    new_hash = hash_password(password)
    wizard.keep_sign_in(generated, authentication.definition.local_admin_env, new_hash)
    set_local_admin_hash(authentication, new_hash)
    return _back("saved")
