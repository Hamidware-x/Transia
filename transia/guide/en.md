# What does Transia do?
It translates text or speech in another language for you and shows it on screen like a subtitle. There are two main ways:
- **Reading text on screen:** when you can see the words (a film's English subtitle, a program's text, a game, or a document or PDF that is open on screen…). You draw a box around them and the translation is shown.
- **Listening:** when there are no subtitles. The app hears the film or video and makes subtitles while it plays.
![idea]

# Quick start
First time? This part is all you need.
1. Open “Translation engines”. Choose the **source language** (the language of the film or program) and the **target language**.
2. Get a translation engine ready. Easiest, with no key: in the card “Google Translate — no key” tick “I accept the risk; enable it”, then pick it as “Active engine” at the top.
3. Press “Test connection”. If you see “Connected ✓”, you are ready.
4. **For text on screen:** on “Home” press “Select a new region”, drag a box around the subtitle area and press Enter. Then press “Start live translation”.
5. **For sound:** open “Movie & audio subtitles” and press “Start live subtitles”.
@linux > The first time the screen is captured, Linux shows a permission window. Tick all monitors.

# Home
![home]
This is the dashboard.
- **Active profile:** the profile in use. “New profile…” makes another one.
- **Start / stop live translation:** the app keeps watching your regions and translates every new text.
- **System status:** active engine, connection, saved sentences and the speed of the last translation.
- **Select a new region:** makes a permanent box that is remembered.
- **Translate once:** draw a box; it is translated a single time and disappears after a few seconds. Great for one message or menu.
- **Show / hide translation:** hides the subtitle for a moment.
- **Pause / resume:** pauses processing without switching live translation off.

# Translation engines
![engines]
An “engine” is the service that does the translating.
- **Google, Yandex and Microsoft (Edge) without a key:** free and fast but unofficial; they can be rate limited or stop working. Tick the box to enable them. If one fails, try another. Microsoft does not need the Edge browser.
- **Gemini and OpenAI:** more natural, conversational translation. They need an API key (a secret code from the company's site; for Gemini: aistudio.google.com/apikey). Paste it into “API key”. “Fetch models” refreshes the model list.
- **Official Google Translate:** needs a Google Cloud key.
- **Local AI:** runs on your own computer (Ollama or LM Studio); no internet, but needs a strong computer.
- **Use only the translation bank:** offline mode; only sentences translated before are shown.
> API keys are kept in the system's secure keyring. Never send your key to anyone.

# Translation regions
![regions]
A “region” is a box that tells the app which part of the screen to read. The smaller and tighter around the text, the better and faster the result.
- **Method:** “all monitors” (recommended) or “one window only”.
- **New region:** drag with the mouse. Enter confirms, Esc cancels, Delete lets you draw again.
- **Edit position/size, Rename, Delete:** select the region in the table first.
- **“Active” column:** an unticked region is not read. You can have several at once.
- **Choose screen/window again:** if you answered the permission window wrongly or plugged in a new monitor.
> When a whole monitor is read, the translation is placed below or above the original so the app does not read its own translation.

# Translation bank
![bank]
Every translated sentence is saved here. Next time it appears instantly, without internet.
- **Search** the original or the translation.
- **Edit:** double-click a translation and correct it. Your corrections are never overwritten.
- **Delete selected / Clear the whole bank:** clearing cannot be undone; export first.
- **Export JSON or SQLite / Import bank:** for backups or sharing with friends.
- **Add to ignored words:** for annoying texts that should not be translated.
- **Do not save new translations:** off by default. When on, nothing new is written to disk; what is already saved is still used.

# Speech Studio
![speech]
If you want to **hear** the translation, set it up here. It is off by default.
1. Tick “Enable Speech Studio” and “Read new translations automatically”.
2. Choose a speech engine. **Edge TTS** is free, needs no key and has good Persian voices. **Piper** works offline, but download its engine and a voice model at the bottom of this page.
3. “What to read”: the translation, the original, or both.
4. Pick the target and source voices, speed and volume.
- **Test target / source voice:** reads a ready-made sentence in that language with the chosen voice.
- **Read only:** no subtitle, only sound.
- **Queue behaviour:** when a new translation arrives, cut the old speech, queue it, or wait.
> Turn reading aloud off while using subtitles from film sound: while the app is speaking it cannot listen.

# Movie and audio subtitles
![audio]
For films, series, online classes or any video without subtitles. **Do not pause the film**; the translation arrives piece by piece while it plays, a few seconds behind the sound.
- **Listen to:** “System sound” is whatever plays through your speakers or headphones (no microphone needed). “Microphone” is for people talking near you.
- **Speech language:** the “source language” on the Translation engines page. If it is wrong, nothing is recognised properly.
- **Subtitle speed:** “Fast” means less delay but short pieces; “Accurate” means fuller sentences but later. Start with “Balanced”.
## Recognition methods
- **Google Chrome (no key):** Google Chrome must be installed. A small window opens; click “Allow” the first time. Once it is listening it hides itself, and it closes when you stop the subtitles. If nothing is heard on your system, untick “Hide the browser window once it is listening”.
- **Microsoft Edge (no key, experimental):** like Chrome but not as good.
- **Whisper offline:** no internet. Press “Install / download model” first. A bigger model is more accurate and slower.
- **API (OpenAI, Groq, Gemini, Google Cloud, Azure):** needs a key, usually accurate, may cost money.
- **Sensitivity and end-of-sentence pause:** only for Whisper and APIs. In a noisy place choose “only loud sound”.
- **Protection against error 429:** off by default. It only affects keyless translation engines: pieces are translated further apart and together, so subtitles arrive a little later. Turn it on only if you see error 429.
> Sound may be sent to Google, Microsoft or another service; do not use this for private conversations.

# Subtitle style
![appearance]
Every change shows in the preview at once.
- **Size, weight, line spacing, alignment and text colour.**
- **Position:** on the original text, below it, above it, or at the bottom of the screen.
- **Horizontal box position and offsets:** if the box is in a bad place (especially on a second monitor) use these and press “Test on screen”.
- **Background and outline:** to stay readable over bright or busy pictures.
- **Character name colours:** in dialogue such as JASON: Hello the name gets its own colour.
- **Display in:** on the screen itself, or in a separate window you can move to another monitor.

# AI and prompts
![prompts]
A “prompt” tells the AI how to translate (formal, casual…). It only affects Gemini, OpenAI and local AI.
- The default prompt cannot be changed; use “New prompt (from default)” to make your own.
- A prompt can be set for everything, for one engine or for one profile.
- Keep the variables in braces, such as {target_language}.

# Copy text from the screen
![ocr]
For words you cannot select and copy (in a picture, a video or an error message).
@linux 1. Press **Super+Alt+C** (or the button on this page).
@win 1. Press **Ctrl+Alt+C** (or the button on this page).
2. Drag a box around the text and release the mouse.
3. The text is copied, and a window opens where you can correct it, copy it again or translate it. If you select part of it, “Copy text” copies only that part.
## Reading method
- **Automatic (offline):** recommended. English is read by the built-in engine, Persian by Tesseract.
- **Built-in engine:** English and Chinese; it cannot read Persian.
- **Tesseract:** Persian and other languages. If it is not installed, the install command is shown there.
- **Gemini or OpenAI (online):** for difficult text. Needs an API key and sends the picture of the area; do not use it for confidential text.
> No OCR is perfect; check numbers and names. Larger text gives better results.

# Profiles
![profiles]
A “profile” is a separate set of settings for each use: one for a series, one for work software, one for a game. Each has its own translation bank, regions, target window, prompt, ignored words and speech settings.
- **New / Activate / Delete.**
- **Ignored words:** words such as SKIP or AUTO that are on screen and should not be translated.

# General settings and shortcuts
![general]
- **App language:** فارسی or English. The app restarts.
- **Look of the program:** a colour theme (dark, light, midnight and several coloured ones), your own theme (choose four colours, then “Save and apply”), and the size of the program and its text, like a browser’s zoom (70% to 200%). Ctrl and + make it bigger, Ctrl and - smaller, and Ctrl and 0 returns to 100%.
- **Shortcuts:** click a box, press the new keys, then “Save and apply”.
- **OCR and speed:** on a slow computer increase the image check interval. If text is translated half-written, increase the minimum gap.
- **Translate once:** how long it stays on screen, or “Keep the translation until I click it” (off by default). Click the translation box itself.
- **Application:** keep running in the tray, and open the data folder.
## Default shortcuts
@linux - Super+Alt+T : live translation (Super is the Windows key)
@win - Ctrl+Alt+T : live translation
@linux - Super+Alt+E : select a region
@win - Ctrl+Alt+R : select a region
@linux - Super+Alt+O : translate once
@win - Ctrl+Alt+O : translate once
@linux - Super+Alt+H : show/hide translation
@win - Ctrl+Alt+H : show/hide translation
@linux - Super+Alt+W : pause/resume
@win - Ctrl+Alt+P : pause/resume
@linux - Super+Alt+G : open the app
@win - Ctrl+Alt+S : open the app
@linux - Super+Alt+X : stop speech
@win - Ctrl+Alt+X : stop speech
@linux - Super+Alt+A : movie and audio subtitles
@win - Ctrl+Alt+A : movie and audio subtitles
@linux - Super+Alt+C : copy text from the screen
@win - Ctrl+Alt+C : copy text from the screen
@linux > If a shortcut says “manual”, make a custom shortcut in the Linux keyboard settings with the command shown there.

# Tips and troubleshooting
- **No translation visible:** run the film or program in borderless full screen and check “Show / hide translation”.
- **“No active region is defined”:** make a region or tick its “Active” box.
- **Text is read wrongly:** draw the box tightly around the text and check the source language.
- **Error 429:** the free engine limited you; wait a little or choose another engine.
- **No subtitles from sound:** the film must play through the system's default output, the source language must be right, and reading aloud should be off.
- **Copied Persian text is wrong:** install Tesseract with its Persian pack and make the text bigger on screen.
- **Recording with OBS:** record only the film or program window, or move the subtitle to a separate window on another monitor.

# About and updates
The “About” page lists the version, the developers with the history of every version (pick one developer or show everybody) and what the app can access. “Check for updates” only tells you whether a newer version exists; nothing is installed automatically.
