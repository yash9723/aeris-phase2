# M5 · Telugu, Hindi and accessibility (R5): owner Akanksha

**What it does:** makes the dashboard and field app usable by venue staff who prefer Telugu or Hindi, or who use small phones.

**Files:** `static/i18n/en.json`, `te.json`, `hi.json`, `static/i18n/i18n.js`, onboarding, mobile CSS.

**How it works:**
- **Text:** every visible string has a key (`data-i18n="alert.ack"`). A language switch loads the matching JSON file. A test fails if any key is missing in any language.
- **Alerts without reading:** an icon, a colour, a buzzer tone, and a spoken alert via the Web Speech API (`te-IN`, `hi-IN`).
- **Small phones:** the layout works at 360 px with no horizontal scrolling. Lighthouse accessibility must score ≥ 90 (our target is 95) in all three languages.
- **Onboarding:** 4 steps, can be replayed from the help menu.

**Done when (checked at MC-4):** all main screens in en/te/hi; icon, colour and voice cues; 360 px and Lighthouse ≥ 90; onboarding of ≤5 steps that can be replayed.

**Proof:** `tests/test_i18n_keys.py`, `evidence/lighthouse-{en,te,hi}.json`.

**Native-speaker review:** Telugu and Hindi strings are checked by team members who speak them, not only machine-translated.

Reviewed by owner: [ ]
