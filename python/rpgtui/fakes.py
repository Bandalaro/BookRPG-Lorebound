"""Tiny fakes for the in-module self-checks and benches (kept after the test_*.py cleanup, 2026-11-30)."""
from types import SimpleNamespace as NS


class FakeStream:
    """A model stream that replays scripted text chunks + tool calls."""
    def __init__(self, chunks, tools, stop=None):
        self.text_stream, self._tools, self._stop = chunks, tools, stop

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        blocks = [NS(type="tool_use", id=f"t{i}", name=n, input=a) for i, (n, a) in enumerate(self._tools)]
        return NS(content=[NS(type="text", text="".join(self.text_stream))] + blocks, stop_reason=self._stop)


def shown(events) -> str:
    """What the player saw from a list of (kind, text) stream events."""
    buf, mark = "", 0
    for k, t in events:
        if k == "mark":
            mark = len(buf)
        elif k == "discard":
            buf = buf[:mark]
        elif k == "delta":
            buf += t
    return buf
