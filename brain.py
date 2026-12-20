"""Phoebe's brain: understands a request, does it, and answers kindly."""
import datetime
import logging
import re
from pathlib import Path

import actions
import fixer
import reader
from llm import LLM
from voice import WAKE

log = logging.getLogger("phoebe")

YES = re.compile(r"^\s*(yes|yeah|yep|yup|ok|okay|sure|go ahead|do it|please do|proceed|alright|continue|i agree)\b", re.I)
NO = re.compile(r"^\s*(no|nope|cancel|don'?t|do not|never ?mind|stop)\b", re.I)

LANGS = {"swahili": "sw", "kiswahili": "sw", "french": "fr", "spanish": "es", "german": "de", "arabic": "ar", "chinese": "zh-CN",
         "hindi": "hi", "portuguese": "pt", "italian": "it", "russian": "ru", "japanese": "ja", "somali": "so", "amharic": "am",
         "zulu": "zu", "english": "en", "luganda": "lg", "kikuyu": "ki"}

NEEDS_KEY = ("For that I need my thinking key. Please open Settings, paste your Anthropic key, and I will be able to do it. "
             "Everything else on your laptop already works without it.")


def part_of_day():
    h = datetime.datetime.now().hour
    return "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"


class Brain:
    def __init__(self, cfg, mem, step=None):
        self.cfg, self.mem = cfg, mem
        self.step = step or (lambda t: None)
        self.llm = LLM(cfg)
        self.pending = None          # waiting for yes/no
        self.read_queue = []         # text still to be read aloud
        R = lambda p, f: (re.compile(p, re.I), f)
        self.routes = [
            R(r"^(?:good )?(morning|afternoon|evening|night)\b[\s,!.]*$|^(hello|hi|hey)\b[\s,!.]*$", self.r_greet),
            R(r"^(?:how are you|how are you doing|how do you do)\b.*$", lambda m, t: "I am very well, thank you for asking. How can I help you?"),
            R(r"^(?:thank you|thanks|thank you very much|asante|asante sana)\b.*$", lambda m, t: "You are most welcome. I am happy to help."),
            R(r"^(?:stop|ok|okay|alright|never ?mind|bye|goodbye)[\s.!]*$", lambda m, t: "Okay. Call me whenever you need me."),
            R(r"^(?:continue|keep going|go on|next)(?: reading)?[\s.!]*$", self.r_continue_read),
            R(r"\bcancel (?:the )?(?:shut ?down|restart)\b", lambda m, t: actions.power("cancel")),
            R(r"\b(shut ?down|turn off|switch off|power off)\b.*\b(laptop|computer|pc|it)\b|^shut ?down[\s.!]*$", self.r_shutdown),
            R(r"\b(restart|reboot)\b", self.r_restart),
            R(r"\block\b.*\b(laptop|computer|pc|screen)\b|^lock[\s.!]*$", lambda m, t: actions.power("lock")),
            R(r"\b(sleep|hibernate)\b.*\b(laptop|computer|pc)\b|^(go to )?sleep[\s.!]*$", lambda m, t: actions.power("sleep")),
            R(r"\bset (?:the )?volume (?:to|at) (\d{1,3})", lambda m, t: actions.set_volume(m.group(1))),
            R(r"\b(?:un)?mute\b", lambda m, t: actions.volume("mute")),
            R(r"\b(increase|raise|turn up|louder|volume up|higher)\b.*(volume|sound)?|\bvolume up\b", lambda m, t: actions.volume("up")),
            R(r"\b(decrease|lower|turn down|quieter|volume down|reduce)\b.*(volume|sound)?|\bvolume down\b", lambda m, t: actions.volume("down")),
            R(r"^(?:please )?(pause|resume)(?: the)?(?: music| song| video)?[\s.!]*$", lambda m, t: actions.media("pause")),
            R(r"\b(next|skip)\b.*\b(song|track|music)\b", lambda m, t: actions.media("next")),
            R(r"\b(previous|last)\b.*\b(song|track)\b", lambda m, t: actions.media("previous")),
            R(r"\bwhat(?:'s| is)?(?: the)?(?: current)? time\b|\btime is it\b|^time[\s?.!]*$", self.r_time),
            R(r"\b(?:today'?s|the|what(?:'s| is)(?: the)?) date\b|what day is it|what is today", self.r_date),
            # memory
            R(r"\bmy name is (?P<n>[A-Za-z][A-Za-z' -]{1,30}?)(?:[.,!]|$| and )", self.r_name),
            R(r"\bwhat(?:'s| is) my name\b|\bwho am i\b", self.r_whoami),
            R(r"\bwhat (?:do you|can you) (?:know|remember) about me|\bwhat do you remember\b", self.r_what_know),
            R(r"\bforget (?:about |that |everything about )?(?P<k>.+)", self.r_forget),
            R(r"^(?:please )?remember (?:that )?(?P<f>.+)", self.r_remember),
            R(r"\b(?:i work (?:as|at|in|for)|i live in|i study|i am studying|my (?:favou?rite [\w ]+|phone|email|birthday|school|company|business|job|work) is)\b.+", self.r_remember_self),
            # reminders
            R(r"\b(?:remind me|set (?:an? )?(?:timer|alarm|reminder)|timer for|wake me)\b", self.r_remind),
            R(r"\b(?:what|show|list)\b.*\b(?:reminders|alarms|timers)\b", self.r_list_reminders),
            # notes
            R(r"\b(?:read|show|open|what are) (?:me )?my notes\b", self.r_show_notes),
            R(r"^(?:please )?(?:take|make|write|save|add|jot)(?: down)?(?: a)? note\b[\s:,]*(?:that |saying |to )?(?P<n>.+)", self.r_note),
            # writing
            R(r"\b(?:create|make|new|write|start|generate)\b.*\b(?:word document|word doc|document|doc|docx)\b|\b(?:create|make|new)\b.*\b(?:on|in|using) (?:microsoft )?word\b", self.r_document),
            R(r"\b(?:write|draft|compose|create|make|prepare)\b\s+(?:me\s+)?(?:an?|my|the|some)?\s*(?P<k>cover letter|letter|cv|c\.v\.|resume|homework|essay|e-?mail|report|speech|assignment|poem|story|application)\b(?P<rest>.*)", self.r_write),
            # files
            R(r"\b(?:create|make|new)\b (?:an? )?(?:new )?folder\b[\s,]*(?:called|named)?\s*(?P<q>.+)", self.r_make_folder),
            R(r"\brename\b (?:the |my )?(?:file |folder )?(?P<a>.+?) (?:to|as) (?P<b>.+)", self.r_rename),
            R(r"\bmove\b (?:the |my )?(?:file |folder )?(?P<a>.+?) (?:in)?to (?:the |my )?(?P<b>.+)", self.r_move),
            R(r"\b(?:delete|remove|erase|trash)\b (?:the |my |this )?(?:file |folder |document )?(?:called |named )?(?P<q>.+)", self.r_delete),
            R(r"\b(?:find|locate|where is|where'?s|look for|search for)\b (?:my |the |a )?(?:files? |folders? |documents? |pdfs? |pictures? |photos? )(?:called |named |about )?(?P<q>.+)", self.r_find),
            R(r"\bsummari[sz]e\b (?:the |my |this )?(?:file |document |pdf )?(?P<q>.+)", self.r_summarize),
            R(r"\bread\b (?:out |aloud )?(?:the |my |this )?(?:file |document |pdf |image |picture )?(?P<q>.+?)(?: (?:out loud|aloud|to me))?[\s.!]*$", self.r_read),
            # language help
            R(r"\btranslate\b\s*(?P<t>.+?)\s*(?:\b(?:in)?to\s+(?P<l>[A-Za-z]+))?[\s.!?]*$", self.r_translate),
            R(r"\bhow (?:do you|to|can i) say\b\s*(?P<t>.+?)\s+in\s+(?P<l>[A-Za-z]+)", self.r_translate),
            R(r"\b(?:check|fix|correct|proofread|improve)\b.*\b(?:spelling|grammar|my sentence|my text|this text)\b[\s:,]*(?P<t>.*)", self.r_grammar),
            # info
            R(r"\bweather\b|\bforecast\b|\bis it (?:raining|hot|cold)\b", self.r_weather),
            R(r"\bnews\b|\bheadlines\b", lambda m, t: actions.news()),
            # laptop doctor
            R(r"(?P<app>[\w .+-]{2,30}?) (?:is |was |are )?(?:not opening|won'?t open|will not open|isn'?t opening|keeps? crashing|not responding|frozen|stuck)", self.r_app_broken),
            R(r"\b(?:wi-?fi|internet|network|connection)\b.*\b(?:not working|isn'?t working|down|problem|issue|disconnect\w*|slow|fix|can'?t|cannot|won'?t)\b|\b(?:fix|repair)\b.*\b(?:wi-?fi|internet|network)\b", self.r_wifi),
            R(r"\b(?:slow|lagging|laggy|freezing|hanging|sluggish|speed up|clean up)\b", self.r_slow),
            R(r"\b(?:fix|repair|solve|diagnose|check|scan)\b.*\b(?:laptop|computer|pc|problem|errors?|issues?|everything)\b|something(?:'s| is) wrong|what(?:'s| is) wrong\b|\bhealth check\b", self.r_health),
            R(r"\b(?:show|open|see|what)\b.*\bhistory\b|what did i (?:ask|say)", self.r_history),
            R(r"\bwho are you\b|\bwhat can you do\b|\bhelp me\b[\s.!]*$|^help[\s.!]*$", self.r_about),
            # web / apps
            R(r"\bsearch (?:for )?(?P<q>.+?) (?:on|in|at) (?P<s>youtube|amazon|wikipedia|google|maps|google maps|github|bing)\b", self.r_search_site),
            R(r"^(?:please )?(?:open|launch|start|run|go to|take me to|show me)\s+(?:the |my )?(?P<t>.+?)(?:\s+(?:app|application|site|website|page|for me))?[\s.!]*$", self.r_open),
            R(r"^(?:please )?play\s+(?P<q>.+?)[\s.!]*$", lambda m, t: actions.play(m.group("q"))),
            R(r"^(?:please )?(?:search|google|look up|find out|search for|browse)\s+(?:for\s+|about\s+)?(?P<q>.+)", self.r_search),
        ]

    # ------------------------------------------------------------------ main entry
    def clean(self, text):
        text = (text or "").strip()
        text = WAKE.sub("", text, count=1).strip() if WAKE.match(text) else text
        return text.strip(" ,")

    def handle(self, text):
        text = self.clean(text)
        if not text:
            return "I'm listening. How can I help you?"
        self.mem.log("user", text)
        try:
            if self.pending:
                fn, self.pending = self.pending, None
                if YES.match(text):
                    reply = fn()
                elif NO.match(text):
                    reply = "Okay, I will not do that."
                else:
                    reply = self.route(text)
            else:
                reply = self.route(text)
        except Exception as e:
            log.exception("handle failed")
            reply = f"I'm sorry, something went wrong while doing that. {self._plain(e)}"
        self.mem.log("phoebe", reply)
        return reply

    def route(self, text):
        for rx, fn in self.routes:
            m = rx.search(text)
            if m:
                reply = fn(m, text)
                if reply:
                    return reply
        return self.ask(text)

    def confirm(self, question, fn):
        self.pending = fn
        return f"{question} Please say yes or no."

    @staticmethod
    def _plain(e):
        s = str(e)
        return s[:160] if s else e.__class__.__name__

    # ------------------------------------------------------------------ thinking
    def ask(self, text, **kw):
        if not self.llm.available():
            ans = "" if self.cfg.get("offline") else actions.quick_answer(text)
            if ans:
                return ans
            if not self.cfg.get("offline"):
                actions.google(text)
                return ("I am not sure about that one, and I do not want to guess. I opened Google for you. "
                        "If you add my thinking key in Settings, I can find and read the correct answer to you myself.")
            return "I am not sure about that, and I am in offline mode, so I cannot check. I do not want to guess."
        self.step("Thinking about your question...")
        try:
            return self.llm.ask(text, facts=self.mem.facts(), history=self.mem.recent(8), **kw)
        except Exception as e:
            log.warning("llm failed: %s", e)
            return "I could not reach my thinking service just now. Please check your internet connection and your key in Settings."

    def need_llm(self):
        return None if self.llm.available() else NEEDS_KEY

    # ------------------------------------------------------------------ simple handlers
    def r_greet(self, m, t):
        low = t.lower()
        who = f", {self.cfg.get('user_name')}" if self.cfg.get("user_name") else ""
        if "night" in low:
            return f"Good night{who}. Rest well."
        if m.group(1) in ("morning", "afternoon", "evening", "MORNING") or low.startswith(("good", )):
            return f"{part_of_day()}{who}. How can I help you today?"
        return f"Hello{who}. How can I help you today?"

    def r_time(self, m, t):
        return "It is " + datetime.datetime.now().strftime("%I:%M %p").lstrip("0") + "."

    def r_date(self, m, t):
        return "Today is " + datetime.datetime.now().strftime("%A, %d %B %Y").replace(" 0", " ") + "."

    def r_shutdown(self, m, t):
        return self.confirm("Do you want me to shut down the laptop? Please save your work first.", lambda: actions.power("shutdown"))

    def r_restart(self, m, t):
        return self.confirm("Do you want me to restart the laptop? Please save your work first.", lambda: actions.power("restart"))

    # ------------------------------------------------------------------ memory
    def r_name(self, m, t):
        name = m.group("n").strip().title()
        self.cfg.set("user_name", name)
        self.mem.add_fact(f"The user's name is {name}.")
        return f"Nice to meet you, {name}. I will remember your name."

    def r_whoami(self, m, t):
        n = self.cfg.get("user_name")
        return f"Your name is {n}." if n else "I do not know your name yet. You can tell me by saying: my name is, and then your name."

    def r_what_know(self, m, t):
        f = self.mem.facts()
        return "Here is what I remember about you. " + " ".join(f[-12:]) if f else "I do not remember anything about you yet. Tell me about yourself and I will remember."

    def r_forget(self, m, t):
        k = m.group("k").strip(" .")
        n = self.mem.forget(k)
        return f"Okay, I forgot what I knew about {k}." if n else f"I did not have anything saved about {k}."

    def r_remember(self, m, t):
        f = m.group("f").strip(" .")
        self.mem.add_fact(f)
        return "Okay, I will remember that."

    def r_remember_self(self, m, t):
        if re.search(r"\b(slow|broken|not working|isn'?t working|dead|stuck|frozen|crash\w*|hanging|problem|error)\b", t, re.I):
            return None  # a problem to fix, not a fact to remember
        self.mem.add_fact("The user said: " + t.strip(" ."))
        return None if "?" in t else "Thank you for telling me. I will remember that."

    # ------------------------------------------------------------------ reminders
    def r_remind(self, m, t):
        due, rest = actions.parse_when(t)
        if not due:
            return "When should I remind you? For example, say: remind me in 10 minutes, or set an alarm for 7:30 in the morning."
        label = re.sub(r"\b(remind me|set (?:an? )?(?:timer|alarm|reminder)|timer|alarm|wake me(?: up)?|please|to|that|for|at|in)\b", " ", rest, flags=re.I)
        label = re.sub(r"\s+", " ", label).strip(" .,")
        low = t.lower()
        kind = "Timer" if "timer" in low else "Alarm" if ("alarm" in low or "wake me" in low) else "Reminder"
        text = label if label and kind == "Reminder" else (f"{kind}! Your {kind.lower()} has finished" if not label else f"{kind}: {label}")
        self.mem.add_reminder(due.timestamp(), text)
        self.step(f"{kind} saved for {due:%H:%M}.")
        return f"Okay. I will {'remind you' if kind == 'Reminder' else 'alert you'} {actions.nice_when(due)}."

    def r_list_reminders(self, m, t):
        up = self.mem.upcoming()
        if not up:
            return "You have no reminders, alarms or timers waiting."
        return "You have: " + "; ".join(f"{datetime.datetime.fromtimestamp(d):%H:%M} {txt.rstrip('.!')}" for d, txt in up[:5]) + "."

    # ------------------------------------------------------------------ notes / documents
    def r_note(self, m, t):
        f = actions.append_note(m.group("n").strip())
        self.step(f"Saved your note in {f}")
        return f"Saved. Your note is in the file {f.name} inside Documents, Phoebe."

    def r_show_notes(self, m, t):
        n = actions.read_notes()
        return "Your latest notes are: " + " ... ".join(n) if n else "You have no notes yet."

    def r_document(self, m, t):
        name = re.search(r"\b(?:called|named|titled)\s+(.+?)(?=\s+(?:and|saying|that says|with|about)\b|$)", t, re.I)
        content = re.search(r"\b(?:saying|that says|with the text|which says|containing|write)\s*[:,]?\s+(.+)$", t, re.I)
        about = re.search(r"\babout\s+(.+)$", t, re.I)
        title = (name.group(1) if name else None)
        body = ""
        if content and not re.match(r"^(a|an|the) (letter|document)", content.group(1), re.I):
            body = content.group(1).strip()
        elif about:
            topic = about.group(1).strip()
            title = title or topic.capitalize()
            if self.llm.available():
                self.step("Writing the document for you...")
                body = self.llm.ask(f"Write a clear, well organised document about: {topic}. Use short paragraphs. No markdown symbols except '- ' for bullets.", long=True, search=False)
        title = (title or "My Document").strip(" .").title()
        self.step("Creating a Word document...")
        path = actions.create_docx(title, body)
        self.step(f"Saved: {path}")
        actions.open_path(path)
        actions.reveal(path)
        return f"Done. I created the document {path.name} and saved it in your Documents, Phoebe folder. I opened it for you."

    def r_write(self, m, t):
        key = self.need_llm()
        if key:
            return key
        kind = m.group("k").lower()
        self.step(f"Writing your {kind}...")
        text = self.llm.ask(
            f"The user asked: \"{t}\". Write the complete {kind} now, ready to use. Ask no questions; where a detail is unknown "
            f"use a clear placeholder in [square brackets]. Plain text, short paragraphs, '- ' for bullets, no markdown symbols.",
            facts=self.mem.facts(), long=True, search=False)
        title = kind.title() + " - " + (re.sub(r"\W+", " ", m.group("rest")).strip()[:35] or datetime.date.today().isoformat())
        path = actions.create_docx(title, text)
        actions.open_path(path)
        self.step(f"Saved: {path}")
        if "mail" in kind:
            return f"Here is your email. I also saved it as a Word file in Documents, Phoebe. {text}"
        return f"I wrote your {kind} and saved it as {path.name} in Documents, Phoebe. I opened it so you can read and edit it."

    # ------------------------------------------------------------------ files
    def _first(self, q, folders=False):
        hits = actions.find_files(q, limit=3, folders=folders)
        return hits

    def r_find(self, m, t):
        folders = bool(re.search(r"\bfolders?\b", t, re.I))
        self.step(f"Searching your Desktop, Documents, Downloads and more for {m.group('q')}...")
        hits = actions.find_files(m.group("q"), folders=folders)
        if not hits:
            return f"I could not find anything called {m.group('q')}. Try a shorter part of the name."
        actions.reveal(hits[0])
        listing = "; ".join(f"{h.name} in {h.parent.name}" for h in hits[:5])
        return f"I found {len(hits)}: {listing}. I showed the first one in File Explorer."

    def r_make_folder(self, m, t):
        q = re.sub(r"\b(?:on|in) (?:the |my )?desktop\b", "", m.group("q"), flags=re.I).strip()
        where = actions.HOME / "Desktop" if re.search(r"desktop", t, re.I) else None
        p = actions.make_folder(q, where)
        actions.reveal(p) if False else None
        return f"I created the folder {p.name} in {p.parent.name}."

    def r_rename(self, m, t):
        hits = actions.find_files(m.group("a")) or actions.find_files(m.group("a"), folders=True)
        if not hits:
            return f"I could not find {m.group('a')}."
        new = actions.rename(hits[0], m.group("b"))
        return f"Done. I renamed it to {new.name}."

    def r_move(self, m, t):
        hits = actions.find_files(m.group("a")) or actions.find_files(m.group("a"), folders=True)
        if not hits:
            return f"I could not find {m.group('a')}."
        dest = actions.special_folder(m.group("b"))
        if not dest:
            f = actions.find_files(m.group("b"), limit=1, folders=True)
            dest = f[0] if f else None
        if not dest:
            return f"I could not find the folder {m.group('b')}."
        new = actions.move(hits[0], dest)
        return f"Done. I moved {new.name} to {dest.name}."

    def r_delete(self, m, t):
        q = m.group("q").strip(" .")
        if re.search(r"\b(history|notes|memory|reminders?)\b", q, re.I):
            return self.r_delete_own(q)
        hits = actions.find_files(q, limit=1) or actions.find_files(q, limit=1, folders=True)
        if not hits:
            return f"I could not find {q}, so I deleted nothing."
        target = hits[0]
        def do():
            actions.to_trash(target)
            return f"Done. I moved {target.name} to the Recycle Bin, so you can still get it back."
        return self.confirm(f"I found {target.name} in {target.parent.name}. Do you want me to delete it? It will go to the Recycle Bin.", do)

    def r_delete_own(self, q):
        if "history" in q.lower():
            def do():
                self.mem.clear_history()
                return "Done. I cleared your history."
            return self.confirm("Do you want me to clear everything in your history?", do)
        return "I will not delete that without you choosing it in the app. You can say: forget, and then what to forget."

    def _locate(self, q):
        hits = actions.find_files(q, limit=1)
        return hits[0] if hits else None

    def r_read(self, m, t):
        q = m.group("q").strip(" .")
        if q.lower() in ("the news", "news", "weather"):
            return None
        p = self._locate(q)
        if not p:
            return f"I could not find {q}. Please tell me more of the name."
        if reader.is_image(p):
            if not self.llm.available():
                return NEEDS_KEY
            def do():
                self.step("Reading the picture...")
                mt, data = reader.image_bytes(p)
                return self.llm.ask("Read out all the text you can see in this image exactly. If there is no text, describe the image briefly.", image=(mt, data), search=False, long=True)
            return self.confirm(f"To read the picture {p.name} I must send it to my thinking service on the internet. Is that okay?", do)
        self.step(f"Reading {p.name}...")
        text = reader.read_text(p)
        if not text.strip():
            return "That file has no text I can read. If it is a scanned page, ask me to read it as a picture."
        self.read_queue = reader.chunks(text)
        return f"Reading {p.name}. " + self._next_chunk()

    def _next_chunk(self):
        if not self.read_queue:
            return "That is the end."
        c = self.read_queue.pop(0)
        return c + (" ... Say continue to hear more." if self.read_queue else " That is the end.")

    def r_continue_read(self, m, t):
        return self._next_chunk() if self.read_queue else "There is nothing more to read right now."

    def r_summarize(self, m, t):
        key = self.need_llm()
        if key:
            return key
        q = m.group("q").strip(" .")
        p = self._locate(q)
        if not p:
            return f"I could not find {q}."
        def do():
            self.step(f"Summarising {p.name}...")
            if reader.is_image(p):
                mt, data = reader.image_bytes(p)
                return self.llm.ask("Summarise this image in a few clear sentences.", image=(mt, data), search=False)
            text = reader.read_text(p)[:60000]
            return self.llm.ask("Summarise this document in a few clear, simple sentences for someone who will hear it spoken:\n\n" + text, search=False)
        return self.confirm(f"To summarise {p.name} I must send its text to my thinking service on the internet. Is that okay?", do)

    # ------------------------------------------------------------------ language
    def r_translate(self, m, t):
        text = m.group("t").strip(" \"'.")
        lang = (m.group("l") or "").lower()
        if lang not in LANGS:
            text = (text + " " + lang).strip() if lang else text
            lang = "swahili"
        if not text:
            return "What would you like me to translate?"
        if self.llm.available():
            return self.llm.ask(f"Translate into {lang.title()}: \"{text}\". Reply with the translation only.", search=False)
        try:
            from deep_translator import GoogleTranslator
            return GoogleTranslator(source="auto", target=LANGS[lang]).translate(text)
        except Exception:
            return "I need the internet to translate. Please check your connection."

    def r_grammar(self, m, t):
        text = (m.group("t") or "").strip()
        if not text:
            return "Please say or type the sentence after the words: check my grammar."
        key = self.need_llm()
        if key:
            return key
        return self.llm.ask(f"Correct the spelling and grammar of this text and briefly say what you changed:\n\n{text}", search=False)

    # ------------------------------------------------------------------ info
    def r_weather(self, m, t):
        city = re.search(r"\b(?:in|for|at)\s+([A-Za-z][A-Za-z .'-]{2,30}?)(?:\s+(?:today|now|tomorrow|please))?[\s?.!]*$", t, re.I)
        place = city.group(1) if city else self.cfg.get("city")
        self.step("Checking the weather...")
        out = actions.weather(place)
        return out

    def r_history(self, m, t):
        rows = [x for x in self.mem.history(40) if x[1] == "user"][-6:]
        if not rows:
            return "Your history is empty."
        return "You recently asked: " + "; ".join(r[2] for r in rows) + ". You can see everything in the History tab."

    def r_about(self, m, t):
        return ("I am Phoebe, your helper on this laptop. I can open apps and websites, write letters and documents, set reminders, "
                "take notes, find and manage files, read and summarise documents, translate to Swahili, check the weather and news, "
                "and fix problems like a slow laptop or Wi-Fi. Just call my name and tell me what you need.")

    # ------------------------------------------------------------------ laptop doctor
    def r_health(self, m, t):
        report, issues = fixer.health(self.step)
        tail = ""
        if "temp" in issues:
            return self._offer_cleanup(report)
        if "net" in issues:
            tail = " Say fix my Wi-Fi and I will repair the connection."
        return report + tail

    def _offer_cleanup(self, report):
        def do():
            self.step("Cleaning old temporary files...")
            mb = fixer.clean_temp()
            return f"All done. I cleaned {mb:.0f} megabytes of old temporary files. Your laptop should feel lighter."
        return self.confirm(report + " Shall I clean the old temporary files now? They are safe to remove.", do)

    def r_slow(self, m, t):
        if re.search(r"\b(wi-?fi|internet|network)\b", t, re.I):
            return self.r_wifi(m, t)
        report, issues = fixer.health(self.step)
        extra = ""
        if "memory" in issues or "cpu" in issues:
            extra = " Closing some of the big apps above will help. I can close one if you tell me its name."
        if "temp" in issues:
            return self._offer_cleanup(report + extra)
        return report + extra

    def r_wifi(self, m, t):
        self.step("Checking your Wi-Fi...")
        report, broken = fixer.fix_wifi(self.step)
        if broken and fixer.IS_WIN:
            def do():
                ok = fixer.reset_network_admin()
                return ("Windows will ask for permission. Please click Yes, wait for it to finish, then restart your laptop."
                        if ok else "I could not start the repair. Please right-click Phoebe and choose Run as administrator.")
            return self.confirm(report + " I can do a deeper network reset. It needs administrator permission and a restart. Do you want that?", do)
        return report

    def r_app_broken(self, m, t):
        app = re.sub(r"^(?:my|the|please|why is|why does|why|microsoft)\s+", "", m.group("app").strip(), flags=re.I).strip()
        app = re.sub(r"^(?:my|the)\s+", "", app, flags=re.I)
        hung = fixer.hung_apps()
        running = fixer.is_running(app)
        if hung and (not running or any(h in hung for h in running)):
            names = ", ".join(hung[:3])
            def do():
                for h in hung:
                    fixer.close_app(h)
                return "I closed the stuck app. You can open it again now. If it keeps freezing, restart the laptop."
            return self.confirm(f"{names} is not responding. Unsaved work in it will be lost. Shall I close it?", do)
        if running:
            return f"{app} is running and not frozen. Please wait a moment, or tell me and I will close and reopen it."
        res = actions.open_target(app)
        if res:
            return f"I tried opening it for you. {res} If nothing appears, restart the laptop, or reinstall the app from Settings, Apps."
        return (f"I could not find an app called {app}. If it was installed before, open Settings, Apps, Installed apps, "
                "and choose Repair or Reinstall.")

    # ------------------------------------------------------------------ web & apps
    def r_open(self, m, t):
        target = m.group("t").strip()
        extra = re.search(r"^(.+?)\s+and\s+(?:search|look)(?: for)?\s+(.+)$", target, re.I)
        if extra:
            site, q = extra.group(1), extra.group(2)
            r = actions.search_on(site, q)
            if r:
                return r
            actions.open_target(site)
            return f"Opened {site}. I could not search there directly, so I searched Google for {q}." if (actions.google(q) or True) else None
        if re.match(r"^(?:a |the )?(?:new )?(?:word|document)", target, re.I) and re.search(r"\b(new|blank)\b", target, re.I):
            return None
        r = actions.open_target(target)
        if r:
            return r
        if re.match(r"^(file|folder|document)\b", target, re.I):
            return None
        # maybe a file on the laptop
        p = self._locate(target)
        if p:
            actions.open_path(p)
            return f"Opening {p.name}."
        actions.google(target)
        return f"I could not find an app called {target}, so I searched Google for it instead."

    def r_search_site(self, m, t):
        return actions.search_on(m.group("s"), m.group("q"))

    def r_search(self, m, t):
        q = m.group("q").strip(" .?")
        self.step(f"Searching Google for {q}...")
        actions.google(q)
        if self.llm.available():
            return self.ask(q)
        ans = actions.quick_answer(q)
        return ans or f"I opened Google results for {q}. Add my thinking key in Settings and I can read you the answer myself."
