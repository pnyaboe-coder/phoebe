"""Things Phoebe can do on the laptop: apps, websites, volume, documents, files, reminders, weather, news."""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from pathlib import Path

from config import DOCS

IS_WIN = sys.platform == "win32"
NOWIN = 0x08000000 if IS_WIN else 0
HOME = Path.home()
UA = {"User-Agent": "Mozilla/5.0 Phoebe/1.0"}

APPS = {
    "word": "winword", "microsoft word": "winword", "excel": "excel", "microsoft excel": "excel",
    "powerpoint": "powerpnt", "microsoft powerpoint": "powerpnt", "outlook": "outlook",
    "notepad": "notepad", "calculator": "calc", "paint": "mspaint", "settings": "ms-settings:",
    "files": "explorer", "file explorer": "explorer", "explorer": "explorer", "my files": "explorer",
    "task manager": "taskmgr", "control panel": "control", "command prompt": "cmd",
    "whatsapp": "whatsapp:", "chrome": "chrome", "google chrome": "chrome", "edge": "msedge",
    "firefox": "firefox", "camera": "microsoft.windows.camera:", "calendar": "outlookcal:",
    "store": "ms-windows-store:", "spotify": "spotify:", "snipping tool": "snippingtool",
    "clock": "ms-clock:", "photos": "ms-photos:", "wifi settings": "ms-settings:network-wifi",
}
SITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
    "facebook": "https://www.facebook.com", "instagram": "https://www.instagram.com", "twitter": "https://x.com",
    "x": "https://x.com", "tiktok": "https://www.tiktok.com", "whatsapp web": "https://web.whatsapp.com",
    "linkedin": "https://www.linkedin.com", "wikipedia": "https://www.wikipedia.org", "github": "https://github.com",
    "netflix": "https://www.netflix.com", "amazon": "https://www.amazon.com", "bbc": "https://www.bbc.com/news",
    "maps": "https://www.google.com/maps", "google maps": "https://www.google.com/maps", "drive": "https://drive.google.com",
    "google drive": "https://drive.google.com", "translate": "https://translate.google.com", "zoom": "https://zoom.us",
    "telegram": "https://web.telegram.org", "outlook web": "https://outlook.live.com", "canva": "https://www.canva.com",
}
SEARCH_URLS = {
    "youtube": "https://www.youtube.com/results?search_query=", "amazon": "https://www.amazon.com/s?k=",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search=", "google": "https://www.google.com/search?q=",
    "maps": "https://www.google.com/maps/search/", "google maps": "https://www.google.com/maps/search/",
    "github": "https://github.com/search?q=", "bing": "https://www.bing.com/search?q=",
}


def _launch(target):
    if IS_WIN:
        subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=NOWIN)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


def open_path(path):
    if IS_WIN:
        os.startfile(str(path))
    else:
        _launch(str(path))


def reveal(path):
    """Show a file in File Explorer."""
    if IS_WIN:
        subprocess.Popen(["explorer", "/select,", str(path)], creationflags=NOWIN)


def open_target(name):
    """Open an app, a known website, or a web address. Returns a message, or None if unknown."""
    n = re.sub(r"\s+", " ", name.lower().strip(" .,!?"))
    n = re.sub(r"^(the|my|microsoft)\s+", "", n) if n not in APPS and n not in SITES else n
    if n in APPS:
        _launch(APPS[n])
        return f"Opening {n.title()}."
    if n in SITES or n.replace(" ", "") in SITES:
        webbrowser.open(SITES.get(n) or SITES[n.replace(" ", "")])
        return f"Opening {name.strip()} in your browser."
    if re.match(r"^[\w\-]+(\.[\w\-]+)+(/\S*)?$", n):
        webbrowser.open("https://" + n)
        return f"Opening {n}."
    if shutil.which(n):
        _launch(n)
        return f"Opening {name.strip()}."
    return None


def search_on(site, query):
    base = SEARCH_URLS.get(site.lower().strip())
    if not base:
        return None
    webbrowser.open(base + urllib.parse.quote_plus(query))
    return f"Searching {site} for {query}."


def google(query):
    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote_plus(query))


def quick_answer(query):
    """Offline-LLM fallback: DuckDuckGo instant answer. Returns text or ''."""
    try:
        url = "https://api.duckduckgo.com/?format=json&no_html=1&skip_disambig=1&q=" + urllib.parse.quote_plus(query)
        data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=6).read())
        return (data.get("AbstractText") or data.get("Answer") or "").strip()
    except Exception:
        return ""


# ------------------------------------------------------------------ volume / media / power
def _key(vk, n=1):
    if not IS_WIN:
        return False
    import ctypes
    for _ in range(n):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.01)
    return True


VOL_UP, VOL_DOWN, VOL_MUTE, PLAY_PAUSE, NEXT, PREV = 0xAF, 0xAE, 0xAD, 0xB3, 0xB0, 0xB1


def volume(direction, amount=5):
    ok = {"up": lambda: _key(VOL_UP, amount), "down": lambda: _key(VOL_DOWN, amount), "mute": lambda: _key(VOL_MUTE)}[direction]()
    return {"up": "Volume up.", "down": "Volume down.", "mute": "Done. I toggled mute."}[direction] if ok else "I can only change the volume on Windows."


def set_volume(percent):
    _key(VOL_DOWN, 50)
    _key(VOL_UP, max(0, min(100, int(percent))) // 2)
    return f"Volume set to about {percent} percent."


def media(cmd):
    _key({"pause": PLAY_PAUSE, "play": PLAY_PAUSE, "next": NEXT, "previous": PREV}[cmd])
    return {"pause": "Done.", "play": "Done.", "next": "Next track.", "previous": "Previous track."}[cmd]


def play(query):
    q = query.lower().strip()
    if q in ("music", "some music", "a song", "songs", "my music"):
        music = HOME / "Music"
        exts = {".mp3", ".wav", ".m4a", ".flac", ".wma"}
        if music.exists():
            for f in music.rglob("*"):
                if f.suffix.lower() in exts:
                    open_path(f)
                    return f"Playing {f.stem} from your Music folder."
        webbrowser.open("https://www.youtube.com/results?search_query=relaxing+music")
        return "I did not find music files, so I opened some relaxing music on YouTube."
    webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query))
    return f"I searched YouTube for {query}. Pick the one you like and it will play."


def power(action):
    if not IS_WIN:
        return f"(Windows only) would {action}."
    cmds = {
        "shutdown": ["shutdown", "/s", "/t", "10"], "restart": ["shutdown", "/r", "/t", "10"],
        "lock": ["rundll32.exe", "user32.dll,LockWorkStation"], "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
        "cancel": ["shutdown", "/a"],
    }
    subprocess.Popen(cmds[action], creationflags=NOWIN)
    return {"shutdown": "Shutting down in ten seconds. Say cancel shutdown to stop it.",
            "restart": "Restarting in ten seconds. Say cancel shutdown to stop it.",
            "lock": "Locking your laptop.", "sleep": "Going to sleep.", "cancel": "Okay, I cancelled it."}[action]


# ------------------------------------------------------------------ documents
def safe_name(text, default="Document"):
    s = re.sub(r'[\\/:*?"<>|\r\n]+', " ", text).strip(" .")[:60]
    return s or default


def unique(path):
    path = Path(path)
    n, p = 1, path
    while p.exists():
        n += 1
        p = path.with_name(f"{path.stem} ({n}){path.suffix}")
    return p


def create_docx(title, body="", filename=None, folder=None):
    from docx import Document
    d = Document()
    d.add_heading(title, level=1)
    for block in re.split(r"\n\s*\n", body.strip()) if body.strip() else []:
        lines = block.split("\n")
        if all(l.strip().startswith(("- ", "* ", "• ")) for l in lines):
            for l in lines:
                d.add_paragraph(l.strip()[2:], style="List Bullet")
        elif block.startswith("#"):
            d.add_heading(block.lstrip("# ").strip(), level=2)
        else:
            d.add_paragraph(re.sub(r"\*\*|__", "", block.replace("\n", " ") if len(lines) == 1 else block))
    out = unique((Path(folder) if folder else DOCS) / (safe_name(filename or title) + ".docx"))
    out.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(out))
    return out


def append_note(text):
    f = DOCS / "Notes.txt"
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M}] {text}\n")
    return f


def read_notes(n=8):
    f = DOCS / "Notes.txt"
    if not f.exists():
        return []
    return f.read_text(encoding="utf-8").strip().splitlines()[-n:]


# ------------------------------------------------------------------ files and folders
def _roots():
    cands = [HOME / "Desktop", HOME / "Documents", HOME / "Downloads", HOME / "Pictures", HOME / "Music", HOME / "Videos"]
    for k in ("OneDrive",):
        p = os.environ.get(k)
        if p:
            cands += [Path(p) / "Desktop", Path(p) / "Documents"]
    return [c for c in cands if c.exists()]


def find_files(query, limit=8, folders=False, seconds=6):
    q = query.lower().strip(" .\"'")
    words = [w for w in re.split(r"\s+", q) if w]
    hits, t0 = [], time.time()
    for root in _roots():
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith((".", "$")) and d.lower() not in ("node_modules", "appdata")]
            depth = len(Path(dirpath).relative_to(root).parts)
            if depth > 4:
                dirnames[:] = []
            names = (dirnames if folders else filenames)
            for n in names:
                low = n.lower()
                if all(w in low for w in words) or q in low:
                    hits.append(Path(dirpath) / n)
                    if len(hits) >= limit:
                        return hits
            if time.time() - t0 > seconds:
                return hits
    return hits


def special_folder(name):
    n = name.lower().strip(" .")
    m = {"desktop": "Desktop", "documents": "Documents", "downloads": "Downloads", "pictures": "Pictures", "music": "Music", "videos": "Videos"}
    for k, v in m.items():
        if k in n:
            return HOME / v
    return None


def make_folder(name, where=None):
    base = where or (HOME / "Documents")
    p = unique(base / safe_name(name, "New folder"))
    p.mkdir(parents=True)
    return p


def to_trash(path):
    from send2trash import send2trash
    send2trash(str(path))


def rename(path, new):
    path = Path(path)
    new = safe_name(new, path.stem)
    if not Path(new).suffix and path.is_file():
        new += path.suffix
    target = unique(path.with_name(new)) if path.with_name(new) != path else path
    path.rename(target)
    return target


def move(path, dest_dir):
    dest_dir.mkdir(parents=True, exist_ok=True)
    return Path(shutil.move(str(path), str(unique(dest_dir / Path(path).name))))


# ------------------------------------------------------------------ reminders / timers
UNITS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600, "day": 86400}
DELAY = re.compile(r"\b(?:in|for|after)\s+(?:an?|(\d+(?:\.\d+)?))\s*(second|sec|minute|min|hour|hr|day)s?\b", re.I)
CLOCK = re.compile(r"\b(?:at|for)\s+(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?(?=\W|$)", re.I)


def parse_when(text):
    """Return (due_datetime, text_without_time_phrase) or (None, text)."""
    t = text
    now = datetime.datetime.now()
    if re.search(r"half an hour", t, re.I):
        return now + datetime.timedelta(minutes=30), re.sub(r"(in |for )?half an hour", "", t, flags=re.I)
    m = DELAY.search(t)
    if m:
        n = float(m.group(1)) if m.group(1) else 1
        return now + datetime.timedelta(seconds=n * UNITS[m.group(2).lower()]), (t[:m.start()] + t[m.end():])
    m = CLOCK.search(t)
    if m:
        h, mn = int(m.group(1)), int(m.group(2) or 0)
        ap = (m.group(3) or "").lower().replace(".", "")
        if h > 23 or mn > 59:
            return None, text
        cands = []
        for hh in ([h % 12 + (12 if ap == "pm" else 0)] if ap else ([h] if h > 12 or h == 0 else [h % 12, h % 12 + 12])):
            d = now.replace(hour=hh, minute=mn, second=0, microsecond=0)
            if d <= now:
                d += datetime.timedelta(days=1)
            cands.append(d)
        return min(cands), (t[:m.start()] + t[m.end():])
    return None, text


def nice_when(due):
    now = datetime.datetime.now()
    secs = (due - now).total_seconds()
    if secs < 90:
        return f"in {int(max(secs, 1))} seconds"
    if secs < 5400:
        return f"in {round(secs / 60)} minutes"
    return "at " + due.strftime("%I:%M %p").lstrip("0") + ("" if due.date() == now.date() else " tomorrow")


# ------------------------------------------------------------------ weather / news
def weather(city=""):
    try:
        loc = urllib.parse.quote(city.strip()) if city else ""
        url = f"https://wttr.in/{loc}?format=%l:+%C,+%t+(feels+like+%f),+humidity+%h,+wind+%w"
        out = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8"}), timeout=8).read().decode("utf-8", "ignore").strip()
        if not out or "Unknown location" in out:
            return "I could not find that place. Please tell me the city name."
        return "Weather in " + out
    except Exception:
        return "I could not get the weather. Please check your internet connection."


def news(n=5):
    try:
        req = urllib.request.Request("https://feeds.bbci.co.uk/news/rss.xml", headers=UA)
        root = ET.fromstring(urllib.request.urlopen(req, timeout=8).read())
        titles = [i.findtext("title") for i in root.iter("item")][:n]
        return "Here are the top headlines. " + " ... ".join(f"{i + 1}. {t}" for i, t in enumerate(titles))
    except Exception:
        return "I could not get the news. Please check your internet connection."
