# Open Ultron for Android

The Ultron HUD on your phone. It runs in two modes and switches by itself:

- **Linked to your PC**: when the PC answers over Tailscale, the phone uses the PC's
  brain and tools, its Ultron voice, and the same chat history as the PC.
- **Standalone**: away from the PC, the phone answers with free cloud keys (copied from
  your PC when you link, or added on the phone) or with Google's Gemma running on the
  phone itself, and speaks with Android's voice. If one fails, the next one answers. Chats
  are kept on the phone and added to the PC's history the next time it links.

This is a test version: tested in an Android emulator, and run on real Xiaomi, Honor, Samsung, Motorola and Pixel phones. Download the APK from
[Releases](https://github.com/codeWithNitish01/OpenUltron/releases), or see Build.

## Set up without a PC

The first start asks how Ultron should think (later: Settings > **AI and keys**):

- **AI key**: the app opens OpenRouter, NVIDIA or Google (free), or Claude or OpenAI (paid);
  you create a key, copy it, and tap **Paste my key**. It is tried before it is saved. With more than one key, Ultron
  switches when one is busy. Google's is the most reliable for photos; on its free plan,
  Google may use what you send to improve its products. A paid AI is never used until you
  switch it on and accept the cost warning.
- **On this phone**: downloads Gemma 4 E2B once (2.5 GB, on Wi-Fi). Private, works offline,
  sees pictures. Best on phones with 6 GB of memory or more.

OmniRoute runs on a PC: link the phone to use it.

## Link your PC (once)

1. Install [Tailscale](https://tailscale.com/download) on the PC and the phone, and sign
   in to the same account on both.
2. On the PC, in a terminal: `tailscale serve --bg 8001` (8001 is Ultron's API port;
   use yours). Only devices on your tailnet can reach it.
3. In the Ultron HUD on the PC: Settings > Phone > **Pair my phone**. It shows a QR code.
4. On the phone, open Ultron: Settings > Your PC > Linked to my PC > **Scan the QR code**, and say yes to linking.
   (Or type in the PC address and pairing key shown under the code.)

Tap the core to talk. **Unpair all phones** on the PC locks every phone out at once.

## Security

- The PC answers from off the machine only with the pairing key, on every route.
- Pairing and unpairing work only on the PC itself, never from the phone.
- Linking copies the PC's AI keys (NVIDIA, OpenRouter, Google, Claude, OpenAI, and the
  provider the PC uses) to that phone. Mail, Telegram and calendar secrets are never sent.
- Unpairing stops the phone reaching the PC, but keys already copied stay on it: tap
  **Forget this PC and its AI keys** there, or make new keys if the phone is lost.
- Keys are encrypted with the Android Keystore, stay out of Android backups, and go only to their own AI service.
- Paid keys on the PC are not copied until you switch a paid AI on.
- The app has no remote-control server of its own.

## Instant commands

These work at once, without an AI key or internet: "open WhatsApp", "set an alarm for 7:30 am", "set a
timer for 10 minutes", "pause", "next song", "volume 40", "turn on the flashlight", "what's my battery",
"remind me to call Mom at 5 pm", "open Wi-Fi settings", "call 98765 43210" (you press call). "Play …" needs your music app or YouTube.
Linked to your PC, the PC gets these; add "on my phone" to do them here.

## Routines

One phrase for several instant commands: "when I say movie time, volume 40, turn off the flashlight and open
Netflix". Later, "movie time" does all three. No AI key, internet or new permission.

- "When I get home, …" waits for you to say "I'm home": the phone can't notice it by itself yet. The same goes for
  leaving, getting to work, getting in the car, going to bed ("good night") and waking up ("good morning").
- "What are my routines", "what does movie time do", "delete the movie time routine".
- One step can open an app or a page, and it runs last: Android lets no app in the background open a second one.
- Routines stay on the phone. Linked to your PC, they still run on the phone.

## Without your PC

The phone looks things up itself, with any AI, Gemma too: "weather in Pune", "what's in the news", "search for …",
"who won the match". It also keeps what you tell it: "remember that I park on level 3", "what do you remember",
"forget where I park".

- What you search for goes to DuckDuckGo (or Wikipedia), news topics to Google News, and the city to Open-Meteo.
  Other questions go only to your AI.
- What you asked it to remember stays on the phone and is given to your AI with each question. Passwords, codes
  and card numbers are never kept.

## Pilot (Android 11 or newer)

Tap the crosshair and say what to do: "open Clock and set an alarm for 7". Ultron reads the
names of the buttons on the screen, asks your AI for the next step, and taps, types or scrolls.

- Off until you allow **Ultron Pilot** in Android's Accessibility settings. It switches itself off
  after 5 quiet minutes, and stops when the phone locks.
- The words on the screen go to the AI you chose. Card numbers and one-time codes are hidden first.
- It asks on its own bar before sending, buying, deleting, installing and similar taps. It never
  types into password boxes, and refuses banking, payment, wallet and password apps.
- **STOP** on the bar stops it at once.
- It is a helper, not a promise: it can tap the wrong thing. Watch it work.

### Teach it a task

Say or type "let me teach you to turn on dark theme", open the app and do it once, then press
**Done**. From then on "turn on dark theme" repeats those steps, without asking an AI.

- Open the app and wait for "Go ahead": Ultron starts it from its first page, where the repeat will too.
- The bar shows every step it noticed. Some apps (YouTube, and those made with Jetpack Compose) don't tell
  Android about a tap. If a page opened, Ultron goes back by itself and asks for that touch again. Otherwise,
  and with gesture navigation, it tells you: undo it, press **Tap** on the bar and touch the button again.
- Use **Back** and **Enter** on the bar too: Android doesn't report the gesture or the keyboard's own key.
- A button that is missing or could be two things stops the task. Ultron never guesses.
- A number that says which one it is has to match: the 9:00 alarm is never taken for the 3:33 one. Only a count may change ("3 unread").
- It asks before the same taps as Pilot. It never learns passwords, codes or card numbers.
- Tasks stay on the phone. "What have I taught you" lists them, "forget how to ..." removes one.

It builds on [OpenPhoneUse](https://github.com/joungminsung/OpenPhoneUse) (MIT): see [CREDITS.md](CREDITS.md).

## Build

Needs JDK 17, the Android SDK (platform 35, NDK 27) and Rust's Android targets.

```
cd frontend && npm run build:tauri
cd ../android && ../frontend/node_modules/.bin/tauri android build --apk --debug --target aarch64
```

The APK lands in `src-tauri/gen/android/app/build/outputs/apk/`.
