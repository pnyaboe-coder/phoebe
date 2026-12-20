"""Settings and paths for Phoebe."""
import json
import os
from pathlib import Path

APP_NAME = "Phoebe"
BASE = Path(os.environ.get("APPDATA") or (Path.home() / ".config")) / APP_NAME
DOCS = Path.home() / "Documents" / APP_NAME
for _p in (BASE, DOCS):
    _p.mkdir(parents=True, exist_ok=True)

DEFAULTS = {
    "api_key": "",                 # Anthropic API key (needed for smart answers, writing, translation)
    "model": "claude-sonnet-5-5",
    "user_name": "",
    "city": "",
    "voice_enabled": True,
    "edge_voice": "en-US-JennyNeural",   # soft, natural female voice (needs internet, cached afterwards)
    "sapi_rate": 175,                    # offline Windows voice speed
    "stt_lang": "en-US",                 # speech recognition language, e.g. en-KE, sw-KE
    "wake_enabled": True,
    "offline": False,                    # True = never contact the internet
    "autostart": False,
    "first_run": True,
}


class Config:
    def __init__(self):
        self.path = BASE / "settings.json"
        self.data = dict(DEFAULTS)
        try:
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except Exception:
            pass

    def get(self, key):
        if key == "api_key" and not self.data.get("api_key"):
            return os.environ.get("ANTHROPIC_API_KEY", "")
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def update(self, values):
        self.data.update(values)
        self.save()

    def save(self):
        try:
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        except Exception:
            pass
