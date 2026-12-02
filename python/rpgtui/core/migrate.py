"""engine_version 0.10 -> 0.11 save migration (docs/features/migration-0-11.md; the skill-side ledger is
skills/rpg-migrate/references/MIGRATIONS.md). Runs on every Load (store.open_campaign) and on a plain .md folder.
Backup first, additive only: it creates what is absent and never rewrites or deletes player content; the
engine_version stamp is written last (a folder save interrupted half way re-runs the hop: every step is guarded).

  status(root)  -> (current | absent | blank | unlisted | newer | hop, version)   only `hop` changes anything
  plan(root)    -> [[rel, new text]]   the writes the hop makes (a pure read; STATE.md last)
  migrate(root) -> {state, from, to, backup, wrote}

The hop: the new code-owned tables created empty (data/migrate.json `files`), POWER.md = the stamped power profile
(lens, scale tier + factor, realm, role map, pool roles), game.db tables (institution, smith_name, fame baseline),
engine_version 0.11. Skill sizes need no rewrite: skillfx derives every size at use from the profile tier and the
realm, so the stamp records the scale the save now runs at (user 2026-11-29: the new scale for ALL saves). Atom tags
stay lazy (the Skill-smith). Twin: rust/src/core/migrate.rs (parity: data/migrate_vectors.json).
Check: python -m rpgtui.core.migrate   (--regen rewrites the vectors' expected values)
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from . import engine_native, tools
from .store import P, is_save, write_atomic

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "migrate.json").read_text(encoding="utf-8"))
VECTORS = DATA / "migrate_vectors.json"
CURRENT = engine_native.ENGINE_VERSION


def _ref(s: str) -> str:
    """'@file.json:a.b' -> that data value (the module's own create header); anything else is literal text."""
    if not s.startswith("@"):
        return s
    f, _, path = s[1:].partition(":")
    v = json.loads((DATA / f).read_text(encoding="utf-8"))
    for k in path.split("."):
        v = v[k]
    return v


def _read(root, rel: str) -> str | None:
    p = P(root) / rel
    return p.read_bytes().decode("utf-8", errors="replace") if p.is_file() else None


def _cells(line: str) -> list[str]:
    return [c.strip().lower() for c in line.strip().strip("|").split("|")]


def field(text: str, key: str) -> str | None:
    """The first `| key | value |` row or `key: value` line; None = no such field, '' = blank."""
    for ln in text.split("\n"):
        ln = ln.strip()
        if ln.startswith("|"):
            c = [x.strip() for x in ln.strip("|").split("|")]
            if c[0] == key:
                return c[1] if len(c) > 1 else ""
        elif ln.startswith(key):
            rest = ln[len(key):].lstrip()
            if rest.startswith(":"):
                return rest[1:].strip()
    return None


def _ver(v: str):
    return tuple(int(x) for x in v.split(".")) if re.fullmatch(r"\d+(\.\d+)*", v) else None


def status_of(v: str | None) -> str:
    """The MIGRATIONS.md HALT taxonomy for a STATE engine_version (+ `hop` = the one known hop applies)."""
    if v is None:
        return "absent"
    if not v:
        return "blank"
    if v == CURRENT:
        return "current"
    if v == D["from"]:
        return "hop"
    a = _ver(v)
    return "newer" if a and a > _ver(CURRENT) else "unlisted"


def status(root) -> tuple[str, str]:
    t = _read(root, "STATE.md")
    v = field(t, "engine_version") if t is not None else None
    return status_of(v), v or ""


def _has(text: str, head: str) -> bool:
    """The file already has this table: its '## ' heading, or (a head with no heading) its header row."""
    lines = [ln.strip() for ln in text.split("\n")]
    h = [ln.strip() for ln in head.split("\n") if ln.strip()]
    sec = next((ln for ln in h if ln.startswith("## ")), None)
    if sec:
        return sec.lower() in (ln.lower() for ln in lines)
    row = _cells(next(ln for ln in h if ln.startswith("|")))
    return any(_cells(ln) == row for ln in lines if ln.startswith("|"))


def _add(text: str, add: str) -> str:
    """Append, in the file's own line ending (CRLF kept)."""
    nl = "\r\n" if "\r\n" in text else "\n"
    if text and not text.endswith("\n"):
        text += nl
    return text + add.replace("\n", nl)


def _patch(text: str, key: str, value: str) -> str:
    crlf = "\r\n" in text
    out = tools.patch_row(text.replace("\r\n", "\n"), key, value)
    return out.replace("\n", "\r\n") if crlf else out


def power_doc(root) -> str:
    """POWER.md: the profile the save runs at from now on (lens, effective scale, realm, role map, pool roles)."""
    from ..power import ascend, power, skillfx   # late: these import a lot
    from ..items import charsheet
    from ..ui import hud
    root = P(root)
    none = D["power"]["none"]
    st, camp = _read(root, "STATE.md") or "", _read(root, "CAMPAIGN.md") or ""
    pf = power.profile_of(root)
    sc = skillfx._scale(root)
    words = [a["name"] for a in charsheet.parse(root)["attributes"]] if (root / "CHARACTER.md").is_file() else []
    rm: dict[str, str] = {}
    for w in words:
        for r in power.role_of(w, words, pf):
            rm.setdefault(r, w)
    tracks = [t.name for t in hud.parse_tracks(field(st, "tracks") or "", field(camp, "tracks") or "")
              if t.value is not None]
    pools = [(t, power.pool_role(t, pf)) for t in tracks]
    pools = [x for x in pools if x[1]] or [(pf["pools"][r], r) for r in power.D["pool_roles"] if r in pf["pools"]]
    rows = [("profile", pf["lens"] or "derived"), ("tier", sc["tier"]), ("scale", f"x{sc['factor']} {sc['unit']}"),
            ("realm", str(ascend.realm(root))),
            ("role_map", ", ".join(f"{r}={rm[r]}" for r, _ in power.D["role_canon"] if r in rm) or none),
            ("pool_roles", ", ".join(f"{w}={r}" for w, r in pools) or none),
            ("from", D["from"]), ("turn", field(st, "last_turn") or none)]
    return D["power"]["head"] + "".join(f"| {k} | {' '.join(str(v).split()).replace('|', '/')} |\n" for k, v in rows)


def plan(root) -> list[list[str]]:
    out = []
    for f in D["files"]:
        rel, heads = f["file"], [_ref(h) for h in f["heads"]]
        old = _read(root, rel)
        if old is None:
            new = _ref(f["base"]) if f.get("base") else f"# {Path(rel).stem.upper()}\n"
            for h in heads:
                new += "" if _has(new, h) else h
        else:
            new = old
            for h in heads:
                new = new if _has(new, h) else _add(new, h)
        if new != old:
            out.append([rel, new])
    if _read(root, D["power"]["file"]) is None:
        out.append([D["power"]["file"], power_doc(root)])
    out.append(["STATE.md", _patch(_read(root, "STATE.md") or "", "engine_version", CURRENT)])
    return out


def _folder_backup(d: Path) -> Path:
    from .store import _folder_files
    keep = d / ".backup" / f"{D['backup_tag']}-{time.strftime('%Y%m%d-%H%M%S')}"
    n = 1
    while keep.exists():
        keep = keep.with_name(f"{D['backup_tag']}-{time.strftime('%Y%m%d-%H%M%S')}-{n}")
        n += 1
    for rel, p in _folder_files(d).items():
        (keep / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, keep / rel)
    return keep


def migrate(root) -> dict:
    """Apply the hop when the save is 0.10; every other state is a backup-free no-op (MIGRATIONS.md HALT rows)."""
    st, v = status(root)
    out = {"state": st, "from": v, "to": CURRENT if st == "hop" else v, "backup": "", "wrote": []}
    if st != "hop":
        return out
    ch = plan(root)
    if is_save(root):
        from ..social import fame
        from ..power import institution, smith
        from . import store
        bk = store.backup(root.save, D["backup_tag"])
        keep = bk.with_name("keep-" + bk.name)   # outside the game-*.db rotation (BACKUP_KEEP): never pruned
        bk.rename(keep)
        with root.save.tx():
            for rel, txt in ch:
                root.save.put(rel, txt)
            con = root.save.con
            con.execute(institution.SQL)
            con.execute(smith.SQL)
            fame.ensure_schema(con)
            root.save.set_meta("migrated", f"{v}->{CURRENT}")
            root.save.set_meta("migrated_backup", keep.name)
    else:
        keep = _folder_backup(Path(root))
        for rel, txt in ch:   # STATE.md (the stamp) last
            write_atomic(Path(root) / rel, txt)
    out.update(backup=str(keep), wrote=[r for r, _ in ch])
    return out


def load_notice(root) -> str:
    """The one-line Load notice after a hop (meta `migrated`), shown once per save (meta `migrated_shown`); else,
    after a failed hop (meta `migrate_error`), the failure notice, shown once per error (meta `migrate_error_shown`)."""
    s = getattr(root, "save", None)
    if not s:
        return ""
    m = s.meta("migrated")
    if m:
        if s.meta("migrated_shown"):
            return ""
        s.set_meta("migrated_shown", "1")
        return f"Save migrated to {m.split('->')[-1]} (backup: .backup/{s.meta('migrated_backup') or '?'})."
    e = s.meta("migrate_error")
    if not e or s.meta("migrate_error_shown") == e:
        return ""
    s.set_meta("migrate_error_shown", e)
    return error_notice(e)


def error_notice(err: str) -> str:
    """The failed-hop notice: the error's first line, cut to 120 chars."""
    short = (err.strip().splitlines() or [""])[0].strip()
    if len(short) > 120:
        short = short[:119] + "…"
    return f"Save could not be upgraded to {CURRENT}; it loaded unchanged (your files are safe). Details: {short}"


# ---------------------------------------------------------------- vectors + self-check

_ST = ("# STATE\n\n| field | value |\n|---|---|\n| character_id | lin |\n| engine_version | {v} |\n"
       "| last_turn | T0042 |\n| tracks | health=10/10, qi=8/8, stamina=6/6 |\n")
_CAMP = "# CAMPAIGN\n\n| field | value |\n|---|---|\n| genre | wuxia |\n| genre_lens | wuxia |\n"
_CHAR = ("# CHARACTER\n\n## Attributes\n| attribute | rating |\n|---|---|\n| Martial might | 3 |\n| Qi | 2 |\n"
         "| Cunning | 1 |\n\n## Skills\n| skill | rank |\n|---|---|\n| Sword | 2 |\n")


def _cases() -> list[dict]:
    full = {"STATE.md": _ST.format(v="0.10"), "CAMPAIGN.md": _CAMP, "CHARACTER.md": _CHAR,
            "SKILLFX.md": "# SKILLFX\r\n\r\n## Skills\r\n| actor | skill | name | effect | flaws | uses | rank | used | turn |\r\n"
                          "|---|---|---|---|---|---|---|---|---|\r\n| lin | sword | Sword | cut | | | 2 | 1 | T0040 |",
            "LEARNING.md": "# LEARNING\n" + _ref("@learning.json:head") + "| Iron Manual | 1 | manual | book | 1 | sword | "
                           "| | 1 | | 0 | 3 | owned |\n",
            "JOURNAL.md": "# JOURNAL\n| T0042 | the hero trained. |\n"}
    return [
        {"name": "wuxia-0.10", "files": full},
        {"name": "plain-0.10-colon",
         "files": {"STATE.md": "save_revision: 3\nlast_turn: 0003\nengine_version: 0.10\n",
                   "CAMPAIGN.md": "| field | value |\n|---|---|\n| genre | a cozy village mystery |\n"}},
        {"name": "current", "files": dict(full, **{"STATE.md": _ST.format(v=CURRENT)})},
        {"name": "absent", "files": {"STATE.md": "| field | value |\n|---|---|\n| last_turn | T0001 |\n"}},
        {"name": "blank", "files": {"STATE.md": "| field | value |\n|---|---|\n| engine_version |  |\n"}},
        {"name": "unlisted", "files": {"STATE.md": _ST.format(v="0.09")}},
        {"name": "newer", "files": {"STATE.md": _ST.format(v="0.12")}},
    ]


_ERRORS = ["TypeError: bad table row", "OperationalError: no such table: x\nTraceback line 2","  E: " + "x" * 130]


def _run(case: dict) -> dict:
    """A case on a plain folder: the state + every file after the migration (the backup folder left out)."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for rel, txt in case["files"].items():
            (root / rel).write_bytes(txt.encode("utf-8"))
        r = migrate(root)
        files = {p.relative_to(root).as_posix(): p.read_bytes().decode("utf-8") for p in sorted(root.rglob("*"))
                 if p.is_file() and ".backup" not in p.relative_to(root).parts}
        bk = bool(r["backup"]) and Path(r["backup"]).is_dir()
        return {"state": r["state"], "backup": bk, "files": files}


def check(regen: bool = False) -> None:
    if regen:
        VECTORS.write_text(json.dumps({"cases": [dict(c, want=_run(c)) for c in _cases()],
                                       "notices": [{"error": e, "want": error_notice(e)} for e in _ERRORS]}, indent=1,
                                      ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    vec = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases = vec["cases"]
    for n in vec["notices"]:
        assert error_notice(n["error"]) == n["want"], n
    for c in cases:
        got = _run(c)
        assert got == c["want"], (c["name"], json.dumps(got, indent=1, ensure_ascii=False))
    w = {c["name"]: c["want"] for c in cases}
    # additive: every file a case started with keeps its bytes (STATE only gains the stamp; tables are appended)
    for c in cases:
        for rel, txt in c["files"].items():
            assert w[c["name"]]["files"][rel].startswith(txt.rstrip("\r\n")) or rel == "STATE.md", (c["name"], rel)
    assert w["wuxia-0.10"]["state"] == "hop" and w["wuxia-0.10"]["backup"]
    assert all(w[n]["files"] == c["files"] and not w[n]["backup"] for c in cases
               for n in (c["name"],) if n in ("current", "absent", "blank", "unlisted", "newer"))
    sk = w["wuxia-0.10"]["files"]["SKILLFX.md"]
    assert "\r\n## Kinds\r\n" in sk and "\n" not in sk.replace("\r\n", ""), "CRLF kept"
    pw = w["wuxia-0.10"]["files"]["POWER.md"]
    assert "| profile | wuxia |" in pw and "| realm | 0 |" in pw and "qi=power" in pw, pw
    assert "| engine_version | 0.11 |" in w["wuxia-0.10"]["files"]["STATE.md"]
    assert "engine_version: 0.11" in w["plain-0.10-colon"]["files"]["STATE.md"]
    # the kept old save (a COPY, never the fixture), db-backed: backup kept, player docs untouched, re-run = no-op
    from . import store
    fx = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "legacy-saves"
    with store.tempdir() as d:
        for g in sorted(fx.glob("*/games/*")):
            if not (g / "STATE.md").is_file():
                continue
            dst = Path(d) / g.name
            shutil.copytree(g, dst)
            before = {rel: p.read_bytes() for rel, p in store._folder_files(dst).items()}
            root, _ = store.open_campaign(dst)   # the Load path runs the hop
            s = root.save
            assert s.meta("migrated") == f"{D['from']}->{CURRENT}", s.meta("migrated")
            assert list((dst / ".backup").glob("keep-game-*-pre-0.11.db")), "db backup kept"
            for rel, b in before.items():
                now = s.get(rel)
                assert now == b or rel in ("STATE.md",) or now.startswith(b.rstrip(b"\r\n")), rel
            assert status(root)[0] == "current" and all(s.get(f["file"]) for f in D["files"]) and s.get("POWER.md")
            assert s.con.execute("SELECT count(*) FROM fame_deed WHERE sign != 0").fetchone()[0] == 0, "no fame"
            assert migrate(root)["state"] == "current"
            note = load_notice(root)
            assert note.startswith(f"Save migrated to {CURRENT} (backup: .backup/keep-game-") and not load_notice(root), note
            # a failed hop: the failure notice, once per error; a new error shows again
            s.set_meta("migrated", "")
            s.set_meta("migrate_error", vec["notices"][0]["error"])
            assert load_notice(root) == vec["notices"][0]["want"] and not load_notice(root)
            s.set_meta("migrate_error", vec["notices"][1]["error"])
            assert load_notice(root) == vec["notices"][1]["want"] and not load_notice(root)
            print(f"  {g.name}: migrated ({len(s.paths())} docs)")
    print(f"migrate: {len(cases)} vector cases ok")


if __name__ == "__main__":
    from rpgtui.core import migrate as _m   # run as the package module: one VPath class for every importer
    _m.check("--regen" in sys.argv)
