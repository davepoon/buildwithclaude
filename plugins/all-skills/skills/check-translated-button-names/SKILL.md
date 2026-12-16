---
name: check-translated-button-names
category: testing-qa
description: "Find a translated button whose visible label changed while its accessible name stayed in the original language. Use for a locale regression with a known action in two views."
---

# Check translated button names

A French user sees “Enregistrer” but voice control still expects “Save”. Check the same button in the source and translated states, then verify its computed name. A page can look fully translated while an explicit name still overrides the text.

## When to Use This Skill

- A control works by voice in one locale and fails after translation.
- A translation check passes on screenshots but a role-and-name test fails.
- The button and the expected wording are known in both states. For an icon-only control, check its naming requirements separately.

## What This Skill Does

1. Match the action by a stable test ID within the same component. Matching by translated text would hide a missing translation.
2. Confirm the intended language and rendered text before comparing names. Allow a missing view or unfinished translation to produce an inconclusive result.
3. Compare the browser's computed button name in each state. A nonempty `aria-label` on a plain button can override its text. A valid `aria-labelledby` reference takes precedence, so reading `aria-label` alone can raise a false alarm.

## How to Use

Use a synthetic local page or two already authorized test states. Keep the role, component variant and data constant. In browser accessibility tools, inspect the button's role, computed name and naming source in each state. With Playwright, locate the control by test ID and inspect `await button.ariaSnapshot()` on that control alone.

### Reproduce the regression

Assume two local fixtures with these respective bodies and matching `html lang` attributes. The `data-ready` marker belongs on the view after localization finishes.

```html
<!-- /en.html, lang="en" -->
<main data-ready><button data-testid="save" aria-label="Save">Save</button></main>
<!-- /fr.html, lang="fr" -->
<main data-ready><button data-testid="save" aria-label="Save">Enregistrer</button></main>
```

For a repeatable first pass, this [Moltskin Browser](https://github.com/yushui2022/Moltskin-Browser) CLI example compares just the two plain buttons. It opens and closes two local tabs. Run only with the agreed loopback fixtures and an existing, dedicated QA profile. Verify the profile name first because an unknown name can create a profile. If local tabs or this browser are unavailable, use the accessibility tools above.

```sh
moltskin-browser run --profile "qa-locales" <<'PY'
import json
probe = r"""([url, lang, word]) => {
  if (location.href !== url) return "wrong page";
  const buttons = document.querySelectorAll('main[data-ready] button[data-testid="save"]');
  if (buttons.length !== 1) return "check target";
  const b = buttons[0];
  if (b.childElementCount || b.matches('[role],[aria-labelledby]') ||
      b.closest('[inert],[aria-hidden="true"]') ||
      !b.checkVisibility?.({ opacityProperty: true, visibilityProperty: true }))
    return "inspect accessibility tree";
  const language = b.closest("[lang]")?.lang.toLowerCase().split("-")[0];
  const clean = s => s.normalize("NFC").replace(/\s+/gu, " ").trim();
  if (language !== lang || clean(b.innerText) !== word) return "check locale or text";
  const label = clean(b.getAttribute("aria-label") || "");
  if (!label) return "no explicit label";
  if (label === word) return "matches";
  if (lang === "fr" && label === "Save") return "possible stale English label";
  return "inspect naming source";
}"""
for lang, word in [("en", "Save"), ("fr", "Enregistrer")]:
    url = "http://127.0.0.1:51948/" + lang + ".html"
    new_tab(url)
    try:
        wait_for("main[data-ready]", timeout=5)
        args = json.dumps([url, lang, word])
        result = js("(" + probe + ")(" + args + ")")["result"]
        log(lang + " " + result)
        if result == "wrong page":
            break
    finally:
        close_tab()
PY
```

Keep reports to the tested action and outcome. Stop on a timeout or redirect. Do not click the button, submit a form or copy unrelated page content.

## Example

> Check the French save action. The English page passes and the French visual label is correct.

The example should report `en matches` and `fr possible stale English label`. Confirm the French button's computed name is still “Save” before filing a defect. If the computed name contains “Enregistrer” plus relevant context, an exact string difference alone is insufficient evidence.

For a plain text button whose visible text names the action completely, suggest removing the redundant explicit name. If extra context is necessary, localize the full name and preserve the visible label in it. Verify the computed name, the English control and the translated state after the change.

## Tips

- Compare a fresh localized page with a live language switch when only one path fails. The example covers separate page loads.
- Treat `no explicit label` as a prompt to verify the computed name. A native button often gets its name from its contents.
- Scope conclusions to the tested browser and action. The snippet inspects markup. It cannot certify accessibility or predict a particular voice control product.
- See [WCAG 2.2 guidance on Label in Name](https://www.w3.org/WAI/WCAG22/Understanding/label-in-name.html) and [MDN on naming precedence](https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Reference/Attributes/aria-labelledby).
