//! Board games: chess + checkers (English draughts) against NPCs (docs/features/board-games.md, Phase 3 wave 3.3).
//! Code = the rules (chess castling / en passant / promotion / mate / stalemate / 50-move / threefold / insufficient
//! material; checkers mandatory captures, multi-jumps, crowning ends the move, no-moves / 40-move / threefold),
//! move parsing (chess UCI or SAN, checkers square paths), FEN, stakes as Records coin ops, a practice entry.
//! AI = the opponent's voice and its move pick from move_list (npc_play; anything else falls back to bot_move, a
//! 0-2 ply material negamax with a seeded tie-break). Pure functions over the JSON game dict; no save tables.
//! Text + tuning: python/rpgtui/data/boardgames.json. Twin: python rpgtui/games/boardgames.py (data/boardgames_vectors.json).
#![allow(dead_code)] // integration wires the callers (board view + commands)
use serde_json::{json, Value};
use std::sync::OnceLock;

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/boardgames.json")).expect("boardgames.json"))
}

fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }

fn fill(t: &str, v: &[(&str, &str)]) -> String {
    let mut out = t.to_string();
    for (k, x) in v {
        out = out.replace(&format!("{{{k}}}"), x);
    }
    out
}

const FILES: &[u8; 8] = b"abcdefgh";
const KN: [(i32, i32); 8] = [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)];
const KG: [(i32, i32); 8] = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)];
const ROOK: [(i32, i32); 4] = [(1, 0), (0, 1), (-1, 0), (0, -1)];
const BISHOP: [(i32, i32); 4] = [(1, 1), (-1, 1), (-1, -1), (1, -1)];
const QUEEN: [(i32, i32); 8] = [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1)];

pub fn name(i: usize) -> String { format!("{}{}", FILES[i % 8] as char, i / 8 + 1) }

fn sq(t: &str) -> Option<usize> {
    let b = t.as_bytes();
    if b.len() < 2 || !(b'a'..=b'h').contains(&b[0]) || !(b'1'..=b'8').contains(&b[1]) {
        return None;
    }
    Some((b[0] - b'a') as usize + 8 * (b[1] - b'1') as usize)
}

fn at(f: i32, r: i32) -> Option<usize> {
    if (0..8).contains(&f) && (0..8).contains(&r) { Some((r * 8 + f) as usize) } else { None }
}

pub fn fnv(t: &str) -> u32 {
    let mut h: u32 = 0x811C9DC5;
    for b in t.bytes() {
        h = (h ^ b as u32).wrapping_mul(0x01000193);
    }
    h
}

/// One position of either game (checkers ignores castle / ep / full).
#[derive(Clone)]
struct Pos { chess: bool, b: [u8; 64], turn: u8, castle: String, ep: i32, half: i64, full: i64 }
/// (path: chess [from, to], checkers every landing square; promotion piece lowercase or 0)
type Mv = (Vec<usize>, u8);

// ---------------------------------------------------------------- chess

fn ch_parse(fen: &str) -> Option<Pos> {
    let p: Vec<&str> = fen.split_whitespace().collect();
    if p.len() < 4 {
        return None;
    }
    let rows: Vec<&str> = p[0].split('/').collect();
    if rows.len() != 8 || (p[1] != "w" && p[1] != "b") {
        return None;
    }
    let mut b = [b'.'; 64];
    for (k, row) in rows.iter().enumerate() {
        let mut f = 0usize;
        for c in row.bytes() {
            if c.is_ascii_digit() {
                f += (c - b'0') as usize;
            } else if b"PNBRQKpnbrqk".contains(&c) && f < 8 {
                b[(7 - k) * 8 + f] = c;
                f += 1;
            } else {
                return None;
            }
        }
        if f != 8 {
            return None;
        }
    }
    if b.iter().filter(|&&c| c == b'K').count() != 1 || b.iter().filter(|&&c| c == b'k').count() != 1 {
        return None;
    }
    let ep = if p[3] == "-" { -1 } else { sq(p[3])? as i32 };
    let half = if p.len() > 4 { p[4].parse().ok()? } else { 0 };
    let full = if p.len() > 5 { p[5].parse().ok()? } else { 1 };
    let castle = if p[2] == "-" { String::new() } else { p[2].to_string() };
    Some(Pos { chess: true, b, turn: p[1].as_bytes()[0], castle, ep, half, full })
}

fn to_fen(p: &Pos) -> String {
    if !p.chess {
        let rows: Vec<String> = (0..8).rev().map(|r| String::from_utf8_lossy(&p.b[r * 8..r * 8 + 8]).into_owned()).collect();
        return format!("{} {} {}", rows.join("/"), p.turn as char, p.half);
    }
    let mut rows = vec![];
    for r in (0..8).rev() {
        let (mut t, mut e) = (String::new(), 0);
        for f in 0..8 {
            let c = p.b[r * 8 + f];
            if c == b'.' {
                e += 1;
            } else {
                if e > 0 {
                    t += &e.to_string();
                }
                t.push(c as char);
                e = 0;
            }
        }
        if e > 0 {
            t += &e.to_string();
        }
        rows.push(t);
    }
    let ep = if p.ep >= 0 { name(p.ep as usize) } else { "-".to_string() };
    let castle = if p.castle.is_empty() { "-" } else { p.castle.as_str() };
    format!("{} {} {} {} {} {}", rows.join("/"), p.turn as char, castle, ep, p.half, p.full)
}

/// Square s is attacked by the white (true) / black side.
fn attacked(b: &[u8; 64], s: usize, white: bool) -> bool {
    let (f, r) = ((s % 8) as i32, (s / 8) as i32);
    let pc: &[u8; 6] = if white { b"PNBRQK" } else { b"pnbrqk" };
    let pr = if white { r - 1 } else { r + 1 };
    for df in [-1, 1] {
        if let Some(t) = at(f + df, pr) {
            if b[t] == pc[0] {
                return true;
            }
        }
    }
    for (offs, pce) in [(&KN, pc[1]), (&KG, pc[5])] {
        for &(df, dr) in offs.iter() {
            if let Some(t) = at(f + df, r + dr) {
                if b[t] == pce {
                    return true;
                }
            }
        }
    }
    for (dirs, a) in [(&ROOK, pc[3]), (&BISHOP, pc[2])] {
        for &(df, dr) in dirs.iter() {
            let (mut x, mut y) = (f + df, r + dr);
            while let Some(t) = at(x, y) {
                if b[t] != b'.' {
                    if b[t] == a || b[t] == pc[4] {
                        return true;
                    }
                    break;
                }
                x += df;
                y += dr;
            }
        }
    }
    false
}

fn king(p: &Pos) -> usize {
    let k = if p.turn == b'w' { b'K' } else { b'k' };
    p.b.iter().position(|&c| c == k).unwrap_or(0)
}

fn in_check(p: &Pos) -> bool { p.chess && attacked(&p.b, king(p), p.turn != b'w') }

fn ch_pseudo(p: &Pos) -> Vec<Mv> {
    let (b, white) = (&p.b, p.turn == b'w');
    let own = |c: u8| if white { c.is_ascii_uppercase() } else { c.is_ascii_lowercase() };
    let mut out: Vec<Mv> = vec![];
    for s in 0..64usize {
        let c = b[s];
        if c == b'.' || !own(c) {
            continue;
        }
        let (f, r, k) = ((s % 8) as i32, (s / 8) as i32, c.to_ascii_uppercase());
        match k {
            b'P' => {
                let (dd, last) = if white { (1i32, 7usize) } else { (-1, 0) };
                let promo = |t: usize, out: &mut Vec<Mv>| {
                    if t / 8 == last {
                        for x in *b"qrbn" {
                            out.push((vec![s, t], x));
                        }
                    } else {
                        out.push((vec![s, t], 0));
                    }
                };
                if let Some(t) = at(f, r + dd) {
                    if b[t] == b'.' {
                        promo(t, &mut out);
                        if r == (if white { 1 } else { 6 }) {
                            if let Some(t2) = at(f, r + 2 * dd) {
                                if b[t2] == b'.' {
                                    out.push((vec![s, t2], 0));
                                }
                            }
                        }
                    }
                }
                for df in [-1, 1] {
                    if let Some(t) = at(f + df, r + dd) {
                        if (b[t] != b'.' && !own(b[t])) || t as i32 == p.ep {
                            promo(t, &mut out);
                        }
                    }
                }
            }
            b'N' | b'K' => {
                for &(df, dr) in (if k == b'N' { &KN } else { &KG }).iter() {
                    if let Some(t) = at(f + df, r + dr) {
                        if b[t] == b'.' || !own(b[t]) {
                            out.push((vec![s, t], 0));
                        }
                    }
                }
            }
            _ => {
                let dirs: &[(i32, i32)] = if k == b'R' { &ROOK } else if k == b'B' { &BISHOP } else { &QUEEN };
                for &(df, dr) in dirs {
                    let (mut x, mut y) = (f + df, r + dr);
                    while let Some(t) = at(x, y) {
                        if b[t] == b'.' || !own(b[t]) {
                            out.push((vec![s, t], 0));
                        }
                        if b[t] != b'.' {
                            break;
                        }
                        x += df;
                        y += dr;
                    }
                }
            }
        }
    }
    let (h, kc, rc, qs) = if white { (4usize, b'K', b'R', 'Q') } else { (60, b'k', b'r', 'q') };
    if b[h] == kc && !attacked(b, h, !white) {
        if p.castle.contains(kc as char) && b[h + 1] == b'.' && b[h + 2] == b'.' && b[h + 3] == rc
            && !attacked(b, h + 1, !white) && !attacked(b, h + 2, !white) {
            out.push((vec![h, h + 2], 0));
        }
        if p.castle.contains(qs) && b[h - 1] == b'.' && b[h - 2] == b'.' && b[h - 3] == b'.' && b[h - 4] == rc
            && !attacked(b, h - 1, !white) && !attacked(b, h - 2, !white) {
            out.push((vec![h, h - 2], 0));
        }
    }
    out
}

/// Castling rights lost when this square is touched.
fn cr(sq: usize) -> &'static str {
    match sq { 4 => "KQ", 7 => "K", 0 => "Q", 60 => "kq", 63 => "k", 56 => "q", _ => "" }
}

fn ch_make(p: &Pos, m: &Mv) -> Pos {
    let (s, t, pr) = (m.0[0], m.0[1], m.1);
    let white = p.turn == b'w';
    let mut b = p.b;
    let (c, k) = (b[s], b[s].to_ascii_uppercase());
    let mut cap = b[t] != b'.';
    b[t] = c;
    b[s] = b'.';
    if k == b'P' && t as i32 == p.ep {
        b[if white { t - 8 } else { t + 8 }] = b'.';
        cap = true;
    }
    if pr != 0 {
        b[t] = if white { pr.to_ascii_uppercase() } else { pr };
    }
    if k == b'K' && (t as i32 - s as i32).abs() == 2 {
        let (rf, rt) = if t > s { (s + 3, s + 1) } else { (s - 4, s - 1) };
        b[rt] = b[rf];
        b[rf] = b'.';
    }
    let lost = format!("{}{}", cr(s), cr(t));
    let mut ep = -1;
    if k == b'P' && (t as i32 - s as i32).abs() == 16 {
        // ep square only when an enemy pawn could take (keeps repetition keys honest)
        let e = if white { b'p' } else { b'P' };
        if [-1, 1].iter().any(|df| at((t % 8) as i32 + df, (t / 8) as i32).map_or(false, |x| b[x] == e)) {
            ep = ((s + t) / 2) as i32;
        }
    }
    Pos {
        chess: true, b, turn: if white { b'b' } else { b'w' },
        castle: p.castle.chars().filter(|x| !lost.contains(*x)).collect(), ep,
        half: if k == b'P' || cap { 0 } else { p.half + 1 }, full: p.full + if white { 0 } else { 1 },
    }
}

fn ch_legal(p: &Pos) -> Vec<Mv> {
    let white = p.turn == b'w';
    let kc = if white { b'K' } else { b'k' };
    ch_pseudo(p).into_iter().filter(|m| {
        let nb = ch_make(p, m).b;
        let ks = nb.iter().position(|&c| c == kc).unwrap_or(0);
        !attacked(&nb, ks, !white)
    }).collect()
}

fn uci(m: &Mv) -> String {
    let mut t = name(m.0[0]) + &name(m.0[1]);
    if m.1 != 0 {
        t.push(m.1 as char);
    }
    t
}

fn san(p: &Pos, m: &Mv, ms: &[Mv], suffix: bool) -> String {
    let (s, t, pr) = (m.0[0], m.0[1], m.1);
    let k = p.b[s].to_ascii_uppercase();
    let mut out = if k == b'K' && (t as i32 - s as i32).abs() == 2 {
        (if t > s { "O-O" } else { "O-O-O" }).to_string()
    } else if k == b'P' {
        let cap = p.b[t] != b'.' || t as i32 == p.ep;
        let from = if cap { format!("{}x", FILES[s % 8] as char) } else { String::new() };
        let promo = if pr != 0 { format!("={}", pr.to_ascii_uppercase() as char) } else { String::new() };
        format!("{from}{}{promo}", name(t))
    } else {
        let others: Vec<usize> = ms.iter().filter(|o| o.0[1] == t && o.0[0] != s && p.b[o.0[0]] == p.b[s]).map(|o| o.0[0]).collect();
        let dis = if others.is_empty() {
            String::new()
        } else if others.iter().all(|o| o % 8 != s % 8) {
            (FILES[s % 8] as char).to_string()
        } else if others.iter().all(|o| o / 8 != s / 8) {
            (s / 8 + 1).to_string()
        } else {
            name(s)
        };
        format!("{}{dis}{}{}", k as char, if p.b[t] != b'.' { "x" } else { "" }, name(t))
    };
    if suffix {
        let nx = ch_make(p, m);
        if in_check(&nx) {
            out.push(if ch_legal(&nx).is_empty() { '#' } else { '+' });
        }
    }
    out
}

fn norm(t: &str) -> String {
    t.trim().replace('0', "O").replace(|c: char| c == '=' || c == 'x', "").trim_end_matches(|c: char| "+#!?".contains(c)).to_string()
}

fn ch_find(p: &Pos, text: &str) -> Option<Mv> {
    let ms = ch_legal(p);
    let u: String = text.trim().to_lowercase().chars().filter(|c| !"-x ".contains(*c)).collect();
    let ub = u.as_bytes();
    let uci_like = (ub.len() == 4 || ub.len() == 5)
        && (b'a'..=b'h').contains(&ub[0]) && (b'1'..=b'8').contains(&ub[1])
        && (b'a'..=b'h').contains(&ub[2]) && (b'1'..=b'8').contains(&ub[3])
        && (ub.len() == 4 || b"qrbn".contains(&ub[4]));
    if uci_like {
        let uq = format!("{u}q"); // a bare promotion = queen
        return ms.into_iter().find(|m| {
            let x = uci(m);
            x == u || x == uq
        });
    }
    let w = norm(text);
    if w.is_empty() {
        return None;
    }
    let hits: Vec<&Mv> = ms.iter().filter(|m| norm(&san(p, m, &ms, false)) == w).collect();
    if hits.len() == 1 { Some(hits[0].clone()) } else { None }
}

// ---------------------------------------------------------------- checkers
// a1 is dark; White men start on ranks 1-3 and move up, Black on ranks 6-8 and move down; Black moves first.

fn ck_parse(fen: &str) -> Option<Pos> {
    let p: Vec<&str> = fen.split_whitespace().collect();
    if p.len() != 3 {
        return None;
    }
    let rows: Vec<&str> = p[0].split('/').collect();
    if rows.len() != 8 || (p[1] != "w" && p[1] != "b")
        || rows.iter().any(|r| r.len() != 8 || r.bytes().any(|c| !b".bBwW".contains(&c))) {
        return None;
    }
    let half = p[2].parse().ok()?;
    let mut b = [b'.'; 64];
    for (i, x) in b.iter_mut().enumerate() {
        *x = rows[7 - i / 8].as_bytes()[i % 8];
    }
    Some(Pos { chess: false, b, turn: p[1].as_bytes()[0], castle: String::new(), ep: -1, half, full: 0 })
}

fn ck_dirs(c: u8) -> &'static [(i32, i32)] {
    match c {
        b'B' | b'W' => &BISHOP,
        b'w' => &[(1, 1), (-1, 1)],
        _ => &[(1, -1), (-1, -1)],
    }
}

fn ck_jump(b: &[u8; 64], c: u8, s: usize, path: &mut Vec<usize>, taken: &mut Vec<usize>, out: &mut Vec<Mv>) {
    let mut found = false;
    let man = c == b'w' || c == b'b';
    if !(man && s / 8 == (if c == b'w' { 7 } else { 0 })) {
        // a man crowned mid-jump: the move ends there
        let (f, r) = ((s % 8) as i32, (s / 8) as i32);
        for &(df, dr) in ck_dirs(c) {
            if let (Some(o), Some(t)) = (at(f + df, r + dr), at(f + 2 * df, r + 2 * dr)) {
                if b[o] != b'.' && b[o].to_ascii_lowercase() != c.to_ascii_lowercase() && !taken.contains(&o) && b[t] == b'.' {
                    found = true;
                    path.push(t);
                    taken.push(o);
                    ck_jump(b, c, t, path, taken, out);
                    path.pop();
                    taken.pop();
                }
            }
        }
    }
    if !found && path.len() > 1 {
        out.push((path.clone(), 0));
    }
}

fn ck_legal(p: &Pos) -> Vec<Mv> {
    let (mut jumps, mut steps): (Vec<Mv>, Vec<Mv>) = (vec![], vec![]);
    for s in 0..64usize {
        let c = p.b[s];
        if c.to_ascii_lowercase() != p.turn {
            continue;
        }
        let mut b2 = p.b;
        b2[s] = b'.';
        ck_jump(&b2, c, s, &mut vec![s], &mut vec![], &mut jumps);
        for &(df, dr) in ck_dirs(c) {
            if let Some(t) = at((s % 8) as i32 + df, (s / 8) as i32 + dr) {
                if p.b[t] == b'.' {
                    steps.push((vec![s, t], 0));
                }
            }
        }
    }
    if jumps.is_empty() { steps } else { jumps }
}

fn ck_make(p: &Pos, m: &Mv) -> Pos {
    let path = &m.0;
    let mut b = p.b;
    let (mut c, mut cap) = (b[path[0]], false);
    b[path[0]] = b'.';
    for w in path.windows(2) {
        if (w[1] as i32 - w[0] as i32).abs() > 9 {
            b[(w[0] + w[1]) / 2] = b'.';
            cap = true;
        }
    }
    let man = c.is_ascii_lowercase();
    let end = path[path.len() - 1];
    if (c == b'w' && end / 8 == 7) || (c == b'b' && end / 8 == 0) {
        c = c.to_ascii_uppercase();
    }
    b[end] = c;
    Pos {
        chess: false, b, turn: if p.turn == b'b' { b'w' } else { b'b' }, castle: String::new(), ep: -1,
        half: if cap || man { 0 } else { p.half + 1 }, full: 0,
    }
}

fn ck_san(m: &Mv) -> String {
    let sep = if (m.0[1] as i32 - m.0[0] as i32).abs() > 9 { "x" } else { "-" };
    m.0.iter().map(|&x| name(x)).collect::<Vec<_>>().join(sep)
}

/// "c3d4", "c3xe5xg7", "c3-d4" -> the squares (None unless it is 2+ squares with only - x : space between).
fn ck_squares(t: &str) -> Option<Vec<usize>> {
    let b = t.as_bytes();
    let (mut i, mut out) = (0, vec![]);
    loop {
        if i + 2 > b.len() || !(b'a'..=b'h').contains(&b[i]) || !(b'1'..=b'8').contains(&b[i + 1]) {
            return None;
        }
        out.push((b[i] - b'a') as usize + 8 * (b[i + 1] - b'1') as usize);
        i += 2;
        if i == b.len() {
            break;
        }
        while i < b.len() && b"-x: ".contains(&b[i]) {
            i += 1;
        }
    }
    if out.len() >= 2 { Some(out) } else { None }
}

fn ck_find(p: &Pos, text: &str) -> Option<Mv> {
    let sqs = ck_squares(&text.trim().to_lowercase())?;
    let ms = ck_legal(p);
    if let Some(m) = ms.iter().find(|m| m.0 == sqs) {
        return Some(m.clone());
    }
    let ends: Vec<&Mv> = ms.iter().filter(|m| sqs.len() == 2 && m.0[0] == sqs[0] && m.0[m.0.len() - 1] == sqs[1]).collect();
    if ends.len() == 1 { Some(ends[0].clone()) } else { None }
}

// ---------------------------------------------------------------- one interface over both games

fn legal_moves(p: &Pos) -> Vec<Mv> { if p.chess { ch_legal(p) } else { ck_legal(p) } }
fn make(p: &Pos, m: &Mv) -> Pos { if p.chess { ch_make(p, m) } else { ck_make(p, m) } }
fn mstr(p: &Pos, m: &Mv) -> String { if p.chess { uci(m) } else { m.0.iter().map(|&x| name(x)).collect() } }
fn readable(p: &Pos, m: &Mv, ms: &[Mv]) -> String { if p.chess { san(p, m, ms, true) } else { ck_san(m) } }
fn find(p: &Pos, text: &str) -> Option<Mv> { if p.chess { ch_find(p, text) } else { ck_find(p, text) } }
fn key(fen: &str, chess: bool) -> String { fen.split_whitespace().take(if chess { 4 } else { 2 }).collect::<Vec<_>>().join(" ") }
fn side_name(c: &str) -> String { d()["sides"][c].as_str().unwrap_or("").to_string() }

fn parse_pos(kind: &str, fen: &str) -> Option<Pos> { if kind == "chess" { ch_parse(fen) } else { ck_parse(fen) } }

/// The dict's position (a corrupt fen falls back to the start position instead of panicking).
fn pos(g: &Value) -> Pos {
    let kind = if g["game"] == "chess" { "chess" } else { "checkers" };
    parse_pos(kind, g["fen"].as_str().unwrap_or(""))
        .unwrap_or_else(|| parse_pos(kind, d()["start"][kind].as_str().unwrap_or("")).expect("start fen"))
}

/// Material, from the side to move.
fn eval(p: &Pos) -> i64 {
    let mut v = 0;
    for &c in p.b.iter().filter(|&&c| c != b'.') {
        v += if p.chess {
            d()["chess_values"][(c.to_ascii_uppercase() as char).to_string().as_str()].as_i64().unwrap_or(0)
                * if c.is_ascii_uppercase() { 1 } else { -1 }
        } else {
            d()["checkers_values"][if c.is_ascii_uppercase() { "king" } else { "man" }].as_i64().unwrap_or(0)
                * if c.to_ascii_lowercase() == b'w' { 1 } else { -1 }
        };
    }
    if p.turn == b'w' { v } else { -v }
}

/// A fresh game dict (fen None / "" = the standard start). -> the dict or {error}.
pub fn new_game(kind: &str, hero: &str, stake: i64, npc: &str, level: i64, fen: Option<&str>) -> Value {
    let Some(start) = d()["start"][kind].as_str() else {
        return json!({"error": fill(&s("err_kind"), &[("kind", kind)])});
    };
    let fen = fen.filter(|f| !f.is_empty()).unwrap_or(start);
    let Some(p) = parse_pos(kind, fen) else {
        return json!({"error": fill(&s("err_fen"), &[("fen", fen)])});
    };
    let f = to_fen(&p);
    let hero = if hero == "b" { "b" } else { "w" };
    json!({"game": kind, "fen": f, "history": [key(&f, p.chess)], "moves": [], "hero": hero,
           "stake": stake.max(0), "npc": npc, "level": level, "resigned": ""})
}

/// {over, winner w|b|"" (draw or ongoing), reason, turn, check}.
pub fn status(g: &Value) -> Value {
    let p = pos(g);
    let chk = in_check(&p);
    let turn = (p.turn as char).to_string();
    let mk = |over: bool, winner: &str, reason: &str| json!({"over": over, "winner": winner, "reason": reason, "turn": turn, "check": chk});
    let other = if p.turn == b'w' { "b" } else { "w" };
    let res = g["resigned"].as_str().unwrap_or("");
    if !res.is_empty() {
        return mk(true, if res == "w" { "b" } else { "w" }, "resigned");
    }
    if legal_moves(&p).is_empty() {
        if !p.chess || chk {
            return mk(true, other, if chk { "checkmate" } else { "no_moves" });
        }
        return mk(true, "", "stalemate");
    }
    let k = key(g["fen"].as_str().unwrap_or(""), p.chess);
    if g["history"].as_array().map_or(0, |a| a.iter().filter(|x| x.as_str() == Some(k.as_str())).count()) >= 3 {
        return mk(true, "", "threefold");
    }
    if p.chess {
        if p.half >= n("fifty_plies") {
            return mk(true, "", "fifty");
        }
        let rest: Vec<u8> = p.b.iter().copied().filter(|c| !b".Kk".contains(c)).collect();
        if rest.is_empty() || (rest.len() == 1 && b"NBnb".contains(&rest[0])) {
            return mk(true, "", "material");
        }
    } else if p.half >= n("checkers_draw_plies") {
        return mk(true, "", "no_progress");
    }
    mk(false, "", "")
}

fn over(g: &Value) -> bool { status(g)["over"] == true }

/// The side to move's legal moves, sorted ([] once the game is over).
pub fn legal(g: &Value) -> Vec<String> {
    if over(g) {
        return vec![];
    }
    let p = pos(g);
    let mut out: Vec<String> = legal_moves(&p).iter().map(|m| mstr(&p, m)).collect();
    out.sort();
    out
}

/// [[move, readable]] sorted by move: chess [uci, SAN], checkers [path, c3-d4 / c3xe5xg7]. For the AI's pick.
pub fn move_list(g: &Value) -> Vec<Vec<String>> {
    if over(g) {
        return vec![];
    }
    let p = pos(g);
    let ms = legal_moves(&p);
    let mut out: Vec<Vec<String>> = ms.iter().map(|m| vec![mstr(&p, m), readable(&p, m, &ms)]).collect();
    out.sort();
    out
}

/// A player's / the AI's move text -> the canonical legal move ("" = not a legal move).
pub fn parse(g: &Value, text: &str) -> String {
    let p = pos(g);
    find(&p, text).map(|m| mstr(&p, &m)).unwrap_or_default()
}

/// The side to move plays `text`. -> {game (the new dict), move, san, status, note} or {error}: nothing changed.
pub fn play(g: &Value, text: &str) -> Value {
    if over(g) {
        return json!({"error": s("err_over")});
    }
    let p = pos(g);
    let ms = legal_moves(&p);
    let Some(m) = find(&p, text) else {
        let mut some: Vec<String> = ms.iter().map(|m| mstr(&p, m)).collect();
        some.sort();
        let (cnt, few) = (some.len().to_string(), some.iter().take(8).cloned().collect::<Vec<_>>().join(", "));
        return json!({"error": fill(&s("err_move"), &[("text", text), ("n", cnt.as_str()), ("some", few.as_str())])});
    };
    let (rd, mv) = (readable(&p, &m, &ms), mstr(&p, &m));
    let f = to_fen(&make(&p, &m));
    let mut ng = g.clone();
    ng["fen"] = json!(f);
    if let Some(a) = ng["history"].as_array_mut() {
        a.push(json!(key(&f, p.chess)));
    }
    if let Some(a) = ng["moves"].as_array_mut() {
        a.push(json!(mv));
    }
    let s2 = status(&ng);
    let side = side_name(&(p.turn as char).to_string());
    let mut note = fill(&s("move_note"), &[("side", side.as_str()), ("san", rd.as_str())]);
    if s2["over"] == true {
        let w = s2["winner"].as_str().unwrap_or("");
        let reason = d()["reasons"][s2["reason"].as_str().unwrap_or("")].as_str().unwrap_or("");
        note += &fill(&s(if w.is_empty() { "over_draw" } else { "over_win" }), &[("side", side_name(w).as_str()), ("reason", reason)]);
    }
    json!({"game": ng, "move": mv, "san": rd, "status": s2, "note": note})
}

/// `side` (default: the hero) resigns -> the new dict (status: the other side wins).
pub fn resign(g: &Value, side: Option<&str>) -> Value {
    let mut ng = g.clone();
    ng["resigned"] = json!(side.filter(|x| !x.is_empty()).unwrap_or(g["hero"].as_str().unwrap_or("w")));
    ng
}

fn search(p: &Pos, dpt: i64) -> i64 {
    if dpt == 0 {
        return eval(p);
    }
    let ms = legal_moves(p);
    if ms.is_empty() {
        return if !p.chess || in_check(p) { -n("mate") } else { 0 };
    }
    ms.iter().map(|m| -search(&make(p, m), dpt - 1)).max().unwrap_or(0)
}

/// An NPC's / practice rank -> bot search depth (0 = seeded random legal move).
pub fn level_for(rank: i64) -> i64 {
    let lv = d()["levels"].as_array().cloned().unwrap_or_default();
    lv.iter().rev().find(|x| rank >= x[0].as_i64().unwrap_or(0)).or(lv.first()).and_then(|x| x[1].as_i64()).unwrap_or(0)
}

/// Code's own move: negamax to `level` plies (None = the game's level) on material; ties by fnv(seed:move).
/// "" when the game is over. ponytail: material-only eval, add piece-square tables if it plays too dumb.
pub fn bot_move(g: &Value, seed: i64, level: Option<i64>) -> String {
    if over(g) {
        return String::new();
    }
    let p = pos(g);
    let depth = level.unwrap_or_else(|| g["level"].as_i64().unwrap_or(1));
    // min of (the opponent's best score after m = -my score, seeded hash, move)
    legal_moves(&p).iter().map(|m| {
        let ms = mstr(&p, m);
        (if depth > 0 { search(&make(&p, m), depth - 1) } else { 0 }, fnv(&format!("{seed}:{ms}")), ms)
    }).min().map(|x| x.2).unwrap_or_default()
}

/// skillfx.md must-fix 5: a skill use's board op on the open game: act hint -> the best move for the side to play,
/// searched n plies deep (n clamped by the skill's envelope, at most the deepest level). Any other act -> {story}.
pub fn apply_system(g: Option<Value>, op: &Value, seed: u32) -> Value {
    if op["act"].as_str().unwrap_or("").trim().to_lowercase() != "hint" {
        return json!({"story": true});
    }
    let Some(g) = g.filter(|g| g.as_object().is_some_and(|o| !o.is_empty()) && !over(g)) else {
        return json!({"error": "No board game is open."});
    };
    let deepest = d()["levels"].as_array().and_then(|l| l.last()).and_then(|x| x[1].as_i64()).unwrap_or(1);
    let k = crate::power::skillfx::sys_n(op, &["n", "depth", "amount"], 1).min(deepest).max(1);
    let mv = bot_move(&g, seed as i64, Some(k));
    json!({"ops": [], "note": crate::power::skillfx::sys_text("sys_hint", &[("move", &mv), ("n", &k.to_string())])})
}

/// The NPC's turn: the AI's pick (the whole reply, else its first word that is a legal move) or, failing that,
/// bot_move. -> play() result + {fallback} (or {error} when over).
pub fn npc_play(g: &Value, ai_text: &str, seed: i64) -> Value {
    let mut cands = vec![ai_text.to_string()];
    cands.extend(ai_text.split_whitespace().map(String::from));
    for t in cands {
        let mv = parse(g, t.trim_matches(|c: char| ".,;:!?\"'()[]*`".contains(c)));
        if !mv.is_empty() {
            let mut r = play(g, &mv);
            r["fallback"] = json!(false);
            return r;
        }
    }
    let mv = bot_move(g, seed, None);
    if mv.is_empty() {
        return json!({"error": s("err_over")});
    }
    let mut r = play(g, &mv);
    let npc = match g["npc"].as_str() {
        Some(x) if !x.is_empty() => x.to_string(),
        _ => side_name(g["fen"].as_str().unwrap_or("").split_whitespace().nth(1).unwrap_or("")),
    };
    let note = r["note"].as_str().unwrap_or("").to_string() + &fill(&s("fallback_note"), &[("npc", npc.as_str())]);
    r["note"] = json!(note);
    r["fallback"] = json!(true);
    r
}

fn squares_in(t: &str) -> Vec<String> {
    let b = t.as_bytes();
    let (mut i, mut out) = (0, vec![]);
    while i + 1 < b.len() {
        if (b'a'..=b'h').contains(&b[i]) && (b'1'..=b'8').contains(&b[i + 1]) {
            out.push(t[i..i + 2].to_string());
            i += 2;
        } else {
            i += 1;
        }
    }
    out
}

/// Board view data: rows rank 8 -> 1 (8 chars: chess FEN letters, checkers b/B/w/W, '.' empty; dark squares are
/// (file + rank) even, a1 dark), flip (hero plays Black), last (squares of the last move), check (king square or "").
pub fn grid(g: &Value) -> Value {
    let p = pos(g);
    let last = g["moves"].as_array().and_then(|a| a.last()).and_then(|x| x.as_str()).map(squares_in).unwrap_or_default();
    let chk = if in_check(&p) { name(king(&p)) } else { String::new() };
    let rows: Vec<String> = (0..8).rev().map(|r| String::from_utf8_lossy(&p.b[r * 8..r * 8 + 8]).into_owned()).collect();
    json!({"rows": rows, "flip": g["hero"] == "b", "last": last, "check": chk, "turn": (p.turn as char).to_string()})
}

/// The board as text for the AI (rank labels + files).
pub fn board_text(g: &Value) -> String {
    let gr = grid(g);
    let rows: Vec<String> = gr["rows"].as_array().unwrap().iter().enumerate().map(|(i, r)| {
        let cells: Vec<String> = r.as_str().unwrap_or("").chars().map(|c| c.to_string()).collect();
        format!("{} {}", 8 - i, cells.join(" "))
    }).collect();
    format!("{}\n  a b c d e f g h", rows.join("\n"))
}

/// A finished game -> {outcome win|loss|draw (for the hero), ops (Records: the stake in coins), practice (one entry,
/// skill = the game), note} or {error}.
pub fn settle(g: &Value, coin_key: &str, actor: &str) -> Value {
    let st = status(g);
    if st["over"] != true {
        return json!({"error": s("err_not_over")});
    }
    let winner = st["winner"].as_str().unwrap_or("");
    let hero = g["hero"].as_str().unwrap_or("w");
    let outcome = if winner.is_empty() { "draw" } else if winner == hero { "win" } else { "loss" };
    let (stake, kind) = (g["stake"].as_i64().unwrap_or(0), g["game"].as_str().unwrap_or(""));
    let ops = if stake != 0 && !coin_key.is_empty() && outcome != "draw" {
        let delta = if outcome == "win" { stake } else { -stake };
        json!([{"op": "stat", "key": coin_key, "delta": delta,
                "why": fill(&s("settle_why"), &[("game", kind)])}])
    } else {
        json!([])
    };
    let first = g["history"][0].as_str().unwrap_or("").split_whitespace().nth(1).unwrap_or("w").to_string();
    let other = if first == "w" { "b" } else { "w" };
    let moves = g["moves"].as_array().map_or(0, |a| a.len());
    let hero_moves = (0..moves).filter(|i| (if i % 2 == 0 { first.as_str() } else { other }) == hero).count() as i64;
    let mins = n("practice_cap").min(n("practice_per_move") * hero_moves);
    let practice = if mins != 0 { json!([{"actor": actor, "skill": kind, "minutes": mins, "kind": "use"}]) } else { json!([]) };
    let stake_s = stake.to_string();
    let coin = if coin_key.is_empty() { "coins" } else { coin_key };
    let npc = g["npc"].as_str().filter(|x| !x.is_empty()).unwrap_or("the opponent");
    json!({"outcome": outcome, "ops": ops, "practice": practice,
           "note": fill(&s(&format!("settle_{outcome}")), &[("game", kind), ("stake", stake_s.as_str()), ("coin", coin), ("npc", npc)])})
}

pub fn perft(fen: &str, depth: u32, kind: &str) -> u64 {
    fn go(p: &Pos, dp: u32) -> u64 {
        let ms = legal_moves(p);
        if dp == 1 { ms.len() as u64 } else { ms.iter().map(|m| go(&make(p, m), dp - 1)).sum() }
    }
    parse_pos(kind, fen).map_or(0, |p| go(&p, depth))
}

// ---------------------------------------------------------------- tests (parity with boardgames.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/boardgames_vectors.json");

    fn st(x: &Value) -> &str { x.as_str().unwrap() }
    fn subset(r: &Value, keys: &[&str]) -> Value {
        let mut o = serde_json::Map::new();
        for k in keys {
            o.insert(k.to_string(), r.get(*k).cloned().unwrap_or(Value::Null));
        }
        Value::Object(o)
    }

    #[test]
    fn boardgames_perft() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["perft"].as_array().unwrap() {
            assert_eq!(perft(st(&c[1]), c[2].as_u64().unwrap() as u32, st(&c[0])), c[3].as_u64().unwrap(), "{c}");
        }
    }

    #[test]
    fn boardgames_bot_sense() {
        let g = new_game("chess", "w", 0, "", 2, Some("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"));
        assert_eq!(bot_move(&g, 3, None), "a1a8"); // mate in 1
        let g = new_game("chess", "w", 0, "", 1, Some("4k3/8/8/3q4/8/8/3R4/4K3 w - - 0 1"));
        assert_eq!(bot_move(&g, 9, None), "d2d5"); // free queen
    }

    #[test]
    fn boardgames_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let w = &v["want"];
        let pos_out: Vec<Value> = v["positions"].as_array().unwrap().iter().map(|c| {
            let g = new_game(st(&c[0]), "w", 0, "", 1, Some(st(&c[1])));
            json!({"fen": g["fen"], "legal": legal(&g), "list": move_list(&g), "status": status(&g), "grid": grid(&g)})
        }).collect();
        assert_eq!(json!(pos_out), w["positions"]);
        let parsed: Vec<String> = v["parse"].as_array().unwrap().iter()
            .map(|c| parse(&new_game(st(&c[0]), "w", 0, "", 1, Some(st(&c[1]))), st(&c[2]))).collect();
        assert_eq!(json!(parsed), w["parse"]);
        for (i, c) in v["games"].as_array().unwrap().iter().enumerate() {
            let mut g = new_game(st(&c[0]), st(&c[2]), 5, "npc:ada", 1, Some(st(&c[1])));
            let mut steps = vec![];
            for mv in c[3].as_array().unwrap() {
                let r = play(&g, st(mv));
                if r.get("error").is_some() {
                    steps.push(r);
                    continue;
                }
                g = r["game"].clone();
                steps.push(subset(&r, &["move", "san", "status", "note"]));
            }
            let got = json!({"steps": steps, "game": g, "grid": grid(&g), "board": board_text(&g),
                             "settle": settle(&g, "coins", "@protagonist")});
            assert_eq!(got, w["games"][i], "game {i}");
        }
        let bots: Vec<String> = v["bots"].as_array().unwrap().iter().map(|c| {
            bot_move(&new_game(st(&c[0]), "w", 0, "", c[2].as_i64().unwrap(), Some(st(&c[1]))), c[3].as_i64().unwrap(), None)
        }).collect();
        assert_eq!(json!(bots), w["bots"]);
        let npc: Vec<Value> = v["npc"].as_array().unwrap().iter().map(|c| {
            let g = new_game(st(&c[0]), "w", 0, "npc:ada", 2, Some(st(&c[1])));
            subset(&npc_play(&g, st(&c[2]), c[3].as_i64().unwrap()), &["move", "san", "note", "fallback", "error"])
        }).collect();
        assert_eq!(json!(npc), w["npc"]);
        assert_eq!(json!((0..7).map(level_for).collect::<Vec<_>>()), w["levels"]);
        let bad = json!([new_game("go", "w", 0, "", 1, None), new_game("chess", "w", 0, "", 1, Some("8/8 w - -")),
                         new_game("checkers", "w", 0, "", 1, Some("x b 0"))]);
        assert_eq!(bad, w["bad"]);
        let g = resign(&new_game("chess", "b", 3, "npc:ada", 1, None), None);
        assert_eq!(json!([status(&g), settle(&g, "coins", ""), settle(&new_game("chess", "w", 0, "", 1, None), "coins", "")]), w["settle"]);
    }
}
