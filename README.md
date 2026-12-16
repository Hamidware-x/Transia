<div align="center">
  <img src="transia/assets/logo.png" alt="Transia app icon" width="112" />
  <h1>Transia</h1>
  <p><strong>Live translation of the text on your screen and the speech in your videos, shown as subtitles. On Windows and Linux.</strong></p>
  <p>
    <a href="README-FA.md">فارسی</a> ·
    <a href="../../releases">Download</a> ·
    <a href="CHANGELOG.md">Changelog</a>
  </p>
  <p><img src="https://img.shields.io/badge/version-0.6.0-5865F2" alt="Version 0.6.0" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20(Wayland)-333333" alt="Windows and Linux (Wayland)" />
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license" /></p>
</div>

## What is Transia?

Many games, films, courses and programs are not in your language, and often their text cannot even be selected and copied. Transia solves this in two ways:

- **It reads the screen.** Draw a box around the text once. Transia watches that box and shows the translation of every new line. This also works for a document or PDF that is open on screen.
- **It listens.** When a film has no subtitles, Transia hears the sound and writes translated subtitles while it plays.

Anything that shows text on the screen works, including documents and PDFs that are open in a viewer. You can also copy text out of a picture or video, and have the translation read aloud.

![Home page](transia/assets/guide/en/home.png)

**Contents:** [Highlights](#highlights) · [Install](#install) · [First use](#first-use) · [Screen translation](#screen-translation) · [Audio subtitles](#movie-and-audio-subtitles) · [Copy text](#copy-text-from-the-screen) · [Engines](#translation-engines) · [Speech](#speech-studio-read-aloud) · [Appearance](#subtitle-appearance) · [Shortcuts](#shortcuts) · [Troubleshooting](#troubleshooting) · [Privacy](#privacy)

## Highlights

- Works on Fedora and the Red Hat family, Debian and Ubuntu (Wayland)
- Live subtitles for films with no subtitles, without pausing
- Copy text from pictures, videos and error messages, including Persian
- Free translation without an API key (Google, Yandex, Microsoft), or AI translation with your own key
- Local AI (Ollama, LM Studio) and offline speech recognition (Whisper)
- Reads the translation, the original text, or both
- English and Persian interface with an illustrated in-app guide
- Colour themes (dark, light and coloured ones), your own themes, and browser-like zoom of the whole program

## Install

### Windows

**You need:** Windows 10 or 11 (64-bit) and an internet connection for the online engines.

1. Download **Transia-VERSION-Windows-Setup.exe** from [Releases](../../releases) (under *Assets*).
2. Run it and follow the steps. It installs for your user only; no administrator rights are needed.
3. Start **Transia** from the Start menu.

Windows SmartScreen or your antivirus may warn about the file, because the installer is not signed with a paid certificate. If you downloaded it from this page, choose **More info → Run anyway**. To remove the program, use *Settings → Apps*; your settings and translation banks stay in `%APPDATA%\Transia`.

Notes for Windows: the default shortcuts are Ctrl+Alt+T, R, O, H, P, S, X, A and C (see below). For Persian text copying, install Tesseract with its Persian pack (`winget install UB-Mannheim.TesseractOCR`). Movie and audio subtitles with Chrome or Edge hear the default **microphone**: to translate system sound, make *Stereo Mix* or a virtual cable the default input, or use offline Whisper (needs Python installed) or an API, which record system sound directly.

### Linux

**You need:** a Linux desktop with Wayland (GNOME or KDE Plasma), an internet connection during installation, and your password for system packages.

1. Download the file named **Transia-VERSION-Linux-Fedora-RedHat-Debian-Ubuntu.zip** from [Releases](../../releases) and extract it.
2. Open a terminal in the extracted folder and run this **without** `sudo`:

```bash
bash install.sh
```

The script detects `dnf` or `apt`, installs the system packages, prepares Python 3.12 and adds **Transia** to your applications menu.

To remove it, run `bash uninstall.sh`. Your settings and translation banks stay in `~/.config/Transia`.

## First use

1. Open **Translation engines** and choose the source and target language.
2. Pick an engine. The quickest way without a key: tick "I accept the risk" on the Google, Microsoft or Yandex card, then select it as the active engine.
3. Press **Test connection**.
4. **For on-screen text:** on Home, press **Select a new region**. The first time, Linux asks for permission to share the screen; tick all monitors. Drag a box around the text, press Enter, then **Start live translation**.
5. **For sound:** open **Movie & audio subtitles** and press **Start live subtitles**.

The page **User guide** inside the app explains every screen with pictures.

## Screen translation

- **Live** translation of new text, or **translate once** for a single message or menu
- Several regions at the same time, each can be switched off
- Capture all monitors, or one window only
- **Translation bank:** every translated sentence is saved and shown instantly next time. You can edit, search, export and import it, or choose not to save new ones
- **Profiles:** separate regions, bank, prompt, ignored words and speech settings for each game, series or program
- **Ignored words** for texts such as SKIP or AUTO
- Character names in dialogue get their own colour

The built-in reader works best with English and Chinese text. The language lists include English, Japanese, Korean, Chinese, Russian, German, French, Spanish, Italian, Portuguese, Turkish, Arabic and Persian; how well a language works depends on the reader and engine you use.

## Movie and audio subtitles

![Movie and audio subtitles](transia/assets/guide/en/audio.png)

Transia listens to the system sound (or a microphone) and translates piece by piece, a few seconds behind the sound. Choose **Fast**, **Balanced** or **Accurate**.

| Recognition method | API key | Where the sound goes |
|---|---|---|
| Google, in a Google Chrome window | No | Google |
| Microsoft, in a Microsoft Edge window (experimental) | No | Microsoft |
| Whisper, offline | No | Stays on your computer |
| OpenAI and compatible (Groq, …) | Yes | That service |
| Gemini, Google Cloud, Azure | Yes | That service |

For the Chrome method, install [Google Chrome](https://www.google.com/chrome) (Chromium and Firefox do not work) and click **Allow** the first time. Whisper needs a model download once, from the button on the same page.

## Copy text from the screen

Press **Super+Alt+C** and drag a box around the text. It is copied, and a window opens where you can correct or translate it.

- Offline: built-in reader (English, Chinese) or Tesseract (Persian and other languages)
- Online, optional: Gemini or OpenAI for difficult pictures

## Translation engines

| Engine | API key | Notes |
|---|---|---|
| Google, Yandex, Microsoft | No | Free but unofficial; may be rate limited or stop working |
| Google Cloud Translation | Yes | Official Google service |
| Gemini, OpenAI | Yes | More natural, conversational translation |
| Ollama, LM Studio | No | Runs on your computer; needs a strong machine |
| Translation bank only | No | Offline; shows only saved sentences |

With AI engines you can write your own **prompts** (formal, casual, …). API keys are kept in the system keyring.

## Speech Studio (read aloud)

Off by default. Read the translation, the original, or both, with a separate voice for each language.

- Engines: Edge TTS (free, good Persian voices), Azure, Gemini, OpenAI, Piper (offline, download inside the app), eSpeak NG
- Speed, volume, gender and voice; a shortcut stops the speech
- "Read only" mode: sound without subtitles

## Subtitle appearance

- Size, weight, colour, outline, background, alignment and line spacing, with a live preview
- Above, below or on the original text, or at the bottom of the screen
- Fine position adjustment and a test button for every monitor
- A **separate subtitle window**, for OBS or a second monitor

When a whole monitor is captured, the subtitle is placed beside the original so Transia does not read its own translation.

## Look of the program

In **General settings** you can choose a colour theme (dark, light, midnight and several coloured ones), make your own theme by picking four colours, and zoom the whole program from 70% to 200% like a browser (also Ctrl and +, Ctrl and -, Ctrl and 0). The default is the dark theme at 100%.

## Shortcuts

Linux defaults (Windows uses Ctrl+Alt+ instead of Super+Alt+, with R for *select a region*, P for *pause* and S for *open Transia*):

| Action | Default |
|---|---|
| Live translation on / off | Super+Alt+T |
| Select a region | Super+Alt+E |
| Translate once | Super+Alt+O |
| Show / hide translation | Super+Alt+H |
| Pause / resume | Super+Alt+W |
| Open Transia | Super+Alt+G |
| Stop speech | Super+Alt+X |
| Movie and audio subtitles | Super+Alt+A |
| Copy text from the screen | Super+Alt+C |

You can change them in **General settings**. GNOME 48+ and KDE Plasma ask you to confirm them.

If a shortcut shows as **manual** (for example on RHEL), add it in your system keyboard settings under custom shortcuts, with the command shown in the app, for example:

```
/home/USERNAME/.local/bin/transia --action toggle_live
```

## Recording with OBS

Record only the game or player window, so subtitles are not in the recording. Or show the subtitle in the separate window on a monitor you do not record.

## Troubleshooting

| Problem | Try this |
|---|---|
| No translation appears | Use borderless full screen and check "Show / hide translation" |
| "No active region is defined" | Create a region or tick its "Active" box |
| Text is read wrongly | Draw the box tightly around the text and check the source language |
| Error 429 | The free engine limited you; wait or choose another engine |
| No subtitles from sound | Play through the default output, check the source language, turn reading aloud off |
| Copied Persian text is wrong | Install Tesseract with its Persian pack and enlarge the text on screen |

Still stuck? [Open an issue](../../issues) with your Windows or Linux version, what you did and the file `transia.log` (`%APPDATA%\Transia` on Windows, `~/.config/Transia` on Linux). Remove API keys and personal information first.

## Status

The Windows edition (since 0.6.0) is new and was written without a Windows computer to test on; its automatic tests use stand-ins for Windows, so please consider it **experimental** and report any problem. The Linux edition is also **experimental**. It has been tested and works on Fedora (GNOME) and other Red Hat-based distributions. On Debian-based distributions it passed the automated tests in virtual environments (Ubuntu 24.04). Please report how it behaves on other distributions and on KDE.

The option that hides the browser window while listening was fixed in 0.4.0 and checked with GNOME's window manager (Mutter) in a virtual environment. If speech recognition stops while that window is hidden, untick the option and tell us.

## Privacy

The built-in reader, Tesseract and Whisper run on your computer. With online engines and methods, the text, sound or selected picture is sent to that service, so do not use them for confidential content. Transia collects no usage statistics.

## Credits and license

The developers and the history of every version, and who did what, are in **About** inside the program (pick one developer or show everybody) and in the [changelog](CHANGELOG.md).

Transia was created by **FarjadShp (Ali)** for Windows: [FarjadShp/Transia](https://github.com/FarjadShp/Transia).

The Linux edition, the packaged Windows installer and the features from 0.3.0 on are by **Hamidware-x (Hamid Reza)**, developed with AI assistance from Claude.

Released under the [MIT License](LICENSE). Third-party components keep their own licenses; the Vazirmatn font is under the SIL Open Font License, and the optional Piper engine is GPL-3.0-or-later.
