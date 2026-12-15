# Changelog

## 0.3.0
- **Copy text from the screen** (new page and shortcut): built-in OCR, Tesseract for Persian and other languages, or Gemini / OpenAI.
- Keyless **Microsoft Translator (Edge)** engine; optional error 429 protection for live subtitles (off by default).
- The browser speech window hides itself once it is listening (optional).
- Optional: do not save new translations in the bank; keep a one-off translation until it is clicked (both off by default).
- Speech test buttons use ready-made sentences; the text box is gone.
- `install.sh` supports Debian and Ubuntu as well as the Fedora family.
- Fixed: right-to-left paragraphs clipped by a few pixels at the left edge.
- **Live movie and audio subtitles** (the former "audio translation" page): new keyless method that uses Google Chrome's own speech recognition in a small Chrome window served from 127.0.0.1.
- Subtitle box position: horizontally on the region or the screen centre / left / right, plus fine offsets; test preview on every monitor.
- Fixed: subtitle box off-centre on a second monitor with display scaling.
- Speech Studio: selectable voices and gender for the source language; voice lists load by themselves.
- Fixed: the start button repeating the same message.
- Live subtitles no longer wait for the film to pause: speech is cut into short pieces (and unfinished browser results are used), with a speed setting.
- New in-app user guide in Persian and English, with pictures.
- Menu reordered; shortcuts moved into General settings. New app icon.
- "Check for updates" reads `GITHUB_REPO` (empty until the project is published).
- English interface (left to right) besides Persian (default), chosen in General settings.
- Experimental keyless recognition through Microsoft Edge.
- New app icon; wording is no longer game-only; sidebar on the right in Persian; fixed Persian sentences that start with a Latin word.
- Speech Studio: one "test target voice" button (reads the selected part, if any).
- About page reorganised; authors: Farjadshp(ali), Hamidware-x(Hamid Reza).

## Linux edition, second round
- **Audio translation** (new page): system sound or microphone -> speech-to-text (offline Whisper, or an OpenAI-compatible / Gemini / Google / Azure API) -> the usual translation engines -> subtitle and speech.
- **Speech Studio** can read the original, the translation, or both in either order; separate voice for the source language.
- **Subtitle window** as an alternative to the floating overlay (for OBS and second monitors).
- Multi-monitor: all monitors are granted once per layout; missing ones are asked for again; button to the system display settings.
- Shortcuts: Super+Alt defaults on Linux, "stop speech" and "audio translation" actions, warnings for combinations the desktop uses, recording works with a non-Latin keyboard layout.
- Fixed: white strips above and below drop-down lists (dark palette + Fusion style).

## Linux port (Fedora / RHEL, Wayland) of 0.2.0
- Capture through the ScreenCast portal + PipeWire; global shortcuts through the GlobalShortcuts portal with a `--action` command fallback.
- UI and overlay run through XWayland; with monitor capture the subtitle is kept off the captured regions.
- API keys in the desktop keyring, Piper runtime as a private venv, `install.sh` / `uninstall.sh`. See README-LINUX.md.

## 0.2.0
- **Speech Studio (text-to-speech)**: new, independent, OFF by default. Engines: Microsoft Edge TTS, Azure Speech, Gemini TTS, OpenAI TTS,
  Piper (offline, user-downloaded models), Windows SAPI, eSpeak NG. Per-profile settings, async queue, cancel, cache, "read only (no subtitle)" mode.
- **Update check** in the About page (GitHub Releases, SemVer, stable releases only, manual + optional automatic check; nothing is downloaded).
- About page: real library versions / licences / links read from the installed packages, internal components and external services separated.
