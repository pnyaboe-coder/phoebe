"""The 'thinking' part: talks to Claude when an API key is set."""
import base64
import logging

log = logging.getLogger("phoebe")

SYSTEM = """You are Phoebe, a warm, soft-spoken, very capable female voice assistant living on the user's Windows laptop.

Personality: respectful, kind, patient, humble. You never insult, shout, mock, or laugh at anyone. You talk like a helpful friend.
Language: the user may not speak perfect English. Work out what they mean kindly and without correcting them unless asked.
Accuracy: never guess. If you are not sure, say so plainly and use web search to find a correct, up-to-date answer. Do not invent facts, links, or file contents.
Style: your answers are spoken aloud, so reply in short, natural sentences (usually 1-3) with no markdown, no bullet symbols and no emojis, unless the user asks you to write a document, letter, essay, code or similar; then write it fully.
Help with school, business and coding when asked. Respect privacy: never ask for passwords or bank details."""


class LLM:
    def __init__(self, cfg):
        self.cfg = cfg
        self._client = None
        self._key = None

    def available(self):
        return bool(self.cfg.get("api_key")) and not self.cfg.get("offline")

    def _get(self):
        key = self.cfg.get("api_key")
        if self._client is None or key != self._key:
            import anthropic
            self._client = anthropic.Anthropic(api_key=key, timeout=45)
            self._key = key
        return self._client

    def ask(self, prompt, facts=None, history=None, long=False, search=True, image=None, system_extra=""):
        system = SYSTEM
        if self.cfg.get("user_name"):
            system += f"\nThe user's name is {self.cfg.get('user_name')}."
        if facts:
            system += "\nThings the user told you to remember:\n- " + "\n- ".join(facts[-40:])
        if system_extra:
            system += "\n" + system_extra

        messages = []
        for role, text in (history or []):
            r = "user" if role == "user" else "assistant"
            if messages and messages[-1]["role"] == r:
                messages[-1]["content"] += "\n" + text
            else:
                messages.append({"role": r, "content": text})
        # the current prompt is already the last 'user' entry of history; replace it with full prompt
        if messages and messages[-1]["role"] == "user":
            messages.pop()
        content = prompt
        if image:
            media, data = image
            content = [
                {"type": "image", "source": {"type": "base64", "media_type": media, "data": base64.b64encode(data).decode()}},
                {"type": "text", "text": prompt},
            ]
        messages.append({"role": "user", "content": content})
        while messages and messages[0]["role"] != "user":
            messages.pop(0)

        kwargs = dict(model=self.cfg.get("model"), max_tokens=3500 if long else 450, system=system, messages=messages)
        client = self._get()
        try:
            if search and not image:
                resp = client.messages.create(
                    tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}], **kwargs
                )
            else:
                resp = client.messages.create(**kwargs)
        except Exception as e:
            if search:  # retry without the web tool
                log.warning("search tool failed (%s); retrying plain", e)
                resp = client.messages.create(**kwargs)
            else:
                raise
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
        return text or "I'm sorry, I could not find a good answer. Could you say it another way?"
