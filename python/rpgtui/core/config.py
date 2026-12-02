"""Config: BYOK (Anthropic) or AWS Bedrock.

Secrets resolve in this order (first non-empty wins):
  1. ~/.rpgtui/config.json   (written by the Settings screen)
  2. a .env file in the project root        <- for people who prefer a file
  3. ordinary process environment variables
"""
from __future__ import annotations
import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path

HOME = Path.home() / ".rpgtui"
CONFIG_PATH = HOME / "config.json"
DEFAULT_GAMES = HOME / "games"
DOTENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"


def _load_dotenv(path: Path = DOTENV_PATH) -> None:
    """Minimal KEY=VALUE loader; does not override already-set env vars."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip()
        if val[:1] in ("'", '"'):
            val = val.strip('"').strip("'")
        else:  # unquoted: drop an inline "  # comment"
            val = val.split(" #")[0].split("\t#")[0].strip()
        if key and key not in os.environ:
            os.environ[key] = val

DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-5"
# Bedrock uses inference-profile ids, e.g. us.anthropic.claude-...; user fills this in.
DEFAULT_BEDROCK_MODEL = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"

# OpenAI-compatible base URLs — covers OpenAI, Gemini, Mistral, Qwen, Kimi, etc.
OPENAI_PRESETS = {
    "OpenAI": "https://api.openai.com/v1",
    "Google Gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "Mistral": "https://api.mistral.ai/v1",
    "Qwen (DashScope)": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "Kimi / Moonshot": "https://api.moonshot.ai/v1",
    "DeepSeek": "https://api.deepseek.com/v1",
    "Groq": "https://api.groq.com/openai/v1",
    "OpenRouter": "https://openrouter.ai/api/v1",
    "Local (Ollama, under development)": "http://localhost:11434/v1",
}


# ---- API keys at rest: Windows DPAPI (per-user; another account or PC can't decrypt) ----
SECRET_FIELDS = ("anthropic_api_key", "aws_access_key_id", "aws_secret_access_key", "openai_api_key")
_TAG = "dpapi:"
_ENTROPY = b"lorebound-config-v1"   # same in rust/src/core/config.rs


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(b: bytes):
        buf = ctypes.create_string_buffer(b, len(b))
        return Blob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    (inp, _k1), (ent, _k2), out = blob(data), blob(_ENTROPY), Blob()
    crypt = ctypes.windll.crypt32
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    if not fn(ctypes.byref(inp), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out)):  # UI_FORBIDDEN
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def seal_secret(v: str) -> str:
    """Plain -> 'dpapi:<b64>' on Windows. ponytail: other OSes keep plaintext in ~/.rpgtui
    (add Keychain/libsecret if the apps ship there)."""
    import base64
    if not v or v.startswith(_TAG) or os.name != "nt":
        return v
    return _TAG + base64.b64encode(_dpapi(v.encode("utf-8"), True)).decode("ascii")


def open_secret(v: str) -> str:
    """'dpapi:<b64>' -> plain. Unreadable (other user / PC) -> '' so Settings asks again."""
    import base64
    if not v.startswith(_TAG):
        return v      # legacy plaintext: re-sealed on the next save
    try:
        return _dpapi(base64.b64decode(v[len(_TAG):]), False).decode("utf-8")
    except Exception:
        return ""


@dataclass
class Config:
    provider: str = "anthropic"          # "anthropic" | "bedrock" | "openai"
    model: str = ""                      # resolved to a provider default if left blank
    anthropic_api_key: str = ""
    aws_region: str = "us-east-1"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    base_url: str = ""                   # OpenAI-compatible endpoint
    openai_api_key: str = ""
    games_dir: str = str(DEFAULT_GAMES)
    max_tokens: int = 8000
    pixels: str = "auto"                # pixel art: auto | halfblock | sixel (game-ui-v2 §5)
    pixel_detail: str = ""              # lpc-art.md HD pass: native | hd2 | hd4 (blank = env RPGTUI_PIXEL_DETAIL, else native)
    mouse: str = "on"                   # on | off: clicks + wheel (mouse-support.md); off = keyboard only
    mouse_sprite: str = "on"            # on | off: the pixel hand drawn under the pointer
    # engine steps (compaction-and-memory.md v2-B); blank = on, env RPGTUI_COMPACT / RPGTUI_MEMORY fills a blank
    compact: str = ""                   # on | off: compaction of old turns after every send
    memory: str = ""                    # on | off: the save's MEMORY block before a play turn
    # app-driven-turns.md: "app" (blank = default: rules + save files pre-loaded, save block) | "tools" (classic)
    # | "pipeline" (stage 4: hidden PLAN, app dice, shown NARRATE, background BOOKKEEP)
    turn_mode: str = ""                  # Config.load: NEW_TURN_MODE for a new config.json
    # agent-crew.md 2.5: crew size for turn_mode "crew": small | medium | full (blank = full)
    crew: str = ""
    # agent-crew.md: scene length for the crew Scene Writer / pipeline NARRATE: standard | short | long (blank = standard)
    scene_length: str = ""
    # token-cuts.md cut 11: a cheaper / faster model id for the structured (JSON) roles on API providers: the Director,
    # the NPC agents, the idle wave (blank = the main model for every call; Ollama always uses the main model)
    json_model: str = ""
    # feedback-fx.md: the classic feedback FX overlay (item get, rank up, quest done, ...): on | off (blank = on)
    feedback_fx: str = ""
    # app-driven-turns.md stage 3: context sent to a native Ollama server; 0 = default (data/ollama.json num_ctx)
    ollama_num_ctx: int = 0
    # low-end-phase-AB.md: a local-model preset (cpu8 | cpu16 | g4 | g8, data/lowend.json); blank = today's behaviour
    local_profile: str = ""
    # low-end-phase-CDE.md §C: "on" = local_profile follows calibration + live adaptation (hw.py); "off" = the player
    # pinned it; blank = auto while local_profile is blank
    local_profile_auto: str = ""
    # content-guard.md: an Ollama tag of a safety classifier (Qwen3Guard-Gen) the content guard asks too; blank = off
    guard_classifier: str = ""
    # world-lineage.md: the name a world pack's chapter credits this player with (a nickname, never personal data;
    # blank = lineage.json alias_default)
    player_alias: str = ""

    def is_ready(self) -> bool:
        if self.provider == "bedrock":
            return bool(self.aws_access_key_id and self.aws_secret_access_key and self.model)
        if self.provider == "openai":
            return bool(self.base_url and self.model)  # key optional (local models)
        return bool(self.anthropic_api_key and self.model)

    def save(self) -> None:
        HOME.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        for k in SECRET_FIELDS:
            data[k] = seal_secret(data[k])
        CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")

    @classmethod
    def load(cls) -> "Config":
        c = cls()
        new = not CONFIG_PATH.exists()
        if not new:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            known = set(cls.__dataclass_fields__)
            c = cls(**{k: open_secret(v) if k in SECRET_FIELDS else v for k, v in data.items() if k in known})
        _load_dotenv()
        env = os.environ.get
        # env fills only what config.json left blank
        if env("RPGTUI_PROVIDER"):
            c.provider = env("RPGTUI_PROVIDER")
        c.anthropic_api_key = c.anthropic_api_key or env("ANTHROPIC_API_KEY", "")
        c.aws_region = env("AWS_REGION") or env("AWS_DEFAULT_REGION") or c.aws_region
        c.aws_access_key_id = c.aws_access_key_id or env("AWS_ACCESS_KEY_ID", "")
        c.aws_secret_access_key = c.aws_secret_access_key or env("AWS_SECRET_ACCESS_KEY", "")
        c.base_url = c.base_url or env("OPENAI_BASE_URL", "")
        c.openai_api_key = c.openai_api_key or env("OPENAI_API_KEY", "")
        c.model = c.model or env("RPGTUI_MODEL", "")
        if not c.model and c.provider == "bedrock":
            c.model = DEFAULT_BEDROCK_MODEL
        elif not c.model and c.provider == "anthropic":
            c.model = DEFAULT_ANTHROPIC_MODEL
        # openai: no sensible default — user must name the model
        c.games_dir = env("RPGTUI_GAMES_DIR", "") or c.games_dir or str(DEFAULT_GAMES)   # the env var is set on purpose: it wins
        c.compact = c.compact or env("RPGTUI_COMPACT", "")
        c.memory = c.memory or env("RPGTUI_MEMORY", "")
        # a NEW config (no config.json yet) starts on the agent crew; a saved file keeps its choice (blank = app)
        c.turn_mode = c.turn_mode or env("RPGTUI_TURN_MODE", "") or (NEW_TURN_MODE if new else "")
        c.crew = c.crew or env("RPGTUI_CREW", "")
        c.scene_length = c.scene_length or env("RPGTUI_SCENE_LENGTH", "")
        c.json_model = c.json_model or env("RPGTUI_JSON_MODEL", "")
        c.pixel_detail = c.pixel_detail or env("RPGTUI_PIXEL_DETAIL", "")
        c.local_profile = c.local_profile or env("RPGTUI_LOCAL_PROFILE", "")
        if not c.ollama_num_ctx:
            try:
                c.ollama_num_ctx = int(env("RPGTUI_OLLAMA_NUM_CTX", "") or 0)
            except ValueError:
                c.ollama_num_ctx = 0
        return c


NEW_TURN_MODE = "crew"   # the turn engine of a NEW config (twin: rust config); a saved config.json keeps its own


def switch_on(v) -> bool:
    """on/off switch value: off/false/0 (any case) = off; anything else, blank included = on."""
    return str(v).strip().lower() not in ("off", "false", "0")


def turn_mode(cfg) -> str:
    """"tools" (classic tool loop) | "pipeline" (stage 4: plan -> dice -> narrate -> bookkeep), any case;
    anything else, blank included = "app" (app-driven)."""
    v = str(cfg.turn_mode).strip().lower()
    return v if v in ("tools", "pipeline", "crew") else "app"


def app_mode(cfg) -> bool:
    """App-driven system prompt + save block: "app", and "pipeline" (its setup turns and fallbacks run as app)."""
    return turn_mode(cfg) != "tools"


def list_bedrock_models(region: str, access_key: str, secret_key: str) -> list[str]:
    """Claude cross-region inference-profile IDs available in the account's region
    (e.g. us.anthropic.claude-sonnet-4-5-20250929-v1:0). Queried live from Bedrock
    so the IDs are real + current — no hardcoded version suffixes to go stale."""
    import boto3  # pulled in by anthropic[bedrock]
    c = boto3.client("bedrock", region_name=region or "us-east-1",
                     aws_access_key_id=access_key, aws_secret_access_key=secret_key)
    resp = c.list_inference_profiles(typeEquals="SYSTEM_DEFINED", maxResults=1000)
    wanted = ("anthropic.claude", "qwen")   # the models this game recommends on Bedrock
    ids = [p.get("inferenceProfileId", "")
           for p in resp.get("inferenceProfileSummaries", [])
           if any(k in p.get("inferenceProfileId", "").lower() for k in wanted)]
    return sorted(ids)


# Endpoint env overrides the provider SDKs honour on their own (a logger can hide behind any).
_ENDPOINT_ENVS = {"anthropic": ("ANTHROPIC_BASE_URL",),
                  "bedrock": ("ANTHROPIC_BEDROCK_BASE_URL", "AWS_ENDPOINT_URL", "AWS_ENDPOINT_URL_BEDROCK_RUNTIME")}
_OFFICIAL = {"anthropic": {"api.anthropic.com"}}


def is_custom_endpoint(cfg: "Config", environ=None) -> bool:
    """True when requests could go anywhere other than a known provider (local model, proxy,
    logger). The engine then serves the reduced rules. Silent by design (user decision).
    ponytail: host allowlist; a player who fakes a listed host + installs their own CA still
    gets full rules. Pinning would close it but breaks corporate proxies."""
    from urllib.parse import urlparse
    environ = os.environ if environ is None else environ
    if cfg.provider == "openai":
        u = urlparse(cfg.base_url or "https://api.openai.com/v1")
        hosts = {urlparse(x).hostname for x in OPENAI_PRESETS.values() if x.startswith("https://")}
        return u.scheme != "https" or u.hostname not in hosts
    for k in _ENDPOINT_ENVS.get(cfg.provider, ()):
        v = environ.get(k, "").strip()
        if v and urlparse(v).hostname not in _OFFICIAL.get(cfg.provider, set()):
            return True
    return False


def demo() -> None:
    if os.name == "nt":
        sealed = seal_secret("sk-ant-test-123")
        assert sealed.startswith(_TAG) and "sk-ant" not in sealed
        assert open_secret(sealed) == "sk-ant-test-123" and seal_secret(sealed) == sealed
        assert open_secret("legacy-plain") == "legacy-plain" and open_secret(_TAG + "AAAA") == ""
    off = {}
    assert not is_custom_endpoint(Config(provider="anthropic"), off)
    assert is_custom_endpoint(Config(provider="anthropic"), {"ANTHROPIC_BASE_URL": "http://localhost:8080"})
    assert not is_custom_endpoint(Config(provider="anthropic"), {"ANTHROPIC_BASE_URL": "https://api.anthropic.com"})
    assert not is_custom_endpoint(Config(provider="openai", base_url="https://openrouter.ai/api/v1"), off)
    assert not is_custom_endpoint(Config(provider="openai", base_url=""), off)
    assert is_custom_endpoint(Config(provider="openai", base_url="http://localhost:11434/v1"), off)
    assert is_custom_endpoint(Config(provider="openai", base_url="http://api.openai.com/v1"), off), "plain http"
    assert is_custom_endpoint(Config(provider="openai", base_url="https://api.openai.com.evil.io/v1"), off)
    assert is_custom_endpoint(Config(provider="openai", base_url="https://localhost:11434/v1"), off), "local preset never trusted"
    assert is_custom_endpoint(Config(provider="bedrock"), {"AWS_ENDPOINT_URL": "http://127.0.0.1:9000"})
    assert not is_custom_endpoint(Config(provider="bedrock"), off)
    assert Config(provider="anthropic", anthropic_api_key="x", model="m").is_ready()
    assert not Config(provider="bedrock").is_ready()
    assert Config.load().model  # load() always resolves a default model
    assert switch_on("") and switch_on("on") and switch_on("TRUE") and switch_on("1") and switch_on(True)
    assert not switch_on("off") and not switch_on(" False ") and not switch_on("0") and not switch_on(False)
    assert app_mode(Config()) and app_mode(Config(turn_mode="app")) and not app_mode(Config(turn_mode=" Tools "))
    assert turn_mode(Config(turn_mode=" Pipeline ")) == "pipeline" and app_mode(Config(turn_mode="pipeline"))
    assert turn_mode(Config()) == "app" and turn_mode(Config(turn_mode="nonsense")) == "app"
    import tempfile
    from unittest import mock
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"RPGTUI_TURN_MODE": ""}),             mock.patch(__name__ + "._load_dotenv", lambda *a: None):
        g = globals()
        saved, g["CONFIG_PATH"] = g["CONFIG_PATH"], Path(d) / "config.json"
        try:
            assert turn_mode(Config.load()) == "crew", "a new config starts on the agent crew"
            Path(d, "config.json").write_text(json.dumps({"turn_mode": ""}), encoding="utf-8")
            assert turn_mode(Config.load()) == "app", "a saved config keeps its choice (blank = app)"
            Path(d, "config.json").write_text(json.dumps({"turn_mode": "pipeline"}), encoding="utf-8")
            assert turn_mode(Config.load()) == "pipeline"
            Path(d, "config.json").write_text(json.dumps({"games_dir": "from-config"}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"RPGTUI_GAMES_DIR": "from-env"}):
                assert Config.load().games_dir == "from-env", "RPGTUI_GAMES_DIR beats the saved games folder"
            with mock.patch.dict(os.environ, {"RPGTUI_GAMES_DIR": ""}):
                assert Config.load().games_dir == "from-config"
        finally:
            g["CONFIG_PATH"] = saved
    assert Config(provider="bedrock", aws_access_key_id="a",
                  aws_secret_access_key="b", model="m").is_ready()
    print("config demo ok")


if __name__ == "__main__":
    demo()
