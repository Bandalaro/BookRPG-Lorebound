"""Fair-dice ledger (docs/features/fair-dice-ledger.md): every app roll in a hash chain anchored on a seed commitment.

The doc LEDGER/DICE.md (a save doc, so export -> import round-trips it verbatim; a subfolder so world-pack snapshots
of top-level *.md never carry it):
    # Dice ledger
    commitment: <sha256("lorebound-dice/1:<seed>")>

    | turn | idx | cursor | roll | dice | total | outcome | hash |
    |---|---|---|---|---|---|---|---|
    | 3 | 0 | 0 | 2d6+2+0 vs T8 | 3,5 | 10 | full success | <hex> |
hash = sha256("prev|turn|idx|roll|dice|total|outcome|cursor"); the first prev is the commitment. `seed` is the u32
the dice stream runs on (pipeline.seed_from(CAMPAIGN rng_seed or slug)); dice = Mulberry32(seed) d6 draws from
`cursor`. verify re-hashes the chain and, given the seed, re-rolls every entry. Twin: rust diceledger.rs.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from ..core import pipeline
from ..core.store import write_atomic

REL = "LEDGER/DICE.md"
DATA = Path(__file__).parent.parent / "data"
HEAD = "| turn | idx | cursor | roll | dice | total | outcome | hash |\n|---|---|---|---|---|---|---|---|\n"


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def commit(seed: int) -> str:
    return _sha(f"lorebound-dice/1:{seed}")


def entry(prev: str, turn: int, idx: int, expr: str, dice: list[int], total: int, degree: str, cursor: int) -> str:
    return _sha(f"{prev}|{turn}|{idx}|{expr}|{','.join(map(str, dice))}|{total}|{degree}|{cursor}")


def _cell(s: str) -> str:
    return s.replace("|", "/").replace("\r", " ").replace("\n", " ").strip()


def expr_of(o: dict) -> str:
    if o.get("expr"):   # a card / Pig step (tavern-games.md) names its own draw
        return _cell(o["expr"])
    e = f"2d6{o['capability']:+d}{o['situational']:+d} vs "
    if o["opposed_by"]:
        e += f"{o['opposed_by']} 2d6{o['opp_capability']:+d}{o['opp_situational']:+d}"
    else:
        e += f"T{o['target']}"
    return _cell(e)


def seed_of(root) -> int:
    """The u32 the dice run on (= engine _rng's seed): seed_from(CAMPAIGN rng_seed), else seed_from(the slug)."""
    from ..art import looks
    p = root / "CAMPAIGN.md"
    text = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""
    return pipeline.seed_from(looks.fields_of(text).get("rng_seed", "").strip() or root.name)


def _read(root) -> str | None:
    p = root / REL
    return p.read_text(encoding="utf-8") if p.is_file() else None


def parse(text: str) -> tuple[str, list[list[str]]]:
    """(commitment or '', raw rows of 8 stripped cells; a malformed row keeps its cell count so verify flags it)."""
    com, rows = "", []
    for line in text.split("\n"):
        s = line.strip()
        if s.startswith("commitment:"):
            com = s[len("commitment:"):].strip()
        elif s.startswith("|") and not s.startswith("| turn |") and not s.startswith("|---"):
            rows.append([c.strip() for c in s.strip("|").split("|")])
    return com, rows


def start(root, seed: int) -> None:
    """Campaign start: write the commitment (no-op once the ledger exists)."""
    if _read(root) is None:
        write_atomic(root / REL, f"# Dice ledger\ncommitment: {commit(seed)}\n\n{HEAD}")


def append(root, seed: int, turn: int, cursor: int, outs: list[dict]) -> int:
    """Chain this turn's outcomes (pipeline.roll_checks(plan, seed, cursor)) onto the ledger. Returns entries added."""
    if not outs:
        return 0
    start(root, seed)
    text = _read(root)
    com, rows = parse(text)
    prev = rows[-1][7] if rows and len(rows[-1]) == 8 else com
    add = []
    for i, o in enumerate(outs):
        dice = list(o["dice"]) + list(o["opp_dice"])
        e = expr_of(o)
        prev = entry(prev, turn, i, e, dice, o["total"], o["degree"], cursor)
        add.append(f"| {turn} | {i} | {cursor} | {e} | {','.join(map(str, dice))} | {o['total']} | {o['degree']} | {prev} |\n")
        cursor += len(dice)
    write_atomic(root / REL, text + ("" if text.endswith("\n") else "\n") + "".join(add))
    return len(add)


def _int(s: str) -> int:
    if not (s.lstrip("-").isascii() and s.lstrip("-").isdigit()):
        raise ValueError(s)
    return int(s)


def verify(root, seed: int | None = None) -> tuple[bool, int, str]:
    """(ok, first bad entry index or -1, message). With the seed: the commitment and every roll's dice too."""
    text = _read(root)
    if text is None:
        return True, -1, "no dice ledger yet (no rolls)"
    com, rows = parse(text)
    if len(com) != 64:
        return False, 0, "the ledger has no commitment"
    if seed is not None and commit(seed) != com:
        return False, 0, "the seed does not match the commitment"
    prev, rng, pos, top = com, None, 0, 0
    for i, r in enumerate(rows):
        try:
            turn, idx, cursor, expr, dice_s, total_s, degree, h = r
            turn, idx, cursor, total = _int(turn), _int(idx), _int(cursor), _int(total_s)
            dice = [_int(d) for d in dice_s.split(",")]
            if cursor < 0:
                raise ValueError(cursor)
        except ValueError:
            return False, i, f"entry {i + 1}: unreadable row"
        if entry(prev, turn, idx, expr, dice, total, degree, cursor) != h:
            return False, i, f"entry {i + 1}: hash chain broken (edited, removed or reordered)"
        if seed is not None:
            if rng is None or cursor < pos:   # stream positions only move forward; restart only on a rewind
                rng, pos = pipeline.Mulberry32(seed, cursor), cursor
            for _ in range(cursor - pos):
                rng.next()
            if [rng.d6() for _ in dice] != dice:
                return False, i, f"entry {i + 1}: dice do not match the seeded stream at cursor {cursor}"
            pos = cursor + len(dice)
            top = max(top, pos)   # before 12-24 a stir could be written ahead of its turn's main roll
        prev = h
    tail = "every roll matches the seed" if seed is not None else "seed not checked"
    # the newest rolls: STATE rng_cursor = where the last draw ended, so a ledger that stops earlier lost its tail
    from ..core.engine_native import state_map
    c = str(state_map(root).get("rng_cursor") or "")
    at = int(c) if c.isascii() and c.isdigit() and len(c) <= 7 else 0
    if seed is not None and rows and top < at:
        return False, len(rows), f"the newest rolls are missing: the ledger ends at draw {top}, the save is at {at}"
    return True, -1, f"{len(rows)} rolls verified: chain intact, {tail}"


def _esc(s: str) -> str:   # = export.esc (not imported: export will import this module)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def book_section(root, seed: int) -> str:
    """The story book's ledger page: the seed revealed, the commitment, every roll, the chain check. '' = no ledger."""
    text = _read(root)
    if text is None:
        return ""
    com, rows = parse(text)
    ok, _, msg = verify(root, seed)
    out = ['<section class="dice-ledger">\n<h2>Dice ledger</h2>\n',
           f"<p>Seed <code>{seed}</code> &middot; commitment <code>{_esc(com)}</code></p>\n",
           f'<p class="verify {"ok" if ok else "bad"}">{_esc(msg)}</p>\n',
           "<table>\n<tr><th>Turn</th><th>Cursor</th><th>Roll</th><th>Dice</th><th>Total</th><th>Outcome</th>"
           "<th>Hash</th></tr>\n"]
    for r in rows:
        c = (r + [""] * 8)[:8]
        turn = f"T{int(c[0]):04d}" if c[0].isascii() and c[0].isdigit() else c[0]
        out.append(f"<tr><td>{_esc(turn)}</td><td>{_esc(c[2])}</td><td>{_esc(c[3])}</td><td>{_esc(c[4])}</td>"
                   f"<td>{_esc(c[5])}</td><td>{_esc(c[6])}</td><td><code>{_esc(c[7])}</code></td></tr>\n")
    out.append("</table>\n<p>Check it yourself: commitment = sha256(<code>lorebound-dice/1:SEED</code>); each hash = "
               "sha256(<code>prev|turn|idx|roll|dice|total|outcome|cursor</code>), the first prev being the "
               "commitment; dice = Mulberry32(SEED) draws from the cursor, die = 1 + floor(u &times; 6 / 2<sup>32</sup>)."
               "</p>\n</section>\n")
    return "".join(out)


# ------------------------------------------------------------------ check (parity vectors shared with Rust)
def _scenario(case: dict, root) -> list:
    """Run one vector case into `root`; returns what the vectors pin."""
    for t in case["turns"]:
        outs = pipeline.roll_checks({"checks": t["checks"]}, case["seed"], t["cursor"])
        append(root, case["seed"], t["turn"], t["cursor"], outs)
    doc = (root / REL).read_text(encoding="utf-8")
    got = {"doc": doc, "verify": list(verify(root, case["seed"])), "verify_noseed": list(verify(root)),
           "verify_wrongseed": list(verify(root, case["seed"] ^ 1)), "book": book_section(root, case["seed"]),
           "tamper": []}
    for old, new in case["tamper"]:
        assert old in doc, old
        write_atomic(root / REL, doc.replace(old, new, 1))
        got["tamper"].append(list(verify(root, case["seed"])))
    write_atomic(root / REL, doc)
    return got


def check(write: bool = False) -> None:
    from ..core import store
    vp = DATA / "diceledger_vectors.json"
    v = json.loads(vp.read_text(encoding="utf-8"))
    v["commit"] = [[s, commit(s)] for s, _ in v["commit"]]
    a = v["entry"]["args"]
    v["entry"]["hash"] = entry(*a)
    with store.tempdir() as d:
        for case in v["cases"]:
            g = Path(d) / case["name"]
            g.mkdir()
            got = _scenario(case, g)
            if write:
                case["expect"] = got
            else:
                assert got == case["expect"], (case["name"], got)
        # the export -> import gate: the ledger is a save doc, so a game.db export + re-import keeps it verbatim
        case = v["cases"][0]
        g = Path(d) / "db"
        save = store.import_folder(Path(d) / case["name"], g)
        assert verify(save.root, case["seed"])[0]
        store.export(save, Path(d) / "out")
        back = store.import_folder(Path(d) / "out", Path(d) / "db2")
        assert (back.root / REL).read_text(encoding="utf-8") == case["expect"]["doc"]
        assert verify(back.root, case["seed"]) == tuple(case["expect"]["verify"])
        # appending through the store (VPath) chains on what is there
        outs = pipeline.roll_checks({"checks": case["turns"][0]["checks"]}, case["seed"], 99)
        assert append(back.root, case["seed"], 9, 99, outs) == len(outs) and verify(back.root, case["seed"])[0]
        assert append(back.root, case["seed"], 9, 99, []) == 0
    if write:
        vp.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        assert v == json.loads(vp.read_text(encoding="utf-8")), "commit/entry vectors drifted (run --write)"
    # no ledger: ok, nothing to show
    with store.tempdir() as d:
        assert verify(Path(d)) == (True, -1, "no dice ledger yet (no rolls)") and book_section(Path(d), 1) == ""
        g = Path(d) / "my-camp"
        g.mkdir()
        assert seed_of(g) == pipeline.seed_from("my-camp")
        (g / "CAMPAIGN.md").write_text("| field | value |\n|---|---|\n| rng_seed | 7 |\n", encoding="utf-8")
        assert seed_of(g) == pipeline.seed_from("7") == 839689206
    print("diceledger: ok" + (" (vectors written)" if write else ""))


if __name__ == "__main__":
    check("--write" in sys.argv)
