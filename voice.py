"""Voice: a soft female speaking voice and a wake-word listener."""
import hashlib
import logging
import os
import queue
import re
import tempfile
import threading
import time

from config import BASE

log = logging.getLogger("phoebe")
CACHE = BASE / "tts_cache"
CACHE.mkdir(parents=True, exist_ok=True)

ACK = "Yes, how can I help you today?"


def _clean(text):
    text = re.sub(r"[*_#`>]+", "", text)
    text = re.sub(r"https?://\S+", "link", text)
    return re.sub(r"\s+", " ", text).strip()


class Speaker:
    """Speaks out loud. Natural neural voice when online (cached), Windows female voice offline."""

    def __init__(self, cfg, on_state=None):
        self.cfg = cfg
        self.on_state = on_state or (lambda s: None)
        self.q = queue.Queue()
        self.speaking = False
        self._stop = threading.Event()
        self._sapi = None
        threading.Thread(target=self._run, daemon=True).start()

    def say(self, text):
        if self.cfg.get("voice_enabled") and text:
            self.q.put(text)

    def wait(self):
        self.q.join()
        time.sleep(0.25)  # let the room go quiet so she does not hear herself

    def stop(self):
        self._stop.set()
        try:
            while True:
                self.q.get_nowait()
                self.q.task_done()
        except queue.Empty:
            pass
        try:
            if self._sapi:
                self._sapi.stop()
        except Exception:
            pass

    def _run(self):
        while True:
            text = self.q.get()
            try:
                self._stop.clear()
                self.speaking = True
                self.on_state(True)
                self._speak(_clean(text)[:1500])
            except Exception as e:
                log.warning("speech failed: %s", e)
            finally:
                self.speaking = False
                self.on_state(False)
                self.q.task_done()

    def _speak(self, text):
        if not text:
            return
        if not self.cfg.get("offline") or self._cached(text):
            if self._speak_neural(text):
                return
        self._speak_sapi(text)

    # --- natural voice (edge-tts), cached so repeats and the greeting are instant
    def _cached(self, text):
        return (CACHE / (hashlib.sha1((self.cfg.get("edge_voice") + text).encode()).hexdigest() + ".mp3")).exists()

    def _speak_neural(self, text):
        try:
            import pygame
            path = CACHE / (hashlib.sha1((self.cfg.get("edge_voice") + text).encode()).hexdigest() + ".mp3")
            if not path.exists():
                import asyncio
                import edge_tts
                tmp = str(path) + ".part"
                asyncio.run(edge_tts.Communicate(text, self.cfg.get("edge_voice")).save(tmp))
                os.replace(tmp, path)
            if self._stop.is_set():
                return True
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy() and not self._stop.is_set():
                time.sleep(0.04)
            pygame.mixer.music.stop()
            try:
                pygame.mixer.music.unload()
            except Exception:
                pass
            return True
        except Exception as e:
            log.info("neural voice unavailable (%s); using Windows voice", e)
            return False

    # --- offline Windows voice
    def _speak_sapi(self, text):
        import pyttsx3
        eng = pyttsx3.init()
        self._sapi = eng
        try:
            chosen = None
            for v in eng.getProperty("voices"):
                n = (v.name or "").lower()
                if any(k in n for k in ("zira", "aria", "jenny", "hazel", "susan", "female", "eva")):
                    chosen = v.id
                    break
            if chosen:
                eng.setProperty("voice", chosen)
            eng.setProperty("rate", int(self.cfg.get("sapi_rate")))
            eng.say(text)
            eng.runAndWait()
        finally:
            self._sapi = None

    def warm_up(self):
        """Pre-build the greeting so 'Yes, how can I help you today?' is instant."""
        if not self.cfg.get("offline") and not self._cached(ACK):
            try:
                self._speak_neural_cache_only(ACK)
            except Exception:
                pass

    def _speak_neural_cache_only(self, text):
        import asyncio
        import edge_tts
        path = CACHE / (hashlib.sha1((self.cfg.get("edge_voice") + text).encode()).hexdigest() + ".mp3")
        asyncio.run(edge_tts.Communicate(text, self.cfg.get("edge_voice")).save(str(path)))


WAKE = re.compile(r"\b(phoebe|phoebi|phoebee|phebe|pheobe|feebee|feebie|fibi|fiby|phoeby|pheebee|febe)\b[,.!?\s]*", re.I)


def split_wake(text):
    """Return None if no wake word, else the words said after it."""
    m = WAKE.search(text or "")
    if not m:
        return None
    return text[m.end():].strip()


class Listener(threading.Thread):
    """Listens in the background for 'Phoebe'. Mute/privacy stops the microphone completely."""

    def __init__(self, cfg, speaker, on_command, on_status):
        super().__init__(daemon=True)
        self.cfg, self.speaker, self.on_command, self.on_status = cfg, speaker, on_command, on_status
        self.muted = not cfg.get("wake_enabled")
        self.force = threading.Event()
        self.quit = False
        self.r = None
        self._warned = False

    def mute(self, value):
        self.muted = bool(value)

    def talk_now(self):
        self.force.set()

    def run(self):
        try:
            import speech_recognition as sr
        except Exception as e:
            self.on_status(f"Voice input unavailable: {e}")
            return
        self.sr = sr
        self.r = sr.Recognizer()
        self.r.dynamic_energy_threshold = True
        self.r.pause_threshold = 0.7
        while not self.quit:
            if self.muted and not self.force.is_set():
                time.sleep(0.2)
                continue
            try:
                with sr.Microphone() as src:
                    self.r.adjust_for_ambient_noise(src, 0.4)
                    self.on_status("idle")
                    while not self.quit and (not self.muted or self.force.is_set()):
                        self._step(src)
            except Exception as e:
                self.on_status(f"I cannot use the microphone: {e}")
                time.sleep(4)

    def _recognize(self, audio):
        sr = self.sr
        if not self.cfg.get("offline"):
            try:
                return self.r.recognize_google(audio, language=self.cfg.get("stt_lang"))
            except sr.UnknownValueError:
                return ""
            except sr.RequestError:
                pass
        try:  # optional offline engine: pip install vosk and put a model in %APPDATA%\Phoebe\vosk-model
            if not hasattr(self.r, "vosk_model"):
                from vosk import Model
                self.r.vosk_model = Model(str(BASE / "vosk-model"))
            import json
            return json.loads(self.r.recognize_vosk(audio)).get("text", "")
        except Exception:
            if not self._warned:
                self._warned = True
                self.on_status("No internet for voice recognition. Please type, or add the offline voice model.")
            return ""

    def _step(self, src):
        sr = self.sr
        if self.force.is_set():
            self.force.clear()
            self._converse(src, "")
            return
        try:
            audio = self.r.listen(src, timeout=1, phrase_time_limit=5)
        except sr.WaitTimeoutError:
            return
        heard = self._recognize(audio)
        rest = split_wake(heard)
        if rest is None:
            return
        self._converse(src, rest)

    def _converse(self, src, rest):
        sr = self.sr
        if len(rest.split()) >= 2:
            text = rest  # "Phoebe open YouTube" in one breath
        else:
            self.on_status("listening")
            self.speaker.say(ACK)
            self.speaker.wait()
            try:
                audio = self.r.listen(src, timeout=8, phrase_time_limit=25)
                text = self._recognize(audio)
            except sr.WaitTimeoutError:
                text = ""
            if not text:
                self.on_status("idle")
                return
        self.on_status("thinking")
        self.on_command(text)  # runs the command and speaks the answer
        self.speaker.wait()
        self.on_status("idle")
