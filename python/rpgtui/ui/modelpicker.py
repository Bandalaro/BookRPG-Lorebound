"""Settings > Local models (low-end-phase-CDE.md section D): the curated catalogue for this machine and campaign rating,
download (hf.co pull -> direct GGUF -> library tag) with a progress bar, then the model + Ollama URL fill Settings.
Twin: the rust Settings "Local models" row (screens.rs). Logic: ollamactl.py."""
from __future__ import annotations

from textual import work
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Button, Input, Label, ProgressBar, Select, Static

from ..core import engine_native, hw
from ..ai import ollamactl

LOCAL_URL = "http://127.0.0.1:11434/v1"


def label(r: dict) -> str:
    est = f"~{r['est'][0]:g}s / {r['est'][1]:g}s{' measured' if r['measured'] else ''}" if r["est"] else "no estimate"
    size = f"{r['quant']} {r['size_gb']:g} GB" if r["quant"] else "too big"
    return f"{'★ ' if r['default'] else ''}{r['name']} · {size} · {est} · {r['fit']} · {r['spdx']}"


def rating_of(app) -> str:
    """The open campaign's content_rating (no campaign = standard: uncensored entries stay hidden)."""
    g = getattr(app, "game_dir", None)
    try:
        return engine_native.campaign_rating(g) or "standard" if g else "standard"
    except Exception:  # noqa: BLE001
        return "standard"


class ModelPicker(Vertical):
    DEFAULT_CSS = """
    ModelPicker { height: auto; }
    ModelPicker #mp-info { color: $text-muted; height: auto; }
    ModelPicker Button { width: auto; }
    """

    def __init__(self, **kw):
        super().__init__(**kw)
        self.rows: list = []

    def compose(self) -> ComposeResult:
        yield Label("Local models  (curated, open licences; downloaded into Ollama)", classes="label")
        yield Select([], prompt="reading this machine…", id="mp-select")
        yield Static("", id="mp-info")
        yield Button("⬇ Download + use", id="mp-get", disabled=True)
        yield ProgressBar(total=100, show_eta=False, id="mp-bar")

    def on_mount(self) -> None:
        self.query_one("#mp-bar").display = False
        self._load(rating_of(self.app))

    @work(thread=True, exclusive=True, group="mp-load")
    def _load(self, rating: str) -> None:
        h = hw.load()
        if not h.get("tier"):   # not calibrated yet: read the hardware now
            d = hw.detect()
            h = {**d, "tier": hw.tier(d)}
        self.rows = ollamactl.rows(rating, h)
        self.app.call_from_thread(self._fill, h.get("tier") or "?")

    def _fill(self, tier: str) -> None:
        s = self.query_one("#mp-select", Select)
        s.set_options([(label(r), r["id"]) for r in self.rows])
        s.prompt = f"pick a model for tier {tier}"
        best = next((r["id"] for r in self.rows if r["default"] and r["quant"]), None)
        if best:
            s.value = best

    def on_select_changed(self, e: Select.Changed) -> None:
        if e.select.id != "mp-select":
            return
        e.stop()
        r = next((r for r in self.rows if r["id"] == e.value), None)
        self.query_one("#mp-get", Button).disabled = not (r and r["quant"])
        self.query_one("#mp-info", Static).update(
            f"+ {' · '.join(r['pros'])}\n- {' · '.join(r['cons'])}" if r else "")

    def on_button_pressed(self, e: Button.Pressed) -> None:
        if e.button.id != "mp-get":
            return
        e.stop()
        r = next((r for r in self.rows if r["id"] == self.query_one("#mp-select", Select).value), None)
        if r and r["quant"]:
            e.button.disabled = True
            self.query_one("#mp-bar").display = True
            self._get(r["id"], r["quant"])

    @work(thread=True, exclusive=True, group="mp-get")
    def _get(self, mid: str, q: str) -> None:
        bar = self.query_one("#mp-bar", ProgressBar)
        info = self.query_one("#mp-info", Static)
        say = lambda t: self.app.call_from_thread(info.update, t)  # noqa: E731
        prog = lambda done, total: self.app.call_from_thread(bar.update, total=total, progress=done)  # noqa: E731
        try:
            name = ollamactl.get_model(mid, q, progress=prog, log=say)
        except Exception as ex:  # noqa: BLE001
            say(f"download failed: {ex}")
            self.app.call_from_thread(setattr, self.query_one("#mp-get", Button), "disabled", False)
            return
        self.app.call_from_thread(self._use, name)

    def _use(self, name: str) -> None:
        scr = self.screen
        scr.query_one("#model", Input).value = name
        url = scr.query_one("#base_url", Input)
        if not url.value.strip():
            url.value = LOCAL_URL
        self.query_one("#mp-info", Static).update(f"ready: {name} (ctrl+s saves Settings)")
        self.query_one("#mp-get", Button).disabled = False
