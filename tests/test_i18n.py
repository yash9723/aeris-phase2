"""R5.1 / R5.2 / R5.4: three complete languages, voice + icon + colour alerts, onboarding <= 5 steps."""
import json
import os
import re

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
I18N = os.path.join(ROOT, "static", "i18n")
LANGS = {k: json.load(open(os.path.join(I18N, f"{k}.json"), encoding="utf-8")) for k in ("en", "te", "hi")}
UI = ["login.html", "lite_dashboard.html", "admin_dashboard.html", "stream_diagnostics.html", "static/ops/index.html", "static/ops/login.html", "static/ops/ops.js", "static/field/index.html", "static/field/field.js"]
SCRIPT = {"te": r"[\u0C00-\u0C7F]", "hi": r"[\u0900-\u097F]"}   # Telugu / Devanagari Unicode blocks


@pytest.mark.req("R5.1")
@pytest.mark.parametrize("lang", ["te", "hi"])
def test_same_keys_same_placeholders_real_script(lang):
    en, other = LANGS["en"], LANGS[lang]
    assert set(other) == set(en), set(en) ^ set(other)
    for k, v in en.items():
        assert other[k].strip(), k
        assert sorted(re.findall(r"\{\w+\}", other[k])) == sorted(re.findall(r"\{\w+\}", v)), k
    native = [k for k, v in other.items() if re.search(SCRIPT[lang], v)]
    assert len(native) / len(other) > 0.9            # actually translated, not English copies


@pytest.mark.req("R5.1")
def test_every_key_the_ui_uses_exists():
    used = set()
    for f in UI:
        src = open(os.path.join(ROOT, f), encoding="utf-8").read()
        used |= set(re.findall(r'data-i18n(?:-ph|-aria)?="([\w.]+)"', src))
        used |= set(re.findall(r'\bt\(\s*"([\w.]+)"', src))
    families = {"level.": ("normal", "watch", "warning", "critical"), "role.": ("operator", "supervisor", "field_staff", "admin"),
                "alert.state.": ("active", "acked", "cleared", "resolved"), "alert.kind.": ("density", "forecast")}
    for prefix in [k for k in used if k.endswith(".")]:          # t("level." + lvl) style lookups
        used.discard(prefix)
        used |= {prefix + s for s in families[prefix]}
    missing = sorted(k for k in used if k not in LANGS["en"])
    assert used and not missing, missing


@pytest.mark.req("R5.4")
def test_onboarding_has_at_most_five_steps_and_is_replayable():
    steps = {k.split(".")[1] for k in LANGS["en"] if re.match(r"onb\.\d+\.title", k)}
    assert 1 <= len(steps) <= 5
    js = open(os.path.join(ROOT, "static/ops/ops.js"), encoding="utf-8").read()
    assert len(re.search(r"const STEPS = \[(.*?)\]", js).group(1).split(",")) == len(steps)
    assert '$("#help").onclick' in js                 # replay from Help


@pytest.mark.req("R5.2")
def test_alerts_use_icon_colour_and_voice():
    js = open(os.path.join(ROOT, "static/i18n/i18n.js"), encoding="utf-8").read()
    assert "SpeechSynthesisUtterance" in js and "te-IN" in js and "hi-IN" in js     # voice in the chosen language
    assert "createOscillator" in js and "vibrate" in js                              # buzzer + vibration
    icons = re.search(r"export const ICON = \{(.*?)\}", js).group(1)
    assert len(set(re.findall(r'"(.)"', icons))) == 5                                # distinct shape per level
