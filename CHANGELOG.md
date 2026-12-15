# Changelog

## 0.4.0 — Hamidware-x (Hamid Reza)

### New
- **Colour themes:** dark (default), light, midnight and several coloured ones, and your own themes made from four colours. The setting is in General settings, below OCR and speed.
- **Developers and development history** in the About page: pick one developer or show everybody together; each shows their GitHub links and their versions, newest first, with what was added, improved or fixed.
- Option to limit how many processor cores OCR may use (default: automatic, nothing changes).
- The guide and descriptions mention that documents and PDFs open on screen can be translated too.

### Improved
- "Check for updates" now says so when your version is newer than the latest release on GitHub.
- The developers' names appear only in the Developers section of About.
- Status colours (green / yellow / red text) follow the theme so they are readable on light themes.

### Fixed
- "Hide the browser window once it is listening" did not work on GNOME and its minimise buttons stopped working (the window was marked "skip taskbar", which GNOME answers by refusing to minimise it).
- In light themes, the menu item under the mouse was not highlighted until it was clicked.
- "Check for updates" said nothing was configured in copies installed before the repository was published.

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
