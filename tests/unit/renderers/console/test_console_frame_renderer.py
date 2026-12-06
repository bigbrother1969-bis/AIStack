"""
The frame the consoles share (`ADR-0038`, B5b): one left column, drawn once, and the styles cut out of the console's own.
"""

from __future__ import annotations

from aistack.i18n import Language, Languages, translator_for
from aistack.renderers.console.frame import ASIDE_STYLE, BANNER_STYLE, FRAME_STYLE
from aistack.renderers.console.html import render_aside, render_html
from aistack.renderers.console.pages import (
    GHE_PATH,
    HELP_PATH,
    LEGAL_PATH,
    LICENSE_PATH,
)

LANGUAGES = Languages(reference="fr", available=(Language("fr", "Français"), Language("en", "English")))


def test_the_aside_is_the_one_the_full_console_carries():
    aside = render_aside(translator_for("en"), LANGUAGES, None, "2.6.0")
    page = render_html((), lang="en", languages=LANGUAGES, version="2.6.0")

    assert aside in page


def test_the_aside_holds_the_logo_the_notices_the_link_to_the_method_and_the_session():
    aside = render_aside(translator_for("en"), LANGUAGES, None, "2.6.0", top_href="/home")

    assert 'class="lockup"' in aside and 'href="/home"' in aside
    for path in (HELP_PATH, LEGAL_PATH, LICENSE_PATH, GHE_PATH):
        assert f'href="{path}"' in aside
    assert "<!--aistack:session-->" in aside and 'class="settings-link"' in aside
    assert "Version 2.6.0" in aside


def test_the_styles_come_from_the_console_and_say_what_a_page_needs():
    assert ".console-layout" in ASIDE_STYLE and ".aside-ghe" in ASIDE_STYLE and ".console-aside" in ASIDE_STYLE
    assert ".health-cartouche" in BANNER_STYLE and ".disk-gauges" in BANNER_STYLE and ".gauge-fill" in BANNER_STYLE
    assert ".badge-clean" in BANNER_STYLE and ".page-nav" in FRAME_STYLE
    assert ".card {" not in FRAME_STYLE
