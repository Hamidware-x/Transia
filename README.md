<div align="center">
  <img src="transia/assets/logo.png" alt="Transia app icon" width="112" />
  <h1>Transia</h1>
  <p><strong>Live translation of on-screen text and speech, shown as subtitles. Now on Linux.</strong></p>
  <p>
    <a href="README-FA.md">راهنمای فارسی</a> ·
    <a href="../../releases">Download</a> ·
    <a href="README-LINUX.md">Linux guide (Persian)</a> ·
    <a href="CHANGELOG.md">Changelog</a>
  </p>
  <p><img src="https://img.shields.io/badge/version-0.3.0-5865F2" alt="Version 0.3.0" />
  <img src="https://img.shields.io/badge/platform-Linux%20(Wayland)-333333" alt="Linux (Wayland)" />
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license" /></p>
</div>

Transia reads text from an area of your screen, or listens to the speech in a film or video, translates it and shows the result as subtitles. It is useful for games, films and any program that is not in your language.

This edition is based on [FarjadShp/Transia](https://github.com/FarjadShp/Transia) 0.2.0 (Windows) and brings it to Linux, with new features.

![Home page](transia/assets/guide/en/home.png)

## What is new in 0.3.0

- **Linux:** Fedora and the Red Hat family, Debian and Ubuntu (Wayland).
- **Live subtitles from audio:** for films with no subtitles. No need to pause.
- **Copy text from the screen:** drag a box around a picture, video or error message. Persian is supported through Tesseract.
- **Keyless Microsoft translator**, next to Google and Yandex.
- **English and Persian interface**, with a built-in illustrated user guide.
- **Separate subtitle window** for OBS or a second monitor.
- **Read the original text aloud**, the translation, or both.

## Features

| Area | What you get |
|---|---|
| Screen translation | Live or one-off, several regions, per-program profiles, ignore list, translation bank |
| Audio subtitles | System sound or microphone; Google Chrome or Microsoft Edge (experimental), offline Whisper, or an API (OpenAI-compatible, Gemini, Google, Azure) |
| Translation engines | Google, Yandex, Microsoft (no key); Google Cloud, Gemini, OpenAI, Ollama / LM Studio |
| Copy text (OCR) | Built-in engine (English, Chinese), Tesseract (Persian and others), or Gemini / OpenAI |
| Speech | Edge TTS, Azure, Gemini, OpenAI, Piper (offline), eSpeak NG |
| Look | Font, colours, outline, background and position of the subtitles |

![Movie and audio subtitles](transia/assets/guide/en/audio.png)

## Install (Linux)

1. Download the zip from [Releases](../../releases) and extract it.
2. Open a terminal in the extracted folder and run (without `sudo`; it asks for your password itself):

```bash
bash install.sh
```

3. Open **Transia** from your applications menu. To remove it: `bash uninstall.sh`.

For the keyless Chrome speech method you also need [Google Chrome](https://www.google.com/chrome).

## Default shortcuts

| Action | Shortcut |
|---|---|
| Live translation on / off | Super+Alt+T |
| Select a region | Super+Alt+E |
| Translate once | Super+Alt+O |
| Show / hide translation | Super+Alt+H |
| Movie and audio subtitles | Super+Alt+A |
| Copy text from the screen | Super+Alt+C |
| Stop speech | Super+Alt+X |

## Status

This is the first Linux release; treat it as **experimental**.

- Automated tests: 565 pass (2 browser tests are skipped when Playwright is not installed).
- Installation and start-up were tried on Ubuntu 24.04 in a virtual environment. Fedora, RHEL and Debian machines have not been tested by the automated setup.
- This edition has not been tested on Windows. Windows users should use the [original project](https://github.com/FarjadShp/Transia).

**Known issue:** “Hide the browser window once it is listening” does not work properly, and the window cannot be minimised while it is ticked. Untick it and start the subtitles again.

## Privacy

The built-in OCR, Tesseract and Whisper run on your computer. With online engines or methods, the text, sound or selected picture is sent to that service. Translation and speech APIs need your own key. The application collects no usage statistics.

## Credits and license

- **FarjadShp (Ali):** original project.
- **Hamidware-x (Hamid Reza):** Linux edition and the 0.3.0 features.
- Developed with AI assistance from Claude.

Released under the [MIT License](LICENSE). Third-party components keep their own licenses; the Vazirmatn font is under the SIL Open Font License, and the optional Piper engine is GPL-3.0-or-later.
