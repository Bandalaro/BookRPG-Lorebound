"""--fake: a local OpenAI-compatible SSE server playing gui/ui/fake_gm.json, so a turn runs through the REAL engine
with no AI call. The app arms one reply per player turn (a new game's opening turn: "new_game"; a New Game dice:
"dice"[field]); any other request gets an empty reply. A request without "stream": true (the Python dice call) gets
one chat.completion JSON. GET (the Ollama probe) gets 404. A move with [fake:<name>] in it swaps its reply (SWITCH):
fail = HTTP 400 (a failed turn), slow = streamed at SLOW s a chunk (an Esc lands in it), else "switches"[name].
Twin: gui/rust/src/fake.rs."""
import json
import re
import socket
import threading
import time
from collections import deque

from . import ui_bytes

SCRIPT = json.loads(ui_bytes("fake_gm.json"))
SWITCH = re.compile(r"\[fake:(\w+)\]")
SLOW = 0.3
# a pack start's brief (rpgtui screens.brief_text, PACK_BUILT): code already claimed the pack's folder
PACK = re.compile(r"^Game folder: games/([^/\s]+)/ \(already created and claimed", re.M)
HERO_ROWS = ("character_id", "hero_age", "resources", "equipped", "dp", "tracks", "conditions", "last_event",
             "open_decision")


def pack_reply(slug: str) -> str:
    """A pack start: "new_game"'s prose + only the hero, as PACK_BUILT asks (CHARACTER.md + STATE.md's hero rows, in
    the claimed folder); its other world files would be refused, so no campaign would open. Twin: fake.rs."""
    prose, save = SCRIPT["new_game"].split("@@SAVE", 1)
    sheet = save[save.index("@@FILE the-ember-road/CHARACTER.md"):save.index("@@FILE the-ember-road/STATE.md")]
    state = save[save.index("@@FILE the-ember-road/STATE.md"):]
    rows = [ln for ln in state.splitlines() if ln.split("|")[1:2] and ln.split("|")[1].strip() in HERO_ROWS]
    return (prose + "@@SAVE\n" + sheet.replace("the-ember-road/", slug + "/") + f"@@ROW {slug}/STATE.md\n"
            + "| field | value |\n|---|---|\n" + "\n".join(rows) + "\n@@END\n")


def chunk(content: str | None, finish: str | None = None) -> str:
    delta = {} if content is None else {"content": content}
    body = {"id": "fake", "object": "chat.completion.chunk", "created": 0, "model": "fake-gm",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    return f"data: {json.dumps(body, separators=(',', ':'))}\n\n"


class FakeGM:
    def __init__(self):
        self.armed: deque[tuple[str, str]] = deque()   # (reply, "" | "fail" | "slow")
        self.turn = 0
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}/v1"
        threading.Thread(target=self._serve, daemon=True).start()

    def arm(self, said: str = "") -> None:
        """The next model call gets the next scripted reply (call once per player turn); `said` = the move (SWITCH)."""
        r = SCRIPT["replies"]
        text, mode, m = r[self.turn % len(r)], "", SWITCH.search(said)
        self.turn += 1
        if m and m[1] in ("fail", "slow"):
            mode = m[1]
        elif m:
            text = SCRIPT["switches"].get(m[1], text)
        self.armed.append((text, mode))

    def arm_new(self, brief: str = "") -> None:
        """A new game's opening turn: the reply that writes the campaign (an app-mode @@SAVE block); a pack start's
        brief gets the hero only (pack_reply)."""
        m = PACK.search(brief)
        self.armed.append((pack_reply(m[1]) if m else SCRIPT["new_game"], ""))

    def arm_dice(self, field: str) -> None:
        self.armed.append((SCRIPT["dice"].get(field, ""), ""))

    def _serve(self) -> None:
        while True:
            c, _ = self.sock.accept()
            threading.Thread(target=self._one, args=(c,), daemon=True).start()

    def _one(self, c: socket.socket) -> None:
        with c:
            req = b""
            while b"\r\n\r\n" not in req:
                part = c.recv(65536)
                if not part:
                    return
                req += part
            head, body = req.split(b"\r\n\r\n", 1)
            n = next((int(ln.split(b":", 1)[1]) for ln in head.split(b"\r\n") if ln.lower().startswith(b"content-length:")), 0)
            while len(body) < n:
                part = c.recv(65536)
                if not part:
                    break
                body += part
            if not head.startswith(b"POST"):
                c.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                return
            text, mode = self.armed.popleft() if self.armed else ("", "")
            if mode == "fail":
                out = json.dumps({"error": {"message": "fake: a failed turn ([fake:fail])",
                                            "type": "invalid_request_error"}}).encode()
                c.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Type: application/json\r\nContent-Length: %d\r\n"
                          b"Connection: close\r\n\r\n" % len(out) + out)
                return
            try:
                stream = json.loads(body[:n] or b"{}").get("stream") is True
            except ValueError:
                stream = True
            if not stream:
                out = json.dumps({"id": "fake", "object": "chat.completion", "created": 0, "model": "fake-gm",
                                  "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                               "finish_reason": "stop"}],
                                  "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}},
                                 separators=(",", ":")).encode()
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n"
                          b"Connection: close\r\n\r\n" % len(out) + out)
                return
            step, delay = SCRIPT["chunk"], SLOW if mode == "slow" else SCRIPT["delay_ms"] / 1000
            try:
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n")
                for i in range(0, len(text), step):
                    c.sendall(chunk(text[i:i + step]).encode())
                    time.sleep(delay)
                c.sendall((chunk(None, "stop") + "data: [DONE]\n\n").encode())
            except OSError:   # the app closed the stream (Esc cancelled the turn)
                pass


def configure(cfg, url: str) -> None:
    """Point a loaded Config at the fake server (in memory only; config.json is never written)."""
    cfg.provider, cfg.base_url, cfg.model, cfg.openai_api_key = "openai", url, "fake-gm", "fake"
    cfg.turn_mode, cfg.guard_classifier = "tools", ""
