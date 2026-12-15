# Changelog

## 0.3.0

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

## 0.2.0
- **Speech Studio (text-to-speech)**: new, independent, OFF by default. Engines: Microsoft Edge TTS, Azure Speech, Gemini TTS, OpenAI TTS,
  Piper (offline, user-downloaded models), Windows SAPI, eSpeak NG. Per-profile settings, async queue, cancel, cache, "read only (no subtitle)" mode.
- **Update check** in the About page (GitHub Releases, SemVer, stable releases only, manual + optional automatic check; nothing is downloaded).
- About page: real library versions / licences / links read from the installed packages, internal components and external services separated.
