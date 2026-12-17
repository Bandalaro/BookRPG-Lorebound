"""World packs: share a campaign's world (never its playthrough) as one sealed .lbworld file.

Spec: docs/features/world-packs.md. Mirrors rust/src/pack/worldpack.rs and
skills/rpg-engine/engine/lib/worldpack.mjs; any implementation opens any other's pack.
  snapshot  - <game>/.genesis/ = copy of every top-level *.md at the end of setup (once)
  pack      - .genesis -> <games>/packs/<slug>.lbworld (sealed JSON)
  unpack    - .lbworld -> new <games>/<slug>[-N]/ + PACK.md handoff note for the GM
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import shutil
from pathlib import Path

from . import securepack
from ..core.store import P, rmtree

FORMAT, VERSION = "lorebound-world-pack", 1
# player-assets.md: shown when a campaign with imported art (ASSETS.md rows) is packed
ASSET_RIGHTS = "Note: this campaign has imported pictures (ASSETS) — images from the internet may be copyrighted; " \
               "you are responsible for what you share."
GENESIS = ".genesis"
DROP = {"JOURNAL.md", "DICE.md", "AUDIT.md", "RETCON.md", "SCENES.md", "LEGACY.md",   # play logs + the run id, not world
        "REFEREE.md", "RIPPLE.md", "SKILLLOG.md",   # + Phase 5: the referee's audit log, the run's ripple log (re-indexed from the world)
        "LOOK.md"}   # lpc-look.md: the hero's LPC look belongs to that hero; a pack's new hero starts from its own words
RENAME = {"CHARACTER.md": "FORMER_HERO.md"}
PACK_NOTE = """# PACK — world loaded from a pack

| field | value |
|---|---|
| status | unclaimed |
| pack_name | {name} |

This campaign folder was unwrapped from a world pack. It holds another player's world as it was at the
end of setup, with no turns played. Start a NEW hero here (rpg-engine SKILL.md, "Pack start"):
run P3-P5 for the new hero, skip P2 and P5b, then the P6 re-init. `FORMER_HERO.md` is the original
player's hero: make them an ordinary NPC of this world. Set `status` to `claimed` when P6 finishes.
The app cleared STATE.md's hero rows (character_id, hero_age, resources, equipped, dp, conditions,
last_event): the former hero's coin, gear and items stay in FORMER_HERO.md, with that NPC. In P5 give the
NEW hero their own starting kit and resources from their own history and role, never the former hero's.
"""
# the former hero's rows in the pack's STATE.md: cleared on unpack so the new hero never inherits their kit
HERO_ROWS = {"character_id": "unclaimed", "hero_age": "unclaimed", "resources": "none",
             "equipped": "main-hand=; off-hand=; body=; armor=; head=; accessory=", "dp": "0", "conditions": "none",
             "last_event": "\"World loaded from a pack; the new hero has not arrived yet.\""}


# Shared by Python, Rust and the npx engine (whose ship key differs on purpose), masked halves.
# ponytail: embedded key = keeps casual readers out of packs, not a vault; same ceiling as securepack.
_WS = bytes(a ^ b for a, b in zip(
    bytes.fromhex("0da031325ceeea970bbfbdb48ba8450db1b7af14b42ed877d46f0c35da724f68"),
    bytes.fromhex("c5908b833f45e28875646c68f10e4a11376735ce6a23bada790ea808c8a19daf")))


def pack_key() -> bytes:
    """Same on every install and in every implementation, so packs travel."""
    return hmac.new(_WS, b"world-pack", hashlib.sha256).digest()


def _turn_no(rel: str) -> int | None:
    """'TURNS/0001.md', 'TURNS/T0001.md' or 'TURNS/book-02/0051.md' -> turn number; else None.
    (Older saves name turns T0001.md — missing that once snapshotted a 700-turn game as 'fresh'.)"""
    m = re.fullmatch(r"TURNS/(?:book-[0-9]+/)?T?([0-9]+)\.md", rel.replace("\\", "/"))
    return int(m.group(1)) if m else None


def snapshot(game: Path) -> bool:
    """Copy top-level *.md into .genesis/ if not taken yet. True if a snapshot was made now."""
    game = P(game)
    dst = game / GENESIS
    if dst.exists() or not (game / "CAMPAIGN.md").is_file():
        return False
    tmp = game / (GENESIS + ".tmp")
    rmtree(tmp)
    tmp.mkdir()
    for p in sorted(game.glob("*.md")):
        (tmp / p.name).write_bytes(p.read_bytes())
    tmp.rename(dst)                       # a half-written snapshot never looks complete
    return True


def snapshot_before_write(game: Path, rel: str) -> None:
    """App hook: the GM is about to write turn >= 1 -> freeze the world first (no-op after)."""
    n = _turn_no(rel)
    if n is not None and n >= 1:
        snapshot(game)


PLAY_LOGS = DROP | {"STATE.md", "THREADS.md", "CHRONICLE.md", "INDEX.md", "START-HERE.md"}
MEMORY = {"KNOWLEDGE.md", "RELATIONSHIPS.md", "CHARACTER.md"}   # later lines dropped, not gapped
GAP = "<!-- GENESIS-GAP: "
KEEP = {"CAMPAIGN.md", "CHARACTER.md"}          # rebuild keeps these even without T0000 stamps
# Unstamped lines can hide play-era facts, so every rebuild needs one GM review; pack waits on it.
REVIEW = GAP + "REVIEW: check every world file here for lines describing events from play and delete them; then delete this line -->"
_STAMP = re.compile(r"(?<![A-Za-z0-9])T([0-9]{4})(?![0-9])")


def rebuild(game: Path) -> int:
    """Old campaign (no snapshot): write .genesis/ from live files, keeping T0000/unstamped lines and
    turning lines stamped with any later turn into GENESIS-GAP markers. Returns the gap count."""
    game = P(game)
    if (game / GENESIS).exists():
        return len(gaps(game))
    tmp = game / (GENESIS + ".tmp")
    rmtree(tmp)
    tmp.mkdir()
    n = 0
    for p in sorted(game.glob("*.md")):
        if p.name in PLAY_LOGS:
            continue
        text = p.read_bytes().decode("utf-8", errors="replace")
        # world files are written at setup, so they carry T0000 stamps; ops logs/recaps never do
        if p.name not in KEEP and not any(int(t) == 0 for t in _STAMP.findall(text)):
            continue
        out = [REVIEW] if p.name == "CAMPAIGN.md" else []
        n += p.name == "CAMPAIGN.md"
        memory = p.name in MEMORY or any(k in p.name for k in ("LOG", "RECORD", "REQUEST"))
        for line in text.split("\n"):
            if any(int(t) > 0 for t in _STAMP.findall(line)):
                if memory:                     # learned/recorded in play: never a world fact
                    continue
                body, cr = (line[:-1], "\r") if line.endswith("\r") else (line, "")
                out.append(GAP + body.replace("-->", "- ->") + " -->" + cr)
                n += 1
            else:
                out.append(line)
        (tmp / p.name).write_bytes("\n".join(out).encode("utf-8"))
    tmp.rename(game / GENESIS)
    return n


def gaps(game: Path) -> list[tuple[str, int]]:
    """[(file, line_no)] of GENESIS-GAP markers still in .genesis/."""
    g = P(game) / GENESIS
    return [(p.name, i + 1) for p in sorted(g.glob("*.md"))
            for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").split("\n"))
            if line.startswith(GAP)] if g.is_dir() else []


def settle(game: Path) -> int:
    """test 1c: /pack is code-only (no GM turn). An old campaign's rebuilt .genesis/ drops every GENESIS-GAP line (a
    fact play rewrote: its start-of-game version is unknown, so it stays out of the pack) and the REVIEW marker.
    Returns how many lines went. Twin: rust worldpack::settle."""
    g = P(game) / GENESIS
    n = 0
    for p in sorted(g.glob("*.md")) if g.is_dir() else []:
        lines = p.read_bytes().decode("utf-8", errors="replace").split("\n")
        keep = [ln for ln in lines if not ln.startswith(GAP)]
        if len(keep) != len(lines):
            n += len(lines) - len(keep)
            p.write_bytes("\n".join(keep).encode("utf-8"))
    return n


def _name(files: dict[str, str], fallback: str) -> str:
    for line in files.get("CAMPAIGN.md", "").split("\n"):
        if line.startswith("# "):
            return re.sub(r"^(?:CAMPAIGN)?[ \t—–:-]*", "", line[2:].strip()).strip() or fallback
    return fallback


def build(game: Path, rec: dict | None = None) -> bytes:
    """Plaintext pack JSON from .genesis/ (raises if there is no snapshot) + GHOST_STORY.md from the LIVE save (the
    hero's run for a ghost-hero import / New Game+; rec = the hall record of an enshrined legend, ghost-hero.md) +
    LINEAGE.md / SUMMARIES.md from the LIVE save (world-lineage.md; callers append this run's chapter first)."""
    game = P(game)
    g = game / GENESIS
    if not g.is_dir():
        raise FileNotFoundError("no world snapshot: this campaign started before world packs existed, "
                                "or setup hasn't finished yet")
    left = gaps(game)
    if left:
        raise ValueError(f"{len(left)} world facts still need their start-of-game version (GENESIS-GAP)")
    files = {}
    for p in sorted(g.glob("*.md")):
        if p.name not in DROP:
            files[RENAME.get(p.name, p.name)] = p.read_bytes().decode("utf-8", errors="replace")
    try:
        from ..social import ghost
        files[ghost.D["story_doc"]] = ghost.story_doc(game, rec)
    except Exception:   # noqa: BLE001 - no story (old / bare save): the pack still carries its world
        pass
    for doc in ("LINEAGE.md", "SUMMARIES.md"):   # world-lineage.md: the ledger + summaries from the LIVE save
        try:
            text = (game / doc).read_text(encoding="utf-8", errors="replace") if (game / doc).is_file() else ""
        except OSError:
            text = ""
        if text:
            files[doc] = text
    doc = {"files": files, "format": FORMAT, "name": _name(files, game.name), "version": VERSION}
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def pack(game: Path) -> Path:
    game = P(game)
    out = game.parent / "packs" / f"{game.name}.lbworld"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(securepack.seal(build(game), pack_key()))
    return out


def read(path: Path) -> dict:
    """Open + validate a pack. Raises ValueError on a wrong/damaged/unsupported file."""
    try:
        doc = json.loads(securepack.open_(Path(path).read_bytes(), pack_key()).decode("utf-8"))
    except Exception as e:  # bad tag, not JSON, wrong magic
        raise ValueError(f"not a valid world pack: {Path(path).name}") from e
    if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("files"), dict):
        raise ValueError("not a world pack")
    if doc.get("version") != VERSION:
        raise ValueError(f"world pack version {doc.get('version')} needs a newer app")
    for k, v in doc["files"].items():
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.md", k) or not isinstance(v, str):
            raise ValueError(f"bad file in pack: {k!r}")          # trust boundary: no paths
    return doc


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48] or "world"


def unpack(path: Path, games_dir: Path) -> Path:
    """Unwrap into a NEW folder (never overwrites). Returns the game folder."""
    doc = read(path)
    games_dir = Path(games_dir)
    base = slug(str(doc.get("name", "")))
    dst, i = games_dir / base, 2
    while dst.exists():
        dst, i = games_dir / f"{base}-{i}", i + 1
    dst.mkdir(parents=True)
    for k, v in doc["files"].items():
        if k == "STATE.md":   # the former hero's rows only (rows the pack has); the GM fills them in P6
            from ..core import tools
            for f, x in HERO_ROWS.items():
                if re.search(rf"^\|\s*{f}\s*\|", v, re.M):
                    v = tools.patch_row(v, f, x)
        (dst / k).write_bytes(v.encode("utf-8"))
    (dst / "PACK.md").write_bytes(PACK_NOTE.format(name=doc.get("name", base)).encode("utf-8"))
    (dst / "TURNS").mkdir(exist_ok=True)
    return dst


def _cell(text: str, field: str) -> str:
    m = re.search(rf"^\|\s*{re.escape(field)}\s*\|\s*([^|\n]*?)\s*\|", text, re.M)
    return m.group(1).strip().strip('"') if m else ""


def claim(game, hero: str) -> list[str]:
    """group1 (paid run 12-16: a 395 s pack start where the GM re-wrote every world file twice): the Pack-start re-init
    is code's, before the GM call. The world files stay exactly as the pack holds them; code marks PACK.md claimed,
    names the new hero on WORLD.md's @protagonist row and makes the former hero an ordinary NPC (a WORLD row + an
    NPCS card). The GM writes only the new hero (CHARACTER.md + STATE.md hero rows) and the opening scene.
    Idempotent. -> the files changed. Twin: rust worldpack::claim."""
    from ..core.tools import patch_row
    game, done = P(game), []

    def edit(name: str, fn) -> None:
        f = game / name
        if f.is_file():
            old = f.read_text(encoding="utf-8", errors="replace")
            new = fn(old)
            if new != old:
                f.write_text(new, encoding="utf-8")
                done.append(name)

    edit("PACK.md", lambda t: patch_row(t, "status", "claimed"))
    fh = game / "FORMER_HERO.md"
    ft = fh.read_text(encoding="utf-8", errors="replace") if fh.is_file() else ""
    fname = _cell(ft, "name")
    fid = "npc:" + slug(fname) if fname else ""
    if fid and slug(fname) == slug(hero):   # the same name again: the old hero keeps no separate NPC
        fid = ""

    def world(t: str) -> str:
        if hero:
            t = patch_row(t, "@protagonist", f"{hero} | T0000")
        if fid and not re.search(rf"^\|\s*{re.escape(fid)}\s*\|", t, re.M):
            t = patch_row(t, fid, f"{fname}, {_cell(ft, 'profession') or 'a wanderer'}: the world's former hero, "
                                  "now an ordinary NPC | T0000")
        return t

    edit("WORLD.md", world)
    look = re.search(r"^look:\s*(.+)$", ft, re.M)
    card = (f"\n## {fid}  [T0000]\nidentity: {fname}, {_cell(ft, 'age') or '?'}, {_cell(ft, 'profession') or 'wanderer'}; "
            "the world's former hero, now an ordinary NPC of this world (old sheet: FORMER_HERO.md)\n"
            + (f"look: {look.group(1).strip()}\n" if look else ""))
    if fid:
        edit("NPCS.md", lambda t: t if re.search(rf"^## {re.escape(fid)}(?:[ \t]|$)", t, re.M) else t.rstrip("\n") + "\n" + card)
    return done


def missing(game) -> list[str]:
    """What a pack start still lacks before play: the new hero's CHARACTER.md, STATE.md's hero rows. [] = ready.
    The setup nudge asks for exactly these (never a second full pass). Twin: rust worldpack::missing."""
    game = P(game)
    out = []
    if not (game / "CHARACTER.md").is_file():
        out.append(f"{game.name}/CHARACTER.md (the new hero's whole sheet, LOCKED: true)")
    st = game / "STATE.md"
    if _cell(st.read_text(encoding="utf-8", errors="replace") if st.is_file() else "", "character_id") in ("", HERO_ROWS["character_id"]):
        out.append(f"@@ROW {game.name}/STATE.md (the new hero's rows: " + ", ".join(HERO_ROWS) + ", tracks, open_decision)")
    return out


def list_packs(games_dir: Path) -> list[Path]:
    d = Path(games_dir) / "packs"
    return sorted(d.glob("*.lbworld")) if d.is_dir() else []


def _selftest() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        g = root / "a-world"
        (g / "TURNS").mkdir(parents=True)
        (g / "CAMPAIGN.md").write_text("# CAMPAIGN — Ash & Ember\n| rng_seed | 7 |\n", encoding="utf-8")
        (g / "WORLD.md").write_text("Genesis world. “quotes” ok\n", encoding="utf-8")
        (g / "CHARACTER.md").write_text("Hero A\n", encoding="utf-8")
        (g / "JOURNAL.md").write_text("A's diary\n", encoding="utf-8")
        (g / "STATE.md").write_text("| field | value |\n|---|---|\n| character_id | hero-a |\n| resources | taels=60 |\n"
                                    "| equipped | main-hand=iron jian |\n| position | location=x |\n", encoding="utf-8")
        assert _turn_no("TURNS/0000.md") == 0 and _turn_no("TURNS/book-02/0051.md") == 51
        assert _turn_no("TURNS/T0087.md") == 87 and _turn_no("TURNS/book-43/T2114.md") == 2114
        assert _turn_no("TURNS/_SUMMARY.md") is None
        assert _turn_no("WORLD.md") is None
        snapshot_before_write(g, "TURNS/0000.md")          # opening scene: not yet
        assert not (g / GENESIS).exists()
        snapshot_before_write(g, "TURNS/0001.md")          # first played turn: freeze
        (g / "WORLD.md").write_text("A changed the world at T0001\n", encoding="utf-8")
        snapshot_before_write(g, "TURNS/0002.md")          # never re-taken
        assert (g / GENESIS / "WORLD.md").read_text(encoding="utf-8").startswith("Genesis")
        p = pack(g)
        doc = read(p)
        assert doc["name"] == "Ash & Ember" and set(doc["files"]) - {"GHOST_STORY.md"} == {"CAMPAIGN.md", "WORLD.md", "FORMER_HERO.md",
                                                                                         "STATE.md"}
        b = unpack(p, root)
        assert b.name == "ash-ember" and (b / "PACK.md").is_file() and (b / "TURNS").is_dir()
        assert (b / "WORLD.md").read_text(encoding="utf-8") == "Genesis world. “quotes” ok\n"
        st = (b / "STATE.md").read_text(encoding="utf-8")   # the former hero's kit stays behind (pack start)
        assert "| resources | none |" in st and "| character_id | unclaimed |" in st and "jian" not in st, st
        assert "| position | location=x |" in st and "hero_age" not in st, st
        # group1: the pack-start re-init is code's; the GM is asked only for what is missing
        (b / "FORMER_HERO.md").write_text("# CHARACTER — Shen Wuyan\n| field | value |\n|---|---|\n| name | Shen Wuyan |\n"
                                          "| age | 22 |\nlook: lean, scarred brow\n", encoding="utf-8")
        (b / "WORLD.md").write_text("# WORLD\n| id | description | since |\n|---|---|---|\n| @protagonist | Shen Wuyan | T0000 |\n"
                                    "| npc:x | y | T0000 |\n\n## Lore\n| class | fact |\n|---|---|\n", encoding="utf-8")
        (b / "NPCS.md").write_text("# NPCS\n## npc:x [T0000]\nidentity: x\n", encoding="utf-8")
        assert len(missing(b)) == 2 and "CHARACTER.md" in missing(b)[0]
        assert claim(b, "Qin Shou") == ["PACK.md", "WORLD.md", "NPCS.md"] and claim(b, "Qin Shou") == []
        w = (b / "WORLD.md").read_text(encoding="utf-8")
        assert "| @protagonist | Qin Shou | T0000 |\n| npc:x | y | T0000 |\n| npc:shen-wuyan | Shen Wuyan, a wanderer" in w, w
        assert "## npc:shen-wuyan  [T0000]\nidentity: Shen Wuyan, 22," in (b / "NPCS.md").read_text(encoding="utf-8")
        assert "| status | claimed |" in (b / "PACK.md").read_text(encoding="utf-8")
        (b / "CHARACTER.md").write_text("# CHARACTER — Qin Shou\n", encoding="utf-8")
        (b / "STATE.md").write_text(st.replace("| character_id | unclaimed |", "| character_id | qin-shou |"), encoding="utf-8")
        assert missing(b) == [], missing(b)
        assert unpack(p, root).name == "ash-ember-2"       # never overwrites
        bad = root / "bad.lbworld"
        raw = p.read_bytes()
        bad.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        for blob in (None, securepack.seal(json.dumps({"format": FORMAT, "version": 1, "name": "x",
                                                        "files": {"../x.md": "boom"}}).encode(), pack_key())):
            if blob:
                bad.write_bytes(blob)
            try:
                read(bad)
                raise AssertionError("bad pack accepted")
            except ValueError:
                pass
        # old campaign: no snapshot -> rebuild keeps T0000, marks later lines, pack waits for the GM
        o = root / "old-game"
        o.mkdir()
        (o / "CAMPAIGN.md").write_text("# CAMPAIGN — Old\n", encoding="utf-8")
        (o / "NPCS.md").write_text("## npc:nella [T0000]\n| temper | warm [T0000] |\n"
                                   "| identity | artifactor; loc:merrow [T0316] |\n| @x | y | T0042 |\n", encoding="utf-8")
        (o / "STATE.md").write_text("| last_turn | T0316 |\n", encoding="utf-8")
        (o / "SYNC.md").write_text("| synced | T0042 |\n", encoding="utf-8")         # ops log: no T0000
        (o / "CHARACTER.md").write_text("# CHARACTER — Rian\n| goal | climb [T0200] |\n", encoding="utf-8")
        assert rebuild(o) == 3 and not (o / GENESIS / "STATE.md").exists()  # 2 gaps + 1 REVIEW
        assert not (o / GENESIS / "SYNC.md").exists(), "ops log kept"
        assert (o / GENESIS / "CHARACTER.md").read_text(encoding="utf-8") == "# CHARACTER — Rian\n"
        assert gaps(o) == [("CAMPAIGN.md", 1), ("NPCS.md", 3), ("NPCS.md", 4)]
        try:
            build(o)
            raise AssertionError("packed with gaps")
        except ValueError:
            pass
        assert settle(o) == 3 and gaps(o) == [] and settle(o) == 0   # test 1c: code drops what play rewrote
        assert "merrow" not in read_doc(build(o))["files"]["NPCS.md"]
        assert rebuild(o) == 0                                # idempotent once filled
    print("worldpack selftest ok")


def read_doc(raw: bytes) -> dict:
    return json.loads(raw.decode("utf-8"))


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "pack":
        print(pack(Path(sys.argv[2])))
    elif len(sys.argv) == 4 and sys.argv[1] == "unpack":
        print(unpack(Path(sys.argv[2]), Path(sys.argv[3])))
    elif len(sys.argv) == 3 and sys.argv[1] == "json":       # parity dump of the plaintext
        sys.stdout.buffer.write(build(Path(sys.argv[2])))
    else:
        _selftest()
