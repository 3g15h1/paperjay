"""The dark/light button (0.8.3): in the sidebar beside Sign out, and at the top of Ask on a phone.
A click flips whatever is on screen now (with "Automatic", what the phone or computer shows), stores
the choice where Settings -> Appearance keeps it, and Settings stays in step."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).parent.parent / "paperjay" / "static"
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
JS = STATIC / "js"


def test_sidebar_has_the_toggle_beside_sign_out():
    foot = re.search(r'<div class="foot"><span id="me"></span>(.*?)</div>', HTML).group(1)
    assert "data-theme-toggle" in foot and 'id="signout"' in foot
    assert foot.index("data-theme-toggle") < foot.index('id="signout"')
    button = re.search(r"<button[^>]*data-theme-toggle[^>]*>", foot).group(0)
    assert 'aria-label="' in button and 'title="' in button and 'type="button"' in button


def test_sun_and_moon_icons_are_drawn_like_the_others():
    for name in ("sun", "moon"):
        assert re.search(rf'<symbol id="i-{name}" viewBox="0 0 24 24">', HTML), name


def test_phone_gets_the_toggle_at_the_top_of_ask():
    home = (JS / "home.js").read_text(encoding="utf-8")
    greet = re.search(r"function greeting\(\) \{(.*?)\n\}", home, re.S).group(1)
    assert 'class="greet-acts mobile-only"' in greet and "themeButton(" in greet


def test_settings_uses_the_shared_helper():
    settings = (JS / "settings.js").read_text(encoding="utf-8")
    assert "setTheme(b.dataset.v)" in settings and 'addEventListener("pj-theme", syncTheme)' in settings
    assert 'localStorage.setItem("pj-theme"' not in settings   # one place writes the choice: core.js


def test_head_script_colours_the_browser_bar_before_the_page_draws():
    head = re.search(r"<script>try \{.*?</script>", HTML, re.S).group(0)
    assert 'meta[name="theme-color"]' in head


# Runs core.js's real theme code in node against a tiny stand-in for the page
HARNESS = r"""
const store = {}; let osLight = false; const mq = []; const doc = {}; const events = [];
globalThis.localStorage = { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } };
globalThis.matchMedia = () => ({ get matches() { return osLight; }, addEventListener: (t, f) => mq.push(f) });
globalThis.CustomEvent = class { constructor(type, o) { this.type = type; this.detail = o && o.detail; } };
const metas = [{ media: "(prefers-color-scheme: dark)", content: "" }, { media: "(prefers-color-scheme: light)", content: "" }];
const btn = { innerHTML: "", title: "", attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, closest(s) { return s === "[data-theme-toggle]" ? this : null; } };
const root = { dataset: {} };
globalThis.document = { documentElement: root, querySelector: () => null,
  querySelectorAll: (s) => (s.includes("theme-color") ? metas : s.includes("data-theme-toggle") ? [btn] : []),
  addEventListener: (t, f) => (doc[t] = doc[t] || []).push(f),
  dispatchEvent: (e) => { events.push(e.detail); (doc[e.type] || []).forEach((f) => f(e)); } };
globalThis.addEventListener = () => {};
globalThis.location = { pathname: "/", search: "", href: "http://x/", origin: "http://x" };
const core = await import(process.argv[1]);
const click = () => doc.click.forEach((f) => f({ target: btn }));
const snap = () => ({ stored: store["pj-theme"] ?? null, data: root.dataset.theme ?? null, metas: metas.map((m) => m.content),
  label: btn.attrs["aria-label"], sun: btn.innerHTML.includes("#i-sun"), moon: btn.innerHTML.includes("#i-moon") });
const out = {};
core.applyTheme(); out.start = snap();                    // nothing chosen, computer dark
click(); out.firstClick = snap();                         // -> light
click(); out.secondClick = snap();                        // -> dark
core.setTheme("system"); osLight = true; mq.forEach((f) => f()); out.systemLight = snap();
click(); out.fromSystemLight = snap();                    // on screen light -> dark
out.button = core.themeButton("round");
out.lastEvent = events[events.length - 1];
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_toggle_flips_what_is_on_screen():
    r = subprocess.run(["node", "--input-type=module", "-e", HARNESS, (JS / "core.js").as_uri()],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    dark, light = "#0e0f12", "#f6f6f7"
    assert o["start"] == {"stored": None, "data": None, "metas": [dark, light], "label": "Switch to light theme",
                          "sun": True, "moon": False}
    assert o["firstClick"] == {"stored": "light", "data": "light", "metas": [light, light], "label": "Switch to dark theme",
                               "sun": False, "moon": True}
    assert o["secondClick"]["stored"] == "dark" and o["secondClick"]["data"] == "dark" and o["secondClick"]["metas"] == [dark, dark]
    # "Automatic" follows the computer live: the icon changes when it does
    assert o["systemLight"] == {"stored": "system", "data": None, "metas": [dark, light], "label": "Switch to dark theme",
                                "sun": False, "moon": True}
    assert o["fromSystemLight"]["stored"] == "dark" and o["fromSystemLight"]["data"] == "dark"
    assert 'aria-label="Switch to light theme"' in o["button"] and "data-theme-toggle" in o["button"]
    assert o["lastEvent"] == {"choice": "dark", "theme": "dark"}
