# Changelog

## 0.6.0 — Hamidware-x (Hamid Reza)

### New
- **Windows edition** with a `Transia-<version>-Windows-Setup.exe` installer attached to each release (installs for your user, no Python needed). Windows SmartScreen may warn because the installer is not signed.
- System-sound and microphone capture on Windows (WASAPI) for live movie and audio subtitles.
- The Chrome / Edge speech window is put away (minimised) on Windows once listening starts.

### Changed
- Download files have clearer names: `Transia-<version>-Windows-Setup.exe` for Windows and `Transia-<version>-Linux-Fedora-RedHat-Debian-Ubuntu.zip` for Linux.
- The in-app guide shows the shortcuts of your own system.
- Chrome, Edge and Tesseract are found automatically on Windows.
- Spelling, wording and other small corrections in texts and messages.


## 0.5.0 — Hamidware-x (Hamid Reza)

### New
- **Zoom for the whole program, like a browser:** text, buttons and spacing from 70% to 200%. Use the slider in General settings (Look of the program) or Ctrl and + / - / 0. The default is 100%.

## 0.4.0 — Hamidware-x (Hamid Reza)

### New
- **Colour themes:** dark (default), light, midnight and several coloured ones, and your own themes made from four colours. The setting is in General settings, below OCR and speed.
- **Developers and development history** in the About page: pick one developer or show everybody together; each shows their GitHub links and their versions, newest first, with what was added, changed or fixed.
- Option to limit how many processor cores OCR may use (default: automatic, nothing changes).

### Changed
- The guide and descriptions mention that documents and PDFs open on screen can be translated too.
- Spelling, wording and other small corrections in texts, messages and page layouts.

### Fixed
- "Hide the browser window once it is listening" did not work on GNOME and its minimise buttons stopped working (the window was marked "skip taskbar", which GNOME answers by refusing to minimise it).
- Small visual and wording fixes.

## 0.3.0 — Hamidware-x (Hamid Reza)

### New
- Linux edition: Fedora and the Red Hat family, Debian and Ubuntu (Wayland).
- Movie and audio subtitles: Google Chrome or Microsoft Edge (experimental) without a key, offline Whisper, or an API.
- Copy text from the screen, including Persian through Tesseract.
- Keyless Microsoft translator; optional error 429 protection for live subtitles.
- English interface besides Persian, and an illustrated in-app user guide.
- Separate subtitle window; subtitle position controls for every monitor.
- Speech Studio: read the original, the translation or both, with separate voices.
- Options: do not save new translations; keep a one-off translation until clicked.
- New app icon and reordered menu.

### Fixed
- Subtitle box off-centre on a scaled second monitor.
- White strips around drop-down lists; clipped right-to-left text.
- Repeated message from the start button.

## 0.2.0 — FarjadShp (Ali)
- **Speech Studio (text-to-speech)**: new, independent, OFF by default. Engines: Microsoft Edge TTS, Azure Speech, Gemini TTS, OpenAI TTS,
  Piper (offline, user-downloaded models), Windows SAPI, eSpeak NG. Per-profile settings, async queue, cancel, cache, "read only (no subtitle)" mode.
- **Update check** in the About page (GitHub Releases, SemVer, stable releases only, manual + optional automatic check; nothing is downloaded).
- About page: real library versions / licences / links read from the installed packages, internal components and external services separated.
