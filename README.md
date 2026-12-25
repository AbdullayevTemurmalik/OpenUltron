<div align="center">

<img src="assets/ultron-banner.png" alt="Open Ultron: the glowing red neural orb next to the word ULTRON" width="820">

# Talk to your PC or your phone. It answers. Then it does the work.

### One free, open-source assistant for Windows and Android. Ask it anything out loud, or switch on **Pilot** and it uses the mouse or the touchscreen for you.

> 🎉 **New: Ultron is on your phone.** Ultron for Android 1.0.6 is out as a test version. **[Download the APK and see what's new](https://github.com/codeWithNitish01/OpenUltron/releases/tag/android-v1.0.6-test)**

| 💻 **On your PC** | 📱 **On your phone** |
| :---: | :---: |
| <img src="assets/pilot-demo.gif" alt="Pilot on Windows: an AI cursor clicks Calculator's buttons by itself and gets 42, then 56" width="400"> | <img src="assets/android-pilot.webp" alt="Pilot on Android, two real runs on a demo page: it scrolls and likes two posts, and it writes a comment and asks before posting it" width="330"> |
| *"Pilot mode. Add 12 and 30."* Then: *"Now multiply 7 by 8."*<br>An AI cursor clicks it all. Nobody touches the mouse. | *"Scroll down to Sam's post and like it."*<br>It scrolls and taps by itself.<br>Before it posts a comment, it asks **Yes or No**. |

**$0. Windows 10/11 and Android. No subscription, no account with us.**

[![Stars](https://img.shields.io/github/stars/codeWithNitish01/OpenUltron?style=social)](https://github.com/codeWithNitish01/OpenUltron/stargazers)
[![License](https://img.shields.io/badge/license-Apache%202.0-green)](LICENSE)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6)](#on-your-pc-windows)
[![Android](https://img.shields.io/badge/Android-test%20version%201.0.6-3DDC84)](#on-your-phone-android)
[![Price](https://img.shields.io/badge/price-%240-brightgreen)](#is-it-really-free)

**[⚡ Get it](#get-it)** · [What you can say](#what-you-can-say) · [All features](#everything-it-does) · [PC + phone together](#pc-and-phone-together) · [vs. Skydive](#pilot-vs-openai-skydive) · [Privacy](#privacy)

</div>

---

## Get it

| 💻 **PC (Windows 10/11)** | 📱 **Phone (Android)** |
|---|---|
| 1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js 22.22+](https://nodejs.org) | 1. Download [`Ultron-1.0.6-test-arm64.apk`](https://github.com/codeWithNitish01/OpenUltron/releases/tag/android-v1.0.6-test) on your phone |
| 2. Clone the repo and [install it](#on-your-pc-windows) | 2. Open it and allow the install |
| 3. Double-click **`Start Ultron.cmd`** | 3. Pick how it thinks: your PC, a free AI key, or Google Gemma on the phone itself |
| 4. Say **"Ultron, what's the weather?"** | 4. Tap the orb and ask **"What's the weather in Pune?"** |

You can use either one alone. If you have both, [link them](#pc-and-phone-together) with a QR code.

---

## What you can say

| 💻 **To your PC** | 📱 **To your phone** |
|---|---|
| 🌦️ *"Ultron, what's the weather, and when's my first meeting?"* | 🌦️ *"Will it rain tomorrow?"* |
| ⏰ *"Ultron, remind me to call Mom at 7."* | ⏰ *"Remind me in 20 minutes to check the oven."* |
| 👀 *"Ultron, what's on my screen?"* | 📷 Point the camera at a menu and tap **Translate** |
| 📧 *"Ultron, any new mail from my boss?"* | 🅿️ *"Remember that I park on level 3."* Later: *"Where did I park?"* |
| 🎵 *"Ultron, pause the music."* | 🔦 *"Turn on the flashlight."* *"Volume 40."* *"Next song."* |
| 🖱️ *"Pilot mode. Open YouTube and play lo-fi music."* | 🎯 Tap the crosshair: *"Open Clock and set an alarm for 7."* |
| ✍️ *"Pilot mode. Post on X: I just taught my PC to listen to me."* It waits for your **"yes"** before it posts. | ✍️ *"Write Lovely photo under Asha's post."* It waits for your **Yes** before it posts. |

<sub>The two recordings at the top are real runs: Calculator on Windows, and a demo page on an Android emulator. The other Pilot lines are examples of what you can ask. How far Pilot gets depends on the app and on the AI model you use.</sub>

---

## Everything it does

| | 💻 **PC** | 📱 **Phone** |
|---|:---:|:---:|
| Ask by voice, get a spoken answer | ✅ | ✅ |
| Type instead of talking | ✅ | ✅ |
| **Pilot**: clicks or taps, scrolls and types in your apps | ✅ | ✅ Android 11+ |
| Asks before it posts, sends, buys or deletes | ✅ | ✅ |
| Weather, news and web search | ✅ | ✅ |
| Reminders | ✅ | ✅ in your clock app |
| Alarms and timers | ✅ as reminders | ✅ |
| Remembers what you tell it | ✅ | ✅ |
| Music, volume, open an app | ✅ | ✅ |
| Camera: ask about what you show it | ✅ | ✅ front, back or both |
| Works offline | ✅ with Ollama | ✅ with Google Gemma |
| Free AI keys, or your own paid one | ✅ | ✅ |
| Orb and humanoid looks, 7 colours | ✅ | ✅ |
| Wake word "Ultron", hands-free | ✅ | Tap to talk for now |
| Voice ID: answers only your voice | ✅ | |
| Calendar and Gmail | ✅ | Through your linked PC |

### 💻 On the PC

- **Hands-free.** The "Ultron" wake word and speech-to-text run offline. Answers come back in a deep, metallic voice.
- **Voice ID.** It learns your voice on your PC and ignores the ones it doesn't recognise, like the TV or a friend shouting "Ultron".
- **Pilot.** It drives Windows apps and websites with its own red cursor, and reuses the windows and tabs you already have open. Press **Esc twice** or move the mouse to stop it.
- **Instant commands.** Time, volume, media, brightness, lock and opening apps take about 0.1 s, with no AI call.
- **Your day.** Reminders, a morning brief, Google Calendar, and Gmail that reads and drafts but never sends.
- **Vision mode.** Show your webcam a meal or a product and ask about it. Hold up an open palm to make Ultron stop talking.
- **"What's on my screen?"** A model on your own PC looks and explains. The screenshot stays there.
- **PC care.** System status, app usage, start-up apps, closing apps and clearing temporary files.
- **Browser, files and clipboard.** It opens web pages, reads them, clicks and types in them, opens your files, and reads your clipboard when you ask.
- **Telegram.** Send a text or a voice note from anywhere and get a voice reply.
- **Languages.** English, Hindi and Brazilian Portuguese.
- **The looks.** A floating orb on your desktop and a full-screen HUD. Prefer a face? Say *"humanoid mode"*.

<div align="center">
<img src="assets/ultron-looks.png" alt="The Ultron HUD on the PC: the red neural orb on the left, the humanoid Sentinel hologram on the right" width="820">
</div>

### 📱 On the phone

- **Instant commands.** Alarms, timers, reminders, flashlight, volume, battery, music, calls, opening apps and settings pages. They need no AI key, and all but playing a new song work without internet.
- **Routines.** *"When I say movie time, volume 40, turn off the flashlight and open Netflix."* Then just say *"Movie time."*
- **Pilot.** It reads the buttons on the screen, then taps, scrolls and types for you. A **STOP** button stays on top. It refuses banking, payment and password apps, and never types into password boxes.
- **Camera.** Translate a menu, ask what something is, or count calories, with the back camera, the front one, or both at once.
- **Weather, news and web search**, with no PC needed.
- **Memory.** *"Remember that I park on level 3."* It stays on the phone. Passwords, codes and card numbers are never kept.
- **Three ways to think.** Your PC's brain, free keys from OpenRouter, NVIDIA or Google, or Google's Gemma on the phone itself (2.5 GB, once), which is private and works in airplane mode.
- **No surprise bills.** Claude and OpenAI keys work too, but only after you switch one on and accept the cost warning.
- **Keys stay safe.** They're encrypted with the Android Keystore and left out of backups.

<div align="center">
<img src="assets/android-screens.webp" alt="Ultron on Android: the humanoid look, a French menu translated by the camera, a remembered parking spot on a real Pixel 10, the free and paid AI keys, and linking to a PC" width="820">
</div>

<sub>**This is a test version.** It has run on real Xiaomi, Honor, Samsung, Motorola and Pixel phones. Pilot and the newest fixes still need more of them: [tell us how it goes on yours](https://github.com/codeWithNitish01/OpenUltron/issues/150). There's no Play Store or iPhone version yet.</sub>

---

## PC and phone together

Scan a QR code once, and the phone uses your PC's AI, its tools and its voice, with one shared chat history. Ask about your calendar from the kitchen, and the PC looks it up. When the PC is off, the phone carries on by itself and adds its chats to the history later.

The link runs over [Tailscale](https://tailscale.com), so only your own devices can reach your PC. [How to link them](android/README.md#link-your-pc-once).

---

## Pilot vs. OpenAI Skydive

| | OpenAI Skydive | **Open Ultron** |
|---|---|---|
| Price | Paid ChatGPT Pro or Business Premium plan | **Free** |
| Runs on | macOS and Windows | **Windows 10/11 and Android** |
| Region limits | Pro: not yet in the EEA, UK or Switzerland | **None from us** |
| Open source | No | **Yes, Apache 2.0** |
| Works without internet | Not stated | **The voice assistant does** (local model). Pilot needs a model to plan clicks. |
| How it sees your screen | Live video of your whole desktop | Button and field names as text, plus one picture of a window only when an icon has no name |
| Asks before risky actions | Yes | Yes |
| Stop it | Esc twice, or take the mouse | Esc twice, or move the mouse |
| Ignores other voices | Not stated | **Yes** |

<sub>Skydive details from [OpenAI's announcement](https://openai.com/index/meet-skydive/), checked December 17, 2026. We haven't raced them, so we don't claim Pilot is faster. Open Ultron is not affiliated with OpenAI.</sub>

---

## Quick start

### On your PC (Windows)

You need **Windows 10/11**, [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js 22.22+](https://nodejs.org) and a microphone.

```bash
git clone https://github.com/codeWithNitish01/OpenUltron.git
cd OpenUltron
uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser
cd frontend && npx -y npm@11.19.0 install && cd ..
```

Grab a free key at **[build.nvidia.com](https://build.nvidia.com)** (starts with `nvapi-`) and set up the free model router in [steps 3 and 4](#3-free-nvidia-nemotron-api-key). Then double-click **`Start Ultron.cmd`** and try:

> **"Ultron, what's the weather?"** … then **"Ultron, pilot mode. Open Calculator and add 12 and 30."**

Pilot looks at up to 8 screens per request. For a long job it stops and asks; say *"keep going"* and it carries on.

### On your phone (Android)

1. On the phone, download `Ultron-1.0.6-test-arm64.apk` from the [release page](https://github.com/codeWithNitish01/OpenUltron/releases/tag/android-v1.0.6-test), open it and allow the install. It's a test version, so Android will warn you that it isn't from the Play Store.
2. Choose how Ultron should think: **Link my PC**, **AI key** (free from OpenRouter, NVIDIA or Google), or **On this phone** (Gemma, best with 6 GB of memory or more). You can add the others later.
3. Tap the orb and talk, or type. The camera button is on the left.
4. For Pilot, tap the crosshair and allow **Ultron Pilot** in Android's Accessibility settings. It switches itself off after 5 quiet minutes and when the phone locks.

The timers, alarms, flashlight and volume work before you add any key. More in [android/README.md](android/README.md).

---

## Privacy

**On the PC**

- Everything listens on `127.0.0.1` only. Telemetry from upstream is switched off.
- Your wake word, speech-to-text and voiceprint stay on your PC. Only the text of your request goes to the AI model you chose, and the voice assistant can run fully local.
- API keys, one-time codes and card numbers are scrubbed before anything reaches a cloud model.
- "What's on my screen" uses a **local** vision model; those screenshots never leave your PC.
- Vision mode sends one webcam frame per question to a free cloud vision model. It's never saved.
- When you ask about your mail, calendar or the web, that text goes to the model you chose, like any request.
- Pilot's driver is a free cloud model by default; you can point `ULTRON_PILOT_MODEL` at another one. Pilot sends the AI the **names** of the buttons on screen. Only to click an icon with no name does it send one picture of that one window to a free cloud vision model, never while a password field is showing, and Ultron doesn't log the picture. That model provider's own policy applies.

**On the phone**

- What you ask goes only to the AI you chose. With Gemma it stays on the phone.
- Web searches go to DuckDuckGo or Wikipedia, news to Google News, and your city to Open-Meteo. No key or account is sent with them.
- Speech-to-text uses your phone's own speech service.
- Pilot sends the words on the screen to your AI. Card numbers and one-time codes are hidden first.
- On its free plan, Google may use what you send to improve its products.

Full write-up: [SECURITY-ASSESSMENT.md](SECURITY-ASSESSMENT.md). Found a vulnerability? Please open a private security advisory instead of a public issue.

---

<details>
<summary><b>📖 Full setup guide</b> (local models, free API keys, model router, keys file, running on macOS/Linux)</summary>

## How it fits together

```
 you ──voice──▶ orb / HUD ──▶ Ultron server (127.0.0.1:8000)
                                   │
                                   ├──▶ OmniRoute (127.0.0.1:20128) ──▶ NVIDIA Nemotron (free)
                                   │                                 └─▶ OpenRouter :free models
                                   └──▶ Ollama (127.0.0.1:11434) ── local fallback + vision
```

## Requirements

| | |
|---|---|
| OS | Windows 10/11 for Pilot and most PC control (opening apps by name also works on macOS and Linux). The desktop orb runs on Windows and Linux. The server, CLI and HUD also run on macOS. |
| Python | 3.11 – 3.13 |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Python package manager |
| [Node.js](https://nodejs.org) 22.22+ | HUD frontend + OmniRoute |
| [Ollama](https://ollama.com/download) | Local models (optional but recommended) |
| [Rust](https://rustup.rs) | Only for the native extension (`--group desktop-native`) |
| A microphone | For voice |

## 1. Install

> For a non-interactive / agent-driven setup checklist, see [`docs/getting-started/voice-assistant.md`](docs/getting-started/voice-assistant.md).

```bash
git clone https://github.com/codeWithNitish01/OpenUltron.git
cd OpenUltron
uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser --group desktop-native
cd frontend && npx -y npm@11.19.0 install && cd ..
```

Drop `--group desktop-native` if you do not have Rust installed; everything still works, a little slower.

## 2. Local LLM (Ollama)

1. Install Ollama from [ollama.com/download](https://ollama.com/download) and start it.
2. Pull the default fallback model (≈2 GB, runs on 4 GB VRAM or CPU):

   ```bash
   ollama pull qwen3.5:2b
   ```

3. Check it answers:

   ```bash
   ollama run qwen3.5:2b "Say hi in five words"
   ```

Want a different local model? Pull it and set `OMNIROUTE_LOCAL_FALLBACK=<model>` (step 5). The same model is used for "what's on my screen" unless you set `ULTRON_VISION_MODEL`.

**Fully offline?** Skip steps 3–4. Ultron answers from Ollama whenever OmniRoute is unreachable. Expect slower replies (≈2–3 s to first word on a mid-range GPU vs. under 1 s on the cloud).

## 3. Free NVIDIA Nemotron API key

NVIDIA hosts Nemotron models for free (rate-limited) on its developer API.

1. Go to **[build.nvidia.com](https://build.nvidia.com)** and sign in or create a free NVIDIA Developer account.
2. Search for **Nemotron** and open a model page.
3. Click **Get API Key** (sometimes shown as *Generate API Key*) and copy the key. It starts with `nvapi-`.
4. Keep it somewhere safe. You will paste it into OmniRoute in the next step, and optionally into `cloud-keys.env`.

**Optional second provider: OpenRouter.** Sign in at [openrouter.ai](https://openrouter.ai), open **Keys** → **Create Key** (starts with `sk-or-`). Models whose name ends in `:free` cost nothing. Having two providers means one being rate-limited does not stop Ultron.

> Free tiers change. If a model disappears, pick another free one in OmniRoute; no code changes needed.

## 4. OmniRoute (free model router)

OmniRoute is a local OpenAI-compatible gateway. Ultron sends every chat to it, and it tries your free models in order, falling back automatically.

1. Install and start it:

   ```bash
   npm install -g omniroute
   omniroute --no-open
   ```

   On Windows, set `OMNIROUTE_SERVER_HOST=127.0.0.1` first so it only listens locally (the desktop app does this for you).

2. Open the dashboard at **http://127.0.0.1:20128**.
3. Under providers, add **NVIDIA** with your `nvapi-…` key, and **OpenRouter** with your `sk-or-…` key if you have one.
4. Create a **combo** named exactly **`ultron-free`** and add models in this order:
   1. an NVIDIA Nemotron model (fast "lightning"/"nano" variants first, bigger ones second)
   2. one or two OpenRouter `:free` models
5. Keep client API-key auth **off** for local use. Ultron calls OmniRoute from the same machine without a key.

> **Keep OmniRoute's storage key stable.** OmniRoute encrypts saved provider keys. Put a fixed `STORAGE_ENCRYPTION_KEY` in `~/.omniroute/.env` (any long random string, e.g. `openssl rand -hex 32`). Without it, your saved keys become unreadable after a restart.

Using a different combo name? Set `OMNIROUTE_MODELS=<name>`. Pilot uses a free NVIDIA model through OmniRoute by default; set `ULTRON_PILOT_MODEL` to pick another.

### Or skip OmniRoute: use Gemini, OpenAI, Claude, GLM or any other AI directly

Put two lines in your keys file (step 5) and Ultron talks to that provider itself:

```ini
ULTRON_PROVIDER=gemini
GEMINI_API_KEY=your-key
```

| `ULTRON_PROVIDER` | Key name | Default model |
|---|---|---|
| `gemini` | `GEMINI_API_KEY` ([Google AI Studio](https://aistudio.google.com/apikey)) | `gemini-3.8-flash` |
| `openai` | `OPENAI_API_KEY` | `gpt-6-luna` |
| `claude` | `ANTHROPIC_API_KEY` | `claude-haiku-5-5` |
| `glm` | `ZAI_API_KEY` ([Z.ai](https://z.ai)) | `glm-5.3-flash` |
| `deepseek` | `DEEPSEEK_API_KEY` | `deepseek-chat` |
| `openrouter` | `OPENROUTER_API_KEY` | `nvidia/nemotron-3.5-lightning:free` |
| `nvidia` | `NVIDIA_API_KEY` | `nvidia/nemotron-3.5-lightning-30b-a3b` |
| `custom` | `ULTRON_API_KEY`, plus `ULTRON_API_BASE=https://…/v1` | set `ULTRON_BRAIN_MODEL` |

`custom` covers any other OpenAI-compatible service (Groq, Mistral, Together, LM Studio and so on). `ULTRON_BRAIN_MODEL=<model>` picks another model from your provider. If the provider fails, Ultron falls back to your local Ollama model. One provider at a time: for automatic failover between several, use OmniRoute.

## 5. Your keys file

Create `~/.openjarvis/cloud-keys.env` (on Windows: `C:\Users\<you>\.openjarvis\cloud-keys.env`). The desktop app loads it at start and never logs the values. It lives outside the repo, so it can never be committed.

```ini
# Required for the cloud brain (also stored in OmniRoute)
NVIDIA_API_KEY=nvapi-xxxxxxxx
OPENROUTER_API_KEY=sk-or-xxxxxxxx

# Optional: your name. Swapped in on THIS PC only, never sent to a cloud model.
ULTRON_CREATOR=YourName

# Optional: Telegram bot (get a token from @BotFather)
TELEGRAM_BOT_TOKEN=

# Optional: Gmail read + draft (use a Google "App password", not your real password)
GMAIL_ADDRESS=
GMAIL_APP_PASSWORD=

# Optional: Google Calendar secret iCal URL (Calendar settings → "Secret address in iCal format")
GOOGLE_CALENDAR_ICS=

# Optional tuning
ULTRON_HOME_CITY=
OMNIROUTE_LOCAL_FALLBACK=qwen3.5:2b

# Optional: talk to the orb in another language (example: Brazilian Portuguese)
ULTRON_STT_LANGUAGE=pt
ULTRON_REPLY_LANGUAGE=Brazilian Portuguese
ULTRON_VOICE=pt-BR-AntonioNeural
ULTRON_DESKTOP_STT=small
```

`ULTRON_STT_LANGUAGE` is the Whisper language code the orb listens for (default `en`). Use a multilingual Whisper model with it (`small` or `base`, not the default `base.en`). `ULTRON_REPLY_LANGUAGE` makes the orb always answer in that language, and `ULTRON_VOICE` picks a matching Edge neural voice. In the HUD, pick **Settings → Language you speak → Português (Brasil)**.

Then set the model in `~/.openjarvis/config.toml`:

```toml
[intelligence]
default_model = "ultron-free"
```

## 6. Run it

**Windows (desktop app with the orb):**

```powershell
.venv\Scripts\pythonw.exe -m ultron.ultron_desktop --open
```

or double-click **`Start Ultron.cmd`**. This starts OmniRoute and the Ultron server hidden, shows the tray icon and floating orb, and opens the HUD. Right-click the orb or tray icon for options (mute mic, private offline voice, quit).

**Linux (desktop app with the orb):**

```bash
uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser --python 3.11
.venv/bin/python -m ultron.ultron_desktop --open
```

Use Python 3.11 on Linux: the wake word's `tflite-runtime` has no Linux wheels for newer Pythons. The tray icon needs AppIndicator support (on Arch: `libayatana-appindicator`, on Ubuntu: `gir1.2-ayatanaappindicator3-0.1`) plus `uv pip install PyGObject`. Without it the app still runs, but the tray icon does not show on Wayland bars such as Waybar. Tk must be installed too (`tk` / `python3-tk`). Install `espeak-ng` for the private offline voice. The HUD opens in Edge, Chromium, Chrome or Brave if one is installed. Pilot and floating the HUD are Windows-only for now, and the orb shows on a dark square because Tk on Linux has no see-through colour.

**Any OS (server + HUD in the browser):**

```bash
uv run ultron gui
```

Then open **http://localhost:5173/ultron**.

**Talk to it:** say **"Ultron"**, then your question. Or click the core in the HUD. Say **"pilot mode"** (or press **PILOT** in the HUD) to let it drive.

> Only one listener runs at a time. While the HUD's mic is on, the floating orb pauses itself so you are not answered twice. Turn the HUD mic off (or close it) and the orb resumes within ~8 seconds.

## More about the voice assistant

- **Voice ID.** On first start Ultron asks you to read three short sentences and learns your voice. The voiceprint is a small file in `~/.openjarvis`, made by a local model, and never leaves your PC. Say "learn my voice" to redo it, or "forget my voice" to turn it off (both are also in Settings → Your voice).
- **The neural orb.** The HUD's core is a live WebGL2 dust cloud: it ripples as you talk, folds tighter the harder Ultron thinks, spins two rings while a tool runs and pulses as it speaks. Open `/ultron?orbdemo` to tour every state; Settings → Core switches back to the classic sphere.
- **Two looks.** Say *"Ultron, humanoid mode"* (or *"back to the orb"*), or pick it in Settings → Look. Your choice is remembered.
- **Safety.** Approval gates on side effects, an action log, CSRF + DNS-rebinding protection. Your name is swapped in on your PC after the reply comes back, never sent to the model.
- **The whole OpenJarvis framework.** Agents, skills, presets, memory backends, evals and the learning loop are all still here via the `ultron` CLI:

  ```bash
  uv run ultron                     # chat in the terminal
  uv run ultron init --preset deep-research --force
  uv run ultron ask "Summarize this repo"
  uv run ultron doctor              # check your setup
  ```

  Presets (`morning-digest-*`, `deep-research`, `code-assistant`, `scheduled-monitor`, `chat-simple`), skills, memory, agents and evals are documented in [`docs/`](docs/).

## Troubleshooting

| Symptom | Fix |
|---|---|
| Orb doesn't react to "Ultron" | A HUD tab is listening (see the note above), or the wrong mic is picked. Check `~/.openjarvis/desktop.log` for `Listening on …` and `Wake check:` lines. |
| "Network error" opening the HUD | Vite listens on `localhost` (IPv6 on some PCs). Use `http://localhost:5173`, not `127.0.0.1`. |
| Empty replies from Nemotron | Leave `OMNIROUTE_REASONING` unset (default `none`). Reasoning mode spends the whole reply on hidden thinking. |
| Provider keys "expired" after restart | Set a fixed `STORAGE_ENCRYPTION_KEY` in `~/.omniroute/.env` and re-enter the keys once. |
| `npm error Unsupported engine` | Your Node.js came with an older npm. Run `npx -y npm@11.19.0 install` in the `frontend` folder instead of `npm install`. |
| Slow first local reply | Normal: the model loads into memory once (10–20 s), then stays warm. |
| `ultron gui` won't start after an update | Close any open `ultron chat` window (it locks `ultron.exe`) and run `uv sync` again. |
| Windows 11 Smart App Control blocks `ultron.exe` (`os error 4551`) | Ultron starts its server and HUD through `python.exe -m ultron.cli` to avoid spawning the unsigned `ultron.exe` launcher. If Windows still blocks a CLI command, run `.venv\Scripts\python.exe -m ultron.cli doctor` instead of `ultron doctor`. |
| "Pilot mode needs desktop control" | Pilot runs on Windows only, and needs `ULTRON_DISABLE_DESKTOP_CONTROL` unset. |

Logs: `~/.openjarvis/desktop.log` (orb) and `~/.openjarvis/server.log` (server).

</details>

---

## FAQ

**Is Pilot like OpenAI's Skydive?** Same idea: you say what you want and an AI operates your device. Pilot is free, open source and runs on Windows and Android; Skydive is part of paid ChatGPT plans. See the [comparison](#pilot-vs-openai-skydive).

**Will it pay for things on its own?** No. It asks for your "yes" before clicks that buy, send, delete or install, and it never types passwords, PINs or card numbers. Paying is yours.

**Is it safe to leave on?** With Voice ID on, it answers only voices it recognises as yours. It stops when you press Esc twice or touch the mouse, and switches Pilot off after 5 quiet minutes. It still clicks real buttons, so watch it the first few times.

**Does Pilot work on macOS or Linux?** Not yet. It uses Windows UI Automation. A port is the most wanted contribution.

<a id="is-it-really-free"></a>
**Is it really free?** Yes. NVIDIA and OpenRouter both offer free, rate-limited tiers, and Ollama is free and fully local. You never need a credit card to run Ultron. Pilot uses the same free key as the assistant, so there's no extra account.

**Is there an iPhone app, or a Play Store version?** Not yet. The Android app is a download from this repo while we test it.

**Do I need the PC to use the phone app?** No. It works alone with a free key, or offline with Gemma. Linking a PC adds the PC's tools, such as your calendar and Gmail.

**Can Pilot use every app on my phone?** No. It refuses banking, payment and password apps, and it can tap the wrong thing in others, so watch it work. It needs Android 11 or newer.

**Does it need a GPU?** No. Speech-to-text runs on the CPU. A 4 GB GPU makes the local fallback model faster.

**Why "Ultron"?** A villain-red take on the personal assistant. The `openjarvis` import name is kept so upstream updates still merge cleanly.

---

## Contributing

```bash
uv sync --extra dev
uv run pytest tests/ -q
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Most wanted: **testing the Android app on real phones** ([checklist](https://github.com/codeWithNitish01/OpenUltron/issues/150#issuecomment-7962760645)), **Pilot on macOS/Linux**, more instant commands, new wake-word variants, translations, new voices.

## Roadmap

- [x] Pilot mode: Ultron drives your Windows PC
- [x] Ultron for Android, with Pilot on the phone (test version)
- [ ] "Hey Ultron" on Android while the app is closed
- [ ] Contacts and calendar on Android
- [ ] Ultron for Android out of testing
- [ ] One-click Windows installer
- [ ] Pilot on macOS and Linux
- [x] Linux desktop orb
- [ ] macOS desktop orb
- [ ] Custom wake words from the settings drawer
- [ ] More free providers in the default OmniRoute combo

---

<div align="center">

### If you want AI that works for you and not a subscription, give it a ⭐

[![Star History](https://api.star-history.com/svg?repos=codeWithNitish01/OpenUltron&type=Date)](https://star-history.com/#codeWithNitish01/OpenUltron&Date)

</div>

---

## Support Ultron

Ultron is free and always will be. If it saves you time, a ⭐ on GitHub helps others find it, and a cup of coffee (or chai, tea, café…) keeps its one human building it.

<div align="center">

| From India · UPI | Outside India · USDT (ERC-20) |
| :---: | :---: |
| <img src="assets/donate-upi.png" alt="UPI QR code" width="180"> | <img src="assets/donate-usdt-erc20.png" alt="QR code for the USDT (ERC-20) donation address" width="180"> |
| Scan with any UPI app · a chai or coffee ☕ | `0x0FCC9898c5b9a3AC2961a05bAcd983405F3Bc584` |

</div>

> **Send only USDT or ETH on the Ethereum network (ERC-20) to the crypto address.** Tokens sent on another network (Tron/TRC-20, BNB Chain/BEP-20, and so on) can't be recovered.

### Early access for supporters

Pilot mode and everything else in this README are free for everyone. Future features may reach supporters first, then turn free for everyone about six weeks later, by itself. Nothing that works today will ever be locked.

1. Support Ultron any way above (or with GitHub Sponsors, coming soon).
2. Email **ultron.supporters@gmail.com** with the name you'd like on your key and how you supported (the UPI note or the transaction ID).
3. Paste the key you get back into **Settings → Supporter**.

A one-time chai of $9 / ₹499 or more gets a lifetime key. The key is checked offline: no account, no tracking.

### Hall of fame

The people who keep Ultron going. Supported it? Put your name (or handle) in the UPI note, or say hi in [Discussions](https://github.com/codeWithNitish01/OpenUltron/discussions), and you'll be listed here. Nothing is listed without your OK.

- *Your name could be first.* ✨

---

## Credits: OpenJarvis

Open Ultron would not exist without **[OpenJarvis](https://github.com/open-jarvis/OpenJarvis)**, created and owned by the **[open-jarvis](https://github.com/open-jarvis)** organization and developed at Stanford's **[Hazy Research](https://hazyresearch.stanford.edu/)** and **[Scaling Intelligence Lab](https://scalingintelligence.stanford.edu/)** ([Stanford SAIL](https://ai.stanford.edu/)), as part of the [Intelligence Per Watt](https://www.intelligence-per-watt.ai/) research initiative.

**OpenJarvis authors:** Jon Saad-Falcon, Avanika Narayan, Robby Manihani, Tanvir Bhathal, Herumb Shandilya, Hakki Orhun Akengin, Gabriel Bo, Andrew Park, Matthew Hart, Caia Costello, Chuan Li, Christopher Ré and Azalia Mirhoseini.

**What comes from OpenJarvis:** the framework itself: the engine layer (Ollama, vLLM, cloud engines), agents, tools and registries, memory and storage backends, skills, connectors, channels, presets, the eval suite, the learning loop, the Rust security crates, the CLI and the base web/desktop UI.

**What Open Ultron adds:** the voice assistant layer, the Android app and Pilot: desktop orb and tray app, offline "Ultron" wake word, the holographic HUD, Pilot mode, the OmniRoute free-model engine with local fallback, the assistant brain and its tools (PC, browser, desktop control, reminders, calendar, Gmail, screen reading), the Ultron voice, Telegram voice notes, secret redaction for assistant tool output, and telemetry removal.

Open Ultron is a derivative work used under the [Apache License 2.0](LICENSE); the original copyright notice is kept and attribution is in [NOTICE](NOTICE). Project site: [openjarvis.stanford.edu](https://openjarvis.stanford.edu/). If you use the framework in research, please cite the original paper:

```bibtex
@misc{saadfalcon2026openjarvispersonalaipersonal,
      title={OpenJarvis: Personal AI, On Personal Devices},
      author={Jon Saad-Falcon and Avanika Narayan and Robby Manihani and Tanvir Bhathal and Herumb Shandilya and Hakki Orhun Akengin and Gabriel Bo and Andrew Park and Matthew Hart and Caia Costello and Chuan Li and Christopher Ré and Azalia Mirhoseini},
      year={2026},
      eprint={2605.17172},
      archivePrefix={arXiv},
      primaryClass={cs.LG},
      url={https://arxiv.org/abs/2605.17172},
}
```

Voice ID uses the [WeSpeaker](https://github.com/wenet-e2e/wespeaker) ResNet34 speaker model trained on VoxCeleb ([model](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM), CC BY 4.0), run locally with onnxruntime.

Pilot on Android builds on [OpenPhoneUse](https://github.com/joungminsung/OpenPhoneUse) (MIT) by joungminsung, and the phone's instant commands are adapted from [@vikas-kashyap97](https://github.com/vikas-kashyap97)'s app. The full list is in [android/CREDITS.md](android/CREDITS.md).

Pilot mode's one-command-per-line design was inspired by [Freefall](https://github.com/walidboulanouar/freefall) (MIT) by Walid Boulanouar.

Ultron is an independent project and is not affiliated with or endorsed by the OpenJarvis authors, OpenAI, NVIDIA, OpenRouter or OmniRoute. Skydive is a product of OpenAI.

## License

[Apache 2.0](LICENSE)
