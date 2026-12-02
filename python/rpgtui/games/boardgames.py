"""Board games: chess + checkers (English draughts) against NPCs (docs/features/board-games.md, Phase 3 wave 3.3).

Code = the rules: legal moves (chess castling / en passant / promotion; checkers mandatory captures, multi-jumps,
crowning ends the move), move parsing (chess UCI "e2e4" or SAN "Nf3"; checkers square paths "c3d4", "c3xe5xg7"),
status (mate / stalemate / 50-move / threefold / insufficient material; checkers no-moves / 40-move / threefold),
FEN serialisation, stakes as Records coin ops, a practice entry per game. A small built-in opponent (0-2 ply
material negamax, seeded tie-break) is the fallback and the "skill" of an NPC by rank.
AI = the opponent's voice AND its move choice: npc_play takes the AI's pick from move_list; anything else falls
back to bot_move. Pure functions over a JSON-able game dict {game, fen, history, moves, hero, stake, npc, level,
resigned}; no save tables (the caller keeps the dict). Text + tuning: data/boardgames.json.
Twin: rust/src/games/boardgames.rs (data/boardgames_vectors.json). Self-check: `python -m rpgtui.games.boardgames` (--regen).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

D = json.loads((Path(__file__).parent.parent / "data" / "boardgames.json").read_text(encoding="utf-8"))
FILES = "abcdefgh"
KN = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
KG = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
ROOK, BISHOP = ((1, 0), (0, 1), (-1, 0), (0, -1)), ((1, 1), (-1, 1), (-1, -1), (1, -1))
CR = {4: "KQ", 7: "K", 0: "Q", 60: "kq", 63: "k", 56: "q"}   # square -> castling rights lost when it is touched


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def name(i: int) -> str:
    return FILES[i % 8] + str(i // 8 + 1)


def _sq(n: str) -> int:
    return FILES.index(n[0]) + 8 * (int(n[1]) - 1)


def _at(f: int, r: int) -> int:
    return r * 8 + f if 0 <= f < 8 and 0 <= r < 8 else -1


def fnv(s: str) -> int:
    h = 0x811C9DC5
    for b in s.encode("utf-8"):
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


# ---------------------------------------------------------------- chess: pos = [board(64), turn, castle, ep, half, full]

def _ch_parse(fen: str) -> list:
    p = fen.split()
    b, rows = ["."] * 64, p[0].split("/")
    if len(rows) != 8 or len(p) < 4 or p[1] not in ("w", "b"):
        raise ValueError(fen)
    for k, row in enumerate(rows):
        f = 0
        for c in row:
            if c.isdigit():
                f += int(c)
            elif c in "PNBRQKpnbrqk" and f < 8:
                b[(7 - k) * 8 + f] = c
                f += 1
            else:
                raise ValueError(fen)
        if f != 8:
            raise ValueError(fen)
    if b.count("K") != 1 or b.count("k") != 1:
        raise ValueError(fen)
    return [b, p[1], "" if p[2] == "-" else p[2], -1 if p[3] == "-" else _sq(p[3]),
            int(p[4]) if len(p) > 4 else 0, int(p[5]) if len(p) > 5 else 1]


def _ch_fen(p: list) -> str:
    rows = []
    for r in range(7, -1, -1):
        s, e = "", 0
        for f in range(8):
            c = p[0][r * 8 + f]
            if c == ".":
                e += 1
            else:
                s, e = s + (str(e) if e else "") + c, 0
        rows.append(s + (str(e) if e else ""))
    return f"{'/'.join(rows)} {p[1]} {p[2] or '-'} {name(p[3]) if p[3] >= 0 else '-'} {p[4]} {p[5]}"


def _attacked(b: list, s: int, white: bool) -> bool:
    """Square s is attacked by the white (True) / black side."""
    f, r = s % 8, s // 8
    P, N, B, R, Q, K = "PNBRQK" if white else "pnbrqk"
    for df in (-1, 1):
        t = _at(f + df, r - 1 if white else r + 1)
        if t >= 0 and b[t] == P:
            return True
    for offs, pc in ((KN, N), (KG, K)):
        for df, dr in offs:
            t = _at(f + df, r + dr)
            if t >= 0 and b[t] == pc:
                return True
    for dirs, pcs in ((ROOK, (R, Q)), (BISHOP, (B, Q))):
        for df, dr in dirs:
            x, y = f + df, r + dr
            while 0 <= x < 8 and 0 <= y < 8:
                c = b[y * 8 + x]
                if c != ".":
                    if c in pcs:
                        return True
                    break
                x, y = x + df, y + dr
    return False


def _in_check(p: list) -> bool:
    w = p[1] == "w"
    return _attacked(p[0], p[0].index("K" if w else "k"), not w)


def _ch_pseudo(p: list) -> list:
    b, white = p[0], p[1] == "w"
    own = str.isupper if white else str.islower
    out = []
    for s in range(64):
        c = b[s]
        if c == "." or not own(c):
            continue
        f, r, k = s % 8, s // 8, c.upper()
        if k == "P":
            d, last = (1, 7) if white else (-1, 0)
            promo = lambda t: [(s, t, x) for x in "qrbn"] if t // 8 == last else [(s, t, "")]   # noqa: E731
            t = _at(f, r + d)
            if t >= 0 and b[t] == ".":
                out += promo(t)
                t2 = _at(f, r + 2 * d)
                if r == (1 if white else 6) and b[t2] == ".":
                    out.append((s, t2, ""))
            for df in (-1, 1):
                t = _at(f + df, r + d)
                if t >= 0 and ((b[t] != "." and not own(b[t])) or t == p[3]):
                    out += promo(t)
        elif k in "NK":
            for df, dr in KN if k == "N" else KG:
                t = _at(f + df, r + dr)
                if t >= 0 and (b[t] == "." or not own(b[t])):
                    out.append((s, t, ""))
        else:
            for df, dr in ROOK if k == "R" else BISHOP if k == "B" else ROOK + BISHOP:
                x, y = f + df, r + dr
                while 0 <= x < 8 and 0 <= y < 8:
                    t = y * 8 + x
                    if b[t] == "." or not own(b[t]):
                        out.append((s, t, ""))
                    if b[t] != ".":
                        break
                    x, y = x + df, y + dr
    h, K, R = (4, "K", "R") if white else (60, "k", "r")
    if b[h] == K and not _attacked(b, h, not white):
        if K in p[2] and b[h + 1] == b[h + 2] == "." and b[h + 3] == R and \
                not _attacked(b, h + 1, not white) and not _attacked(b, h + 2, not white):
            out.append((h, h + 2, ""))
        if ("Q" if white else "q") in p[2] and b[h - 1] == b[h - 2] == b[h - 3] == "." and b[h - 4] == R and \
                not _attacked(b, h - 1, not white) and not _attacked(b, h - 2, not white):
            out.append((h, h - 2, ""))
    return out


def _ch_make(p: list, m: tuple) -> list:
    s, t, pr = m
    b, white = p[0][:], p[1] == "w"
    c, k = b[s], b[s].upper()
    cap = b[t] != "."
    b[t], b[s] = c, "."
    if k == "P" and t == p[3]:
        b[t - 8 if white else t + 8], cap = ".", True
    if pr:
        b[t] = pr.upper() if white else pr
    if k == "K" and abs(t - s) == 2:
        rf, rt = (s + 3, s + 1) if t > s else (s - 4, s - 1)
        b[rt], b[rf] = b[rf], "."
    lost = CR.get(s, "") + CR.get(t, "")
    ep = -1
    if k == "P" and abs(t - s) == 16:   # ep square only when an enemy pawn could take (keeps repetition keys honest)
        e = "p" if white else "P"
        if any(_at(t % 8 + df, t // 8) >= 0 and b[_at(t % 8 + df, t // 8)] == e for df in (-1, 1)):
            ep = (s + t) // 2
    return [b, "b" if white else "w", "".join(x for x in p[2] if x not in lost), ep,
            0 if k == "P" or cap else p[4] + 1, p[5] + (0 if white else 1)]


def _ch_legal(p: list) -> list:
    out = []
    for m in _ch_pseudo(p):
        n = _ch_make(p, m)
        w = p[1] == "w"
        if not _attacked(n[0], n[0].index("K" if w else "k"), not w):
            out.append(m)
    return out


def _uci(m: tuple) -> str:
    return name(m[0]) + name(m[1]) + m[2]


def _san(p: list, m: tuple, ms: list, suffix: bool = True) -> str:
    s, t, pr = m
    b, k = p[0], p[0][s].upper()
    if k == "K" and abs(t - s) == 2:
        out = "O-O" if t > s else "O-O-O"
    elif k == "P":
        cap = b[t] != "." or t == p[3]
        out = (FILES[s % 8] + "x" if cap else "") + name(t) + ("=" + pr.upper() if pr else "")
    else:
        others = [o[0] for o in ms if o[1] == t and o[0] != s and b[o[0]] == b[s]]
        dis = "" if not others else FILES[s % 8] if all(o % 8 != s % 8 for o in others) else \
            str(s // 8 + 1) if all(o // 8 != s // 8 for o in others) else name(s)
        out = k + dis + ("x" if b[t] != "." else "") + name(t)
    if suffix:
        n = _ch_make(p, m)
        if _in_check(n):
            out += "+" if _ch_legal(n) else "#"
    return out


def _norm(s: str) -> str:
    return s.strip().replace("0", "O").replace("=", "").replace("x", "").rstrip("+#!?")


def _ch_find(p: list, text: str):
    ms = _ch_legal(p)
    u = re.sub(r"[-x ]", "", text.strip().lower())
    if re.fullmatch(r"[a-h][1-8][a-h][1-8][qrbn]?", u):
        return next((m for m in ms if _uci(m) in (u, u + "q")), None)   # a bare promotion = queen
    w = _norm(text)
    hits = [m for m in ms if _norm(_san(p, m, ms, False)) == w] if w else []
    return hits[0] if len(hits) == 1 else None


# ---------------------------------------------------------------- checkers: pos = [board(64), turn, half]
# a1 is dark; White men start on ranks 1-3 and move up, Black on ranks 6-8 and move down; Black moves first.

def _ck_parse(fen: str) -> list:
    rows, turn, half = fen.split()
    rows = rows.split("/")
    if len(rows) != 8 or turn not in ("w", "b") or any(len(r) != 8 or set(r) - set(".bBwW") for r in rows):
        raise ValueError(fen)
    return [[rows[7 - i // 8][i % 8] for i in range(64)], turn, int(half)]


def _ck_fen(p: list) -> str:
    return "/".join("".join(p[0][r * 8:r * 8 + 8]) for r in range(7, -1, -1)) + f" {p[1]} {p[2]}"


def _ck_dirs(c: str) -> tuple:
    return BISHOP if c in "BW" else ((1, 1), (-1, 1)) if c == "w" else ((1, -1), (-1, -1))


def _ck_jump(b: list, c: str, s: int, path: list, taken: list, out: list) -> None:
    found = False
    if not (c in "wb" and s // 8 == (7 if c == "w" else 0)):   # a man crowned mid-jump: the move ends there
        for df, dr in _ck_dirs(c):
            o, t = _at(s % 8 + df, s // 8 + dr), _at(s % 8 + 2 * df, s // 8 + 2 * dr)
            if t >= 0 and b[o] != "." and b[o].lower() != c.lower() and o not in taken and b[t] == ".":
                found = True
                _ck_jump(b, c, t, path + [t], taken + [o], out)
    if not found and len(path) > 1:
        out.append(path)


def _ck_legal(p: list) -> list:
    b, jumps, steps = p[0], [], []
    for s in range(64):
        c = b[s]
        if c.lower() != p[1]:
            continue
        b2 = b[:]
        b2[s] = "."
        _ck_jump(b2, c, s, [s], [], jumps)
        for df, dr in _ck_dirs(c):
            t = _at(s % 8 + df, s // 8 + dr)
            if t >= 0 and b[t] == ".":
                steps.append([s, t])
    return jumps or steps


def _ck_make(p: list, path: list) -> list:
    b = p[0][:]
    c, cap = b[path[0]], False
    b[path[0]] = "."
    for a, z in zip(path, path[1:]):
        if abs(z - a) > 9:
            b[(a + z) // 2], cap = ".", True
    man = c.islower()
    if c == "w" and path[-1] // 8 == 7 or c == "b" and path[-1] // 8 == 0:
        c = c.upper()
    b[path[-1]] = c
    return [b, "w" if p[1] == "b" else "b", 0 if cap or man else p[2] + 1]


def _ck_str(m: list) -> str:
    return "".join(name(x) for x in m)


def _ck_san(m: list) -> str:
    return ("x" if abs(m[1] - m[0]) > 9 else "-").join(name(x) for x in m)


def _ck_find(p: list, text: str):
    t = text.strip().lower()
    if not re.fullmatch(r"[a-h][1-8](?:[-x: ]*[a-h][1-8])+", t):
        return None
    sq = [_sq(x) for x in re.findall(r"[a-h][1-8]", t)]
    ms = _ck_legal(p)
    hit = next((m for m in ms if m == sq), None)
    ends = [m for m in ms if len(sq) == 2 and [m[0], m[-1]] == sq]
    return hit or (ends[0] if len(ends) == 1 else None)


# ---------------------------------------------------------------- one interface over both games

def _pos(g: dict) -> list:
    return (_ch_parse if g["game"] == "chess" else _ck_parse)(g["fen"])


def _legal(kind: str, p: list) -> list:
    return _ch_legal(p) if kind == "chess" else _ck_legal(p)


def _make(kind: str, p: list, m) -> list:
    return _ch_make(p, m) if kind == "chess" else _ck_make(p, m)


def _mstr(kind: str, m) -> str:
    return _uci(m) if kind == "chess" else _ck_str(m)


def _key(kind: str, fen: str) -> str:
    return " ".join(fen.split()[:4 if kind == "chess" else 2])


def _eval(kind: str, p: list) -> int:
    """Material, from the side to move."""
    if kind == "chess":
        v = sum(D["chess_values"][c.upper()] * (1 if c.isupper() else -1) for c in p[0] if c != ".")
    else:
        cv = D["checkers_values"]
        v = sum(cv["king" if c.isupper() else "man"] * (1 if c.lower() == "w" else -1) for c in p[0] if c != ".")
    return v if p[1] == "w" else -v


def new_game(kind: str, hero: str = "w", stake: int = 0, npc: str = "", level: int = 1, fen: str | None = None) -> dict:
    """A fresh game dict (fen = a custom start). -> the dict or {error}."""
    if kind not in D["start"]:
        return {"error": _fill(D["err_kind"], {"kind": kind})}
    fen = fen or D["start"][kind]
    try:
        p = (_ch_parse if kind == "chess" else _ck_parse)(fen)
    except (ValueError, IndexError):
        return {"error": _fill(D["err_fen"], {"fen": fen})}
    fen = _ch_fen(p) if kind == "chess" else _ck_fen(p)
    return {"game": kind, "fen": fen, "history": [_key(kind, fen)], "moves": [], "hero": "b" if hero == "b" else "w",
            "stake": max(0, int(stake)), "npc": npc, "level": level, "resigned": ""}


def status(g: dict) -> dict:
    """{over, winner w|b|'' (draw or ongoing), reason, turn, check}."""
    kind, p = g["game"], _pos(g)
    chk = kind == "chess" and _in_check(p)
    st = {"over": True, "winner": "", "reason": "", "turn": p[1], "check": chk}
    if g.get("resigned"):
        return {**st, "winner": "b" if g["resigned"] == "w" else "w", "reason": "resigned"}
    if not _legal(kind, p):
        if kind == "checkers" or chk:
            return {**st, "winner": "b" if p[1] == "w" else "w", "reason": "checkmate" if chk else "no_moves"}
        return {**st, "reason": "stalemate"}
    if g["history"].count(_key(kind, g["fen"])) >= 3:
        return {**st, "reason": "threefold"}
    if kind == "chess":
        if p[4] >= D["fifty_plies"]:
            return {**st, "reason": "fifty"}
        rest = [c for c in p[0] if c not in ".Kk"]
        if not rest or len(rest) == 1 and rest[0] in "NBnb":
            return {**st, "reason": "material"}
    elif p[2] >= D["checkers_draw_plies"]:
        return {**st, "reason": "no_progress"}
    return {**st, "over": False}


def legal(g: dict) -> list[str]:
    """The side to move's legal moves, sorted ([] once the game is over)."""
    return [] if status(g)["over"] else sorted(_mstr(g["game"], m) for m in _legal(g["game"], _pos(g)))


def move_list(g: dict) -> list[list[str]]:
    """[[move, readable]] sorted by move: chess [uci, SAN], checkers [path, c3-d4 / c3xe5xg7]. For the AI's pick."""
    if status(g)["over"]:
        return []
    kind, p = g["game"], _pos(g)
    ms = _legal(kind, p)
    return sorted([_mstr(kind, m), _san(p, m, ms) if kind == "chess" else _ck_san(m)] for m in ms)


def parse(g: dict, text: str) -> str:
    """A player's / the AI's move text -> the canonical legal move ('' = not a legal move)."""
    kind, p = g["game"], _pos(g)
    m = (_ch_find if kind == "chess" else _ck_find)(p, text or "")
    return _mstr(kind, m) if m else ""


def play(g: dict, text: str) -> dict:
    """The side to move plays `text`. -> {game (the new dict), move, san, status, note} or {error}: nothing changed."""
    st = status(g)
    if st["over"]:
        return {"error": D["err_over"]}
    kind, p = g["game"], _pos(g)
    ms = _legal(kind, p)
    m = (_ch_find if kind == "chess" else _ck_find)(p, text or "")
    if m is None:
        some = sorted(_mstr(kind, x) for x in ms)
        return {"error": _fill(D["err_move"], {"text": text, "n": len(some), "some": ", ".join(some[:8])})}
    san = _san(p, m, ms) if kind == "chess" else _ck_san(m)
    n = _make(kind, p, m)
    fen = _ch_fen(n) if kind == "chess" else _ck_fen(n)
    ng = {**g, "fen": fen, "history": g["history"] + [_key(kind, fen)], "moves": g["moves"] + [_mstr(kind, m)]}
    s2 = status(ng)
    note = _fill(D["move_note"], {"side": D["sides"][p[1]], "san": san})
    if s2["over"]:
        note += _fill(D["over_win"] if s2["winner"] else D["over_draw"],
                      {"side": D["sides"].get(s2["winner"], ""), "reason": D["reasons"][s2["reason"]]})
    return {"game": ng, "move": _mstr(kind, m), "san": san, "status": s2, "note": note}


def resign(g: dict, side: str | None = None) -> dict:
    """`side` (default: the hero) resigns -> the new dict (status: the other side wins)."""
    return {**g, "resigned": side or g["hero"]}


def _search(kind: str, p: list, d: int) -> int:
    if d == 0:
        return _eval(kind, p)
    ms = _legal(kind, p)
    if not ms:
        return -D["mate"] if kind == "checkers" or _in_check(p) else 0
    return max(-_search(kind, _make(kind, p, m), d - 1) for m in ms)


def level_for(rank: int) -> int:
    """An NPC's / practice rank -> bot search depth (0 = seeded random legal move)."""
    return next((lv for lo, lv in reversed(D["levels"]) if rank >= lo), D["levels"][0][1])


def bot_move(g: dict, seed: int, level: int | None = None) -> str:
    """Code's own move: negamax to `level` plies (default the game's level, max 2 in practice) on material; ties by
    fnv(seed:move). '' when the game is over. ponytail: material-only eval, add piece-square tables if it plays too dumb."""
    if status(g)["over"]:
        return ""
    kind, p = g["game"], _pos(g)
    depth = g["level"] if level is None else level
    # min of (the opponent's best score after m = -my score, seeded hash, move)
    return min((_search(kind, _make(kind, p, m), depth - 1) if depth > 0 else 0, fnv(f"{seed}:{_mstr(kind, m)}"),
                _mstr(kind, m)) for m in _legal(kind, p))[2]


def apply_system(g: dict | None, op: dict, seed: int) -> dict:
    """skillfx.md must-fix 5: a skill use's board op on the open game: act hint -> the best move for the side to play,
    searched n plies deep (n clamped by the skill's envelope, at most the deepest level). Any other act -> {story}."""
    if str(op.get("act") or "").strip().lower() != "hint":
        return {"story": True}
    if not g or status(g)["over"]:
        return {"error": "No board game is open."}
    from ..power import skillfx
    n = max(1, min(skillfx.sys_n(op, "n", "depth", "amount"), D["levels"][-1][1]))
    return {"ops": [], "note": skillfx.sys_text("sys_hint", {"move": bot_move(g, seed, n), "n": n})}


def npc_play(g: dict, ai_text: str, seed: int) -> dict:
    """The NPC's turn: the AI's pick (the whole reply, else its first word that is a legal move) or, failing that,
    bot_move. -> play() result + {fallback} (or {error} when over)."""
    for t in [ai_text or ""] + (ai_text or "").split():
        mv = parse(g, t.strip(".,;:!?\"'()[]*`"))
        if mv:
            return {**play(g, mv), "fallback": False}
    mv = bot_move(g, seed)
    if not mv:
        return {"error": D["err_over"]}
    r = play(g, mv)
    r["note"] += _fill(D["fallback_note"], {"npc": g["npc"] or D["sides"][g["fen"].split()[1]]})
    return {**r, "fallback": True}


def grid(g: dict) -> dict:
    """Board view data: rows rank 8 -> 1 (8 chars each: chess FEN letters, checkers b/B/w/W, '.' empty; dark squares
    are (file + rank) even, a1 dark), flip (hero plays Black: draw rank 1 on top), last (squares of the last move),
    check (the king in check's square or '')."""
    kind, p = g["game"], _pos(g)
    last = re.findall(r"[a-h][1-8]", g["moves"][-1]) if g["moves"] else []
    chk = name(p[0].index("K" if p[1] == "w" else "k")) if kind == "chess" and _in_check(p) else ""
    return {"rows": ["".join(p[0][r * 8:r * 8 + 8]) for r in range(7, -1, -1)], "flip": g["hero"] == "b",
            "last": last, "check": chk, "turn": p[1]}


def board_text(g: dict) -> str:
    """The board as text for the AI (rank labels + files)."""
    rows = grid(g)["rows"]
    return "\n".join(f"{8 - i} {' '.join(r)}" for i, r in enumerate(rows)) + "\n  " + " ".join(FILES)


def settle(g: dict, coin_key: str = "", actor: str = "") -> dict:
    """A finished game -> {outcome win|loss|draw (for the hero), ops (Records: the stake in coins), practice (one
    entry, skill = the game), note} or {error}."""
    st = status(g)
    if not st["over"]:
        return {"error": D["err_not_over"]}
    outcome = "draw" if not st["winner"] else "win" if st["winner"] == g["hero"] else "loss"
    stake, kind = g["stake"], g["game"]
    ops = [{"op": "stat", "key": coin_key, "delta": stake if outcome == "win" else -stake,
            "why": _fill(D["settle_why"], {"game": kind})}] if stake and coin_key and outcome != "draw" else []
    first = g["history"][0].split()[1]
    hero_moves = sum(1 for i in range(len(g["moves"])) if (first if i % 2 == 0 else "wb".replace(first, "")) == g["hero"])
    mins = min(D["practice_cap"], D["practice_per_move"] * hero_moves)
    return {"outcome": outcome, "ops": ops,
            "practice": [{"actor": actor, "skill": kind, "minutes": mins, "kind": "use"}] if mins else [],
            "note": _fill(D["settle_" + outcome], {"game": kind, "stake": stake, "coin": coin_key or "coins",
                                                    "npc": g["npc"] or "the opponent"})}


def perft(fen: str, depth: int, kind: str = "chess") -> int:
    p = (_ch_parse if kind == "chess" else _ck_parse)(fen)

    def go(p, d):
        ms = _legal(kind, p)
        return len(ms) if d == 1 else sum(go(_make(kind, p, m), d - 1) for m in ms)
    return go(p, depth)


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "boardgames_vectors.json"


def _run(v: dict) -> dict:
    got = {"positions": [], "parse": [], "games": [], "bots": [], "settle": [], "npc": []}
    for kind, fen in v["positions"]:
        g = new_game(kind, fen=fen)
        got["positions"].append({"fen": g["fen"], "legal": legal(g), "list": move_list(g), "status": status(g),
                                 "grid": grid(g)})
    for kind, fen, text in v["parse"]:
        got["parse"].append(parse(new_game(kind, fen=fen), text))
    for kind, fen, hero, moves in v["games"]:
        g, out = new_game(kind, hero, 5, "npc:ada", 1, fen or None), []
        for mv in moves:
            r = play(g, mv)
            if "error" in r:
                out.append(r)
                continue
            g = r["game"]
            out.append({k: r[k] for k in ("move", "san", "status", "note")})
        got["games"].append({"steps": out, "game": g, "grid": grid(g), "board": board_text(g),
                             "settle": settle(g, "coins", "@protagonist")})
    for kind, fen, level, seed in v["bots"]:
        got["bots"].append(bot_move(new_game(kind, fen=fen, level=level), seed))
    for kind, fen, ai, seed in v["npc"]:
        r = npc_play(new_game(kind, "w", 0, "npc:ada", 2, fen or None), ai, seed)
        got["npc"].append({k: r.get(k) for k in ("move", "san", "note", "fallback", "error")})
    got["levels"] = [level_for(r) for r in range(7)]
    got["bad"] = [new_game("go"), new_game("chess", fen="8/8 w - -"), new_game("checkers", fen="x b 0")]
    g = resign(new_game("chess", "b", 3, "npc:ada"))
    got["settle"] = [status(g), settle(g, "coins"), settle(new_game("chess"), "coins")]
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for kind, fen, depth, want in v["perft"]:
        assert perft(fen, depth, kind) == want, (fen, depth, perft(fen, depth, kind), want)
    assert bot_move(new_game("chess", fen="6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", level=2), 3) == "a1a8"   # mate in 1
    assert bot_move(new_game("chess", fen="4k3/8/8/3q4/8/8/3R4/4K3 w - - 0 1", level=1), 9) == "d2d5"   # free queen
    got = _run(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("boardgames vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    print("boardgames check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
