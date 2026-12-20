# Phoebe — your voice assistant for Windows 10 / 11

Say **"Phoebe"** and she answers: *"Yes, how can I help you today?"* — then does what you ask.

## Get the installer (Phoebe-Setup.exe)

A Windows installer can only be built on Windows, so this package contains everything needed to make it with two double-clicks.

### Option A — on your own laptop (easiest)
1. Install **Python 3.12** from python.org. On the first screen **tick "Add Python to PATH"**.
2. Install **Inno Setup 6** (free): https://jrsoftware.org/isdl.php
3. Unzip this folder, then **double-click `build.bat`**. Wait 5–10 minutes.
4. Your installer appears at `installer\Output\Phoebe-Setup.exe`. Double-click it → Next → Install.

### Option B — no installs on your laptop (GitHub builds it for you)
1. Make a free GitHub account, create a new repository, and upload all of these files.
2. Open the **Actions** tab → **Build Phoebe installer** → **Run workflow**.
3. When it finishes, download **Phoebe-Setup** from the run's "Artifacts".

## First start
1. Open **Settings** → type your name and city.
2. Paste your **thinking key** (an Anthropic API key from console.anthropic.com). Without it, Phoebe still opens apps, sets reminders, manages files, fixes Wi-Fi etc., but cannot write essays, translate smartly, summarise, or answer open questions accurately.
3. Say *"Phoebe, my name is …"* and she will remember it.

## What you can say
| You say | Phoebe does |
|---|---|
| "Phoebe" | Wakes up, says "Yes, how can I help you today?" and listens |
| "Phoebe open YouTube" / "open Word / Excel / Calculator / Settings / WhatsApp" | Opens it |
| "open YouTube and search for Swahili songs" / "search for shoes on Amazon" | Opens the site and searches |
| "search for who won the match" | Searches Google and reads you the answer |
| "create a Word document called Shopping saying milk, bread" | Makes the .docx, saves in Documents\Phoebe, opens it, tells you where |
| "write a letter to my landlord about the broken tap" / CV / essay / email / homework | Writes it, saves as Word, opens it |
| "remind me to call mum in 10 minutes" / "set a timer for 5 minutes" / "set an alarm for 6:30 am" | Reminds you out loud (saved even if you restart) |
| "take a note: buy airtime" / "read my notes" | Saves to Documents\Phoebe\Notes.txt |
| "increase volume", "mute", "play music", "play Sauti Sol" | Does it |
| "lock my laptop", "shut down", "restart" | Locks now; **asks yes/no** before shutdown/restart |
| "find file invoice", "rename X to Y", "move X to downloads", "create folder School" | Does it |
| "delete file X" | Finds it, **asks permission**, sends it to the Recycle Bin (recoverable) |
| "read file report.pdf" / "summarise report.docx" | Reads aloud (say "continue" for more). Summaries/pictures ask permission before sending text to the thinking service |
| "translate good morning to Swahili" | Translates |
| "check my grammar: she go to school" | Corrects it |
| "weather", "news", "what time is it", "what's the date" | Tells you |
| "my laptop is slow" / "fix my Wi-Fi" / "Word is not opening" / "fix my laptop" | Checks, repairs what is safe, **asks first** for anything bigger, then tells you what she did |
| "my name is …", "remember that …", "what do you know about me", "forget …" | Long-term memory, stored only on your laptop |

## Controls
- **Talk / Type / Stop** buttons, a face that animates when she speaks.
- **Always listening** switch and **Privacy mode** switch (microphone fully off).
- **What I'm doing** tab shows every step as she works. **History** tab shows everything you asked.
- Closing the window keeps her in the system tray listening; use the tray icon → Quit to exit.
- **Start with Windows** is optional (installer checkbox or Settings switch).

## Privacy
- Memory, notes, history and settings live in `%APPDATA%\Phoebe` and `Documents\Phoebe`.
- Only the text of your question goes to the thinking service (Anthropic) and the speech-recognition service (Google), and your voice clips to Google for recognition while you use the wake word. A document's contents are sent **only after you say yes**.
- Want zero internet use? Turn on **Offline mode** in Settings (typing and basic laptop tasks work; voice recognition needs the optional offline model, see below).
- Your API key is stored in `%APPDATA%\Phoebe\settings.json` on your laptop.

## Honest limits
- Voice recognition uses Google's free service, so it needs internet. Optional offline listening: `pip install vosk`, download a small English model from alphacephei.com/vosk/models, and unzip it to `%APPDATA%\Phoebe\vosk-model`.
- The natural female voice (Microsoft "Jenny") needs internet the first time a sentence is spoken (then it is cached). Offline she uses the Windows female voice (Zira).
- She works inside her safe list of abilities. She does **not** run random commands, read your passwords, or click around inside any website; "does whatever I want there" means opening sites and searching on them.
- Deep repairs (network reset, system-file check) need your Windows "Yes" permission prompt. That is on purpose.
- I could not run a Windows test where this was written, so please report any hiccup (see `%APPDATA%\Phoebe\phoebe.log`).

## Troubleshooting
- *Microphone error*: Windows Settings → Privacy → Microphone → allow desktop apps.
- *PyAudio fails to install*: use Python 3.11 or 3.12.
- *Phoebe does not hear her name*: speak clearly, try Settings → Listening language `en-KE` or `en-GB`, or press **Talk**.
- *Antivirus warns about Phoebe.exe*: normal for new self-built apps; the code is all here to read.

## Files
`main.py` start · `app.py` window · `voice.py` voice & wake word · `brain.py` understanding · `actions.py` apps/files/docs/reminders · `fixer.py` laptop doctor · `llm.py` smart answers · `memory.py` memory/history · `reader.py` documents · `installer/phoebe.iss` installer · `build.bat` one-click build
