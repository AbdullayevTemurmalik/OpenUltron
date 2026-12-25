# Troubleshooting

## "Sorry, something went wrong there." / model errors

When the brain fails, the Ultron window now shows the real cause instead of a generic apology and offers two buttons:

- **Copy details** — copies a markdown report (message, cause, model, provider, error text, diagnostics).
- **Report as GitHub issue** — opens a pre-filled issue at
  <https://github.com/codeWithNitish01/OpenUltron/issues/new>.

### Browser console errors in a report

Browser console errors are captured in the background (last 100 `console.error` / `console.warn` entries, uncaught errors, and unhandled rejections top-level), but they are **never sent automatically**. In the error panel, tick **"Include browser console errors"** before copying or opening the issue; only then are they appended to the report. Tokens and API keys are redacted before anything is copied.

#### Extract console errors manually

1. Press **F12** (or right-click → Inspect) and open the **Console** tab; red lines are errors.
2. Or paste this in the Console to get the captured entries as JSON:

   ```js
   window.__ultronConsole.get()
   ```

3. Or paste this to get the whole markdown issue report (same as **Copy details**, without console entries unless you add them):

   ```js
   window.__ultronConsole.issue()
   ```

4. To clear the captured entries: `window.__ultronConsole.clear()`
5. To include the console entries in the manual report, copy the output of:

   ```js
   JSON.stringify(window.__ultronConsole.get(), null, 2)
   ```

   and paste it into the **Browser console** section of the issue.

### Diagnostic endpoint

The error report can also include the live configuration from:

```
GET http://127.0.0.1:8010/v1/ultron/diagnostics
```

It returns the provider, cloud URL/model (never the key), whether a cloud key is set, the local Ollama URL and resolved local model, vision model, `OLLAMA_HOST` env value, and version.

## Run `ultron doctor`

```bash
ultron doctor            # full status table
ultron doctor --fix     # apply the concrete fixes doctor can do safely, then re-check
ultron doctor --try     # send a tiny prompt and test the selected model
ultron doctor --try --fix   # same, and switch the local model without asking if it fails
```

`ultron doctor` checks local-model wiring and reports concrete fixes:

- `OLLAMA_HOST` is not a usable client address (for example `0.0.0.0` on Windows) → in the Windows user environment, or in `~/.openjarvis/cloud-keys.env`.
- Local Ollama unreachable → shows how to start it.
- Selected `OMNIROUTE_LOCAL_FALLBACK` / `ULTRON_VISION_MODEL` not installed → lists installed models.
- Provider/key misconfiguration in `~/.openjarvis/cloud-keys.env` → names the missing key or setting.

`--fix` applies the safe ones automatically (normalizes `OLLAMA_HOST` in `cloud-keys.env` and, on Windows, in the user environment through the registry, and switches an uninstalled `OMNIROUTE_LOCAL_FALLBACK` to an installed model — never an embedding-only one), then re-runs the checks. Provider keys and starting Ollama are left to you.

The interactive **"Try it out"** section in `ultron doctor --try` sends a small prompt to the resolved local/cloud model, shows the answer, and on failure lists installed models and lets you pick one to switch to on the fly (then validates the swap).

## Local model returns "Model 'qwen3.5:2b' not found"

Ensure `frontend/src/pages/UltronPage.tsx`'s Local option is the alias `local` (resolved server-side to an installed Ollama model), and that `OMNIROUTE_LOCAL_FALLBACK` names an installed model such as `qwen3:4b`. Run:

```bash
ultron doctor --try
```
