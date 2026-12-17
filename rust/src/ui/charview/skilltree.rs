//! SKILL TREE chain-merge canvas: twin of python/rpgtui/ui/skilltree.py (wrap2, pips, chains, chain_edges,
//! layout, tree_grid), the cast window, the HERO / NODE / FUSION panels, the Grimoire map and the screen (`Screen`)
//! that charview.rs shows for Kind::Skills (docs/features/ui-merchant-skilltree-design.md 2.2 + section 7).

use crate::items::charsheet::{self, Node, Sheet};
use crate::ui::hud::trunc;
use crate::ui::theme::Theme;
use ratatui::prelude::*;
use serde_json::{json, Value};
use std::collections::HashMap;

pub const NODE_W: (usize, usize) = (19, 15); // node box cols (>= 100 / < 100)
pub const NH: usize = 5;
const GAP_X: usize = 1;
const GAP_Y: usize = 2;
const LANE_GAP: usize = 1;
const TOP: usize = 3;
const PIPS: i64 = 5;
const N_: u8 = 1;
const E_: u8 = 2;
const S_: u8 = 4;
const W_: u8 = 8;
// ponytail: Theme has no "good" colour yet; plain green until one is added.
const GOOD: Color = Color::Green;

/// A cell grid of chars + styles (Python `Grid`).
pub struct Grid { pub w: usize, pub h: usize, pub ch: Vec<Vec<char>>, pub st: Vec<Vec<Style>> }

impl Grid {
    pub fn new(w: usize, h: usize) -> Grid {
        let (w, h) = (w.max(1), h.max(1));
        Grid { w, h, ch: vec![vec![' '; w]; h], st: vec![vec![Style::default(); w]; h] }
    }
    pub fn put(&mut self, x: i64, y: i64, s: &str, st: Style) {
        for (k, c) in s.chars().enumerate() {
            let xx = x + k as i64;
            if xx >= 0 && (xx as usize) < self.w && y >= 0 && (y as usize) < self.h {
                self.ch[y as usize][xx as usize] = c;
                self.st[y as usize][xx as usize] = st;
            }
        }
    }
}

fn mask_char(m: u8) -> char {
    match m { 1 | 4 | 5 => '│', 2 | 8 | 10 => '─', 6 => '╭', 12 => '╮', 3 => '╰', 9 => '╯', 7 => '├', 13 => '┤',
              14 => '┬', 11 => '┴', _ => '┼' }
}

/// textwrap.wrap(s, w): greedy words, long words broken.
fn wrap(s: &str, w: usize) -> Vec<String> {
    let w = w.max(1);
    let mut out: Vec<String> = vec![];
    let mut cur = String::new();
    for word in s.split_whitespace() {
        let mut word: Vec<char> = word.chars().collect();
        loop {
            let cl = cur.chars().count();
            let room = if cl == 0 { w } else { w.saturating_sub(cl + 1) };
            if word.len() <= room {
                if cl > 0 { cur.push(' '); }
                cur.extend(word.iter());
                break;
            }
            if cl > 0 { out.push(std::mem::take(&mut cur)); continue; }
            out.push(word[..w].iter().collect());
            word = word[w..].to_vec();
        }
    }
    if !cur.is_empty() { out.push(cur); }
    out
}

/// A node name on at most 2 lines of w cols (the rest ends in …).
pub fn wrap2(name: &str, w: usize) -> (String, String) {
    let ls = wrap(name, w);
    match ls.len() {
        0 => (String::new(), String::new()),
        1 => (ls[0].clone(), String::new()),
        _ => (ls[0].clone(), trunc(&ls[1..].join(" "), w)),
    }
}

pub fn pips(rank: i64) -> String {
    let r = rank.clamp(0, PIPS) as usize;
    "◆".repeat(r) + &"◇".repeat(PIPS as usize - r)
}

/// owned | affordable | available | locked (views.node_state).
pub fn node_state(sh: &Sheet, n: &Node) -> &'static str {
    if n.status == "owned" { "owned" }
    else if n.status == "available" { if charsheet::affordable(sh, n) { "affordable" } else { "available" } }
    else { "locked" }
}

/// views.find_node: exact id, then same chain at the needed tier, else none.
pub fn find_node(tree: &[Node], rid: &str, need: Option<i64>) -> Option<usize> {
    let low = rid.to_lowercase();
    tree.iter().position(|n| n.node.to_lowercase() == low).or_else(|| {
        let base = low.split('@').next().unwrap_or("").to_string();
        need.and_then(|t| tree.iter().position(|n| n.node.to_lowercase().split('@').next() == Some(base.as_str()) && n.tier == t))
    })
}

#[derive(Clone, Debug)]
pub struct Chain {
    pub key: String, pub idx: Vec<usize>, pub name: String, pub branch: String, pub tier: i64,
    pub state: &'static str, pub cur: usize, pub nxt: Option<usize>, pub rank: i64, pub rank_name: String,
    pub owned: Option<Value>, pub atoms: Vec<String>, pub cost: Option<i64>,
}

/// One box per chain (nodes sharing the id before '@'), first-seen order. owned = evomap::map(root)["owned"].
pub fn chains(sh: &Sheet, owned: &[Value]) -> Vec<Chain> {
    let tree = &sh.tree;
    let mut keys: Vec<String> = vec![];
    let mut by: HashMap<String, Vec<usize>> = HashMap::new();
    for (i, n) in tree.iter().enumerate() {
        let k = n.node.to_lowercase().split('@').next().unwrap_or("").to_string();
        if !by.contains_key(&k) { keys.push(k.clone()); }
        by.entry(k).or_default().push(i);
    }
    let mut om: HashMap<String, &Value> = HashMap::new();
    for o in owned {
        for k in [o["name"].as_str().unwrap_or("").to_lowercase(), o["skill"].as_str().unwrap_or("").to_string()] {
            om.entry(k).or_insert(o);
        }
    }
    keys.into_iter().map(|key| {
        let mut idx = by[&key].clone();
        idx.sort_by_key(|&i| tree[i].tier); // stable, like Python's sorted
        let own: Vec<usize> = idx.iter().copied().filter(|&i| tree[i].status == "owned").collect();
        let top = own.last().map(|&i| tree[i].tier);
        let nxt = idx.iter().copied().find(|&i| tree[i].status != "owned" && top.map_or(true, |t| tree[i].tier > t));
        let first = &tree[idx[0]];
        let o = idx.iter().find_map(|&i| [tree[i].name.to_lowercase(), charsheet::slug(&tree[i].name)]
            .into_iter().find_map(|k| om.get(&k).copied()));
        let rank = if own.is_empty() { 0 } else { o.and_then(|o| o["rank"].as_i64()).unwrap_or(top.unwrap_or(1).clamp(1, PIPS)) };
        let atoms: Vec<String> = match o {
            Some(o) => o["atoms"].as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default(),
            None => {
                let v = crate::power::skillatoms::validate(&json!([first.name]));
                let mut a: Vec<String> = v["atoms"].as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default();
                a.sort(); a.dedup(); a
            }
        };
        let cost = match (own.is_empty(), nxt) { (false, Some(n)) => Some(tree[n].cost_dp), (false, None) => None, (true, _) => Some(first.cost_dp) };
        Chain {
            key, name: first.name.clone(), branch: if first.branch.is_empty() { "—".into() } else { first.branch.clone() },
            tier: first.tier, state: if own.is_empty() { node_state(sh, first) } else { "owned" },
            cur: own.last().copied().unwrap_or(idx[0]), nxt, rank, rank_name: crate::power::practice::rank_name(rank),
            owned: if own.is_empty() { None } else { o.cloned() }, atoms, cost, idx,
        }
    }).collect()
}

/// (parent chain, child chain, met): every requirement of a chain's node on another chain.
pub fn chain_edges(sh: &Sheet, chs: &[Chain]) -> Vec<(usize, usize, bool)> {
    let mut of = HashMap::new();
    for (c, ch) in chs.iter().enumerate() { for &i in &ch.idx { of.insert(i, c); } }
    let mut got: Vec<((usize, usize), bool)> = vec![];
    for (c, ch) in chs.iter().enumerate() {
        for &i in &ch.idx {
            for ((rid, mn), met) in charsheet::requirement_status(sh, &sh.tree[i]) {
                if let Some(p) = find_node(&sh.tree, &rid, mn) {
                    if of[&p] != c {
                        match got.iter_mut().find(|(k, _)| *k == (of[&p], c)) {
                            Some(e) => e.1 = e.1 && met,
                            None => got.push(((of[&p], c), met)),
                        }
                    }
                }
            }
        }
    }
    got.into_iter().map(|((p, c), m)| (p, c, m)).collect()
}

pub struct Layout {
    pub lanes: Vec<(String, usize, usize)>, pub boxes: Vec<(usize, usize, usize)>,
    pub edges: Vec<(usize, usize, bool)>, pub w: usize, pub h: usize, pub nw: usize,
}

/// Lanes (branches, first-seen) x rows (distinct entry tiers); chains on one lane + tier sit side by side.
pub fn layout(chs: &[Chain], edges: Vec<(usize, usize, bool)>, nw: usize) -> Layout {
    let mut tiers: Vec<i64> = chs.iter().map(|c| c.tier).collect();
    tiers.sort(); tiers.dedup();
    let row_of = |t: i64| tiers.iter().position(|&x| x == t).unwrap_or(0);
    let mut ncol: Vec<(String, usize)> = vec![];
    let mut taken = std::collections::HashSet::new();
    let mut col = vec![];
    for c in chs {
        let mut k = 0;
        while taken.contains(&(c.branch.clone(), k, c.tier)) { k += 1; }
        taken.insert((c.branch.clone(), k, c.tier));
        match ncol.iter_mut().find(|(b, _)| *b == c.branch) {
            Some(e) => e.1 = e.1.max(k + 1),
            None => ncol.push((c.branch.clone(), k + 1)),
        }
        col.push(k);
    }
    let (mut lanes, mut lane_x, mut x) = (vec![], HashMap::new(), 1usize);
    for (b, n) in &ncol {
        let span = n * nw + (n - 1) * GAP_X;
        let lw = (b.chars().count() + 2).max(span);
        lanes.push((b.clone(), x, lw));
        lane_x.insert(b.clone(), x + (lw - span) / 2);
        x += lw + LANE_GAP;
    }
    let boxes = chs.iter().zip(&col).map(|(c, &k)| {
        let r = row_of(c.tier);
        (lane_x[&c.branch] + k * (nw + GAP_X), TOP + r * (NH + GAP_Y), r)
    }).collect();
    Layout { lanes, boxes, edges, nw, w: x - LANE_GAP + 1, h: (TOP + tiers.len() * (NH + GAP_Y)).saturating_sub(GAP_Y) }
}

fn pool_style(role: &str, t: &Theme) -> Style {
    Style::default().fg(match role { "power" => t.accent, "stamina" => GOOD, "vital" => t.bad, _ => t.muted })
}

/// The tree canvas. src = the fusion source chain; pools[i] = (tag, role) or ("", "").
pub fn tree_grid(chs: &[Chain], lay: &Layout, focus: Option<usize>, src: Option<usize>, pools: &[(String, String)], t: &Theme) -> Grid {
    let (w, h, nw) = (lay.w, lay.h, lay.nw);
    let mut g = Grid::new(w, h);
    let fg = |c: Color| Style::default().fg(c);
    let bold = |c: Color| Style::default().fg(c).add_modifier(Modifier::BOLD);
    for (b, x, lw) in &lay.lanes {
        g.put((x + (lw - b.chars().count()) / 2) as i64, 0, &b.to_uppercase(), bold(t.accent));
        g.put(*x as i64, 1, &"━".repeat(*lw), fg(t.frame));
    }
    let mut mask = vec![vec![0u8; w]; h];
    let mut mcol = vec![vec![Style::default(); w]; h];
    let mut arrows: Vec<((i64, i64), (&str, Style))> = vec![];
    let mut es = lay.edges.clone();
    es.sort_by_key(|e| e.2);
    for (pi, ci, met) in es {
        let ((px, py, pr), (cx, cy, cr)) = (lay.boxes[pi], lay.boxes[ci]);
        let (pcx, ccx) = ((px + nw / 2) as i64, (cx + nw / 2) as i64);
        let (py, cy) = (py as i64, cy as i64);
        let nh = NH as i64;
        let (y0, chan, into) = if cr > pr { (py + nh, cy - 1, "▼") } else if cr < pr { (py - 1, cy + nh, "▲") } else { (py + nh, cy + nh, "▲") };
        let col = fg(if met { t.accent_dim } else { t.frame });
        let step = if chan >= y0 { 1 } else { -1 };
        let mut pts: Vec<(i64, i64)> = vec![];
        let mut y = y0;
        loop { pts.push((pcx, y)); if y == chan { break; } y += step; }
        if ccx != pcx {
            let sx = if ccx >= pcx { 1 } else { -1 };
            let mut x = pcx + sx;
            loop { pts.push((x, chan)); if x == ccx { break; } x += sx; }
        }
        let to_parent = if y0 > py { N_ } else { S_ };
        for k in 0..pts.len() {
            let (x, y) = pts[k];
            if !(0..w as i64).contains(&x) || !(0..h as i64).contains(&y) { continue; }
            let mut m = if k == 0 { to_parent } else { 0 };
            if k == pts.len() - 1 { m |= if into == "▼" { S_ } else { N_ }; }
            let nbs = [if k > 0 { Some(pts[k - 1]) } else { None }, pts.get(k + 1).copied()];
            for (nx, ny) in nbs.into_iter().flatten() {
                let (dx, dy) = (nx - x, ny - y);
                m |= if dx > 0 { E_ } else if dx < 0 { W_ } else if dy > 0 { S_ } else { N_ };
            }
            mask[y as usize][x as usize] |= m;
            mcol[y as usize][x as usize] = col;
        }
        match arrows.iter_mut().find(|(p, _)| *p == (ccx, chan)) {
            Some(a) => a.1 = (into, col),
            None => arrows.push(((ccx, chan), (into, col))),
        }
    }
    for y in 0..h { for x in 0..w { if mask[y][x] != 0 { g.put(x as i64, y as i64, &mask_char(mask[y][x]).to_string(), mcol[y][x]); } } }
    for ((x, y), (a, col)) in arrows { g.put(x, y, a, col); }
    for (i, c) in chs.iter().enumerate() {
        let (bx, by, _) = lay.boxes[i];
        let (bx, by) = (bx as i64, by as i64);
        let (foc, fsrc) = (Some(i) == focus, Some(i) == src);
        let (border, text, mark, mst) = match c.state {
            "owned" => (fg(t.accent), bold(t.accent), "●", fg(t.accent)),
            "affordable" => (fg(t.text), bold(t.text), "◈", bold(GOOD)),
            "available" => (fg(t.muted), fg(t.text), "○", fg(t.muted)),
            _ => (fg(t.frame), fg(t.muted), "×", fg(t.frame)),
        };
        let bx_chars: Vec<char> = if foc || fsrc { "╔╗╚╝═║" } else { "╭╮╰╯─│" }.chars().collect();
        let (tl, tr, bl, br, hz, vt) = (bx_chars[0], bx_chars[1], bx_chars[2], bx_chars[3], bx_chars[4], bx_chars[5].to_string());
        let bg = |s: Style| if foc { s.bg(t.panel_hi) } else { s };
        let bs = bg(if fsrc { bold(GOOD) } else if foc { bold(t.accent) } else { border });
        let hzs = hz.to_string().repeat(nw - 2);
        g.put(bx, by, &format!("{tl}{hzs}{tr}"), bs);
        if let Some((tag, role)) = pools.get(i) {
            let tl_ = tag.chars().count();
            if !tag.is_empty() && tl_ + 4 <= nw - 2 {
                g.put(bx + (nw - 3 - tl_) as i64, by, &format!(" {tag} "), bg(pool_style(role, t)));
            }
        }
        let (l1, l2) = wrap2(&c.name, nw - 5);
        for (j, (left, body)) in [(format!(" {mark} "), l1), ("   ".to_string(), l2)].into_iter().enumerate() {
            let y = by + 1 + j as i64;
            g.put(bx, y, &vt, bs);
            g.put(bx + 1, y, &left, bg(if j == 0 { mst } else { Style::default() }));
            g.put(bx + 4, y, &format!("{:<w$}", body, w = nw - 5), bg(text));
            g.put(bx + nw as i64 - 1, y, &vt, bs);
        }
        let right = if c.state == "owned" { c.rank_name.clone() } else { c.cost.map(|n| format!("{n} DP")).unwrap_or_default() };
        let right = trunc(&right, nw - 10);
        g.put(bx, by + 3, &format!("{vt}{}{vt}", " ".repeat(nw - 2)), bs);
        g.put(bx + 1, by + 3, &" ".repeat(nw - 2), bg(Style::default()));
        g.put(bx + 2, by + 3, &pips(c.rank), bg(fg(if c.state == "owned" { t.accent } else { t.frame })));
        g.put(bx + (nw - 2 - right.chars().count()) as i64, by + 3, &right,
              bg(if c.state == "affordable" { bold(GOOD) } else { fg(t.muted) }));
        g.put(bx, by + 4, &format!("{bl}{hzs}{br}"), bs);
    }
    g
}


// ---------------------------------------------------------------- CAST window (python skilltree.py cast_grid / cast_at)
use crate::art::{assetui, pixel_scene::Px};
use crate::power::skillview;
use crate::ui::fx;
use ratatui::buffer::Buffer;
use std::cell::RefCell;
use std::path::Path;
use std::rc::Rc;

pub const FRAME: usize = 64; // LPC frame px
pub const FEET_UP: i64 = 2; // art_standard.json cast_view.feet_up
pub const FX_MAX: usize = 40; // at most 40 x 40 px of an fx frame, around its centre
pub const KEEP: i64 = 8; // px of a hand-cast fx kept inside the window when the hand is past its right edge
pub const DRAW_MS: i64 = 125; // 8 fps: Screen::draw sets CastView::tick = elapsed / DRAW_MS
pub const TICKS_PER_FRAME: i64 = 2;
pub const IDLE_TICKS: i64 = 8; // 1 s standing between loops
pub const FX_MS: i64 = 100; // one fx clip frame (sprite-engine effects, fx::FPS 10)
pub const CAST_ROWS_MAX: u16 = 26;
pub const HERO_W: (u16, u16) = (44, 40); // HERO panel cols at >= 120 / 100..119
pub const ANIM_ROWS: [&str; 4] = ["slash", "thrust", "spellcast", "shoot"]; // `a` steps the skill's own row, then these

pub type Pix = Vec<Vec<Px>>;

// ponytail: unbounded per-thread caches (python lru_cache 64..256); keys are few (one hero spec x rows x cols)
thread_local! {
    static FRAMES: RefCell<HashMap<(String, String, String, usize), Pix>> = RefCell::new(HashMap::new());
    static CLIPS: RefCell<HashMap<String, Option<Rc<fx::Clip>>>> = RefCell::new(HashMap::new());
    static FXPX: RefCell<HashMap<(String, usize), Option<FxPx>>> = RefCell::new(HashMap::new());
}

/// The spec's body_type + parts as a cache key (and what frame_px parses back).
pub fn spec_key(spec: &Value) -> String {
    let mut m = serde_json::Map::new();
    for k in ["body_type", "parts", "engine"] {
        if let Some(v) = spec.get(k).filter(|v| !v.is_null()) { m.insert(k.into(), v.clone()); }
    }
    Value::Object(m).to_string()
}

/// One LPC frame (alpha >= 128). A row the body has no art for falls back to standing (walk, col 0).
pub fn frame_px(key: &str, row: &str, dir: &str, col: usize) -> Pix {
    let k = (key.to_string(), row.to_string(), dir.to_string(), col);
    if let Some(g) = FRAMES.with(|c| c.borrow().get(&k).cloned()) { return g; }
    let g: Pix = match serde_json::from_str::<Value>(key) {
        Ok(sp) => crate::art::engine::frame(&sp, row, dir, col).chunks(FRAME)
            .map(|r| r.iter().map(|p| (p[3] >= 128).then_some((p[0], p[1], p[2]))).collect()).collect(),
        Err(_) => vec![vec![None; FRAME]; FRAME],
    };
    let g = if row != "walk" && g.iter().flatten().all(|p| p.is_none()) { frame_px(key, "walk", dir, 0) } else { g };
    FRAMES.with(|c| c.borrow_mut().insert(k, g.clone()));
    g
}

/// (x0, y0, x1, y1) of the standing figure: every cast frame is placed by it, so the figure never jumps.
pub fn body_box(key: &str) -> (i64, i64, i64, i64) {
    let px = frame_px(key, "walk", "down", 0);
    let (mut b, mut any) = ((i64::MAX, i64::MAX, i64::MIN, i64::MIN), false);
    for (y, r) in px.iter().enumerate() {
        for (x, p) in r.iter().enumerate() {
            if p.is_some() {
                any = true;
                b = (b.0.min(x as i64), b.1.min(y as i64), b.2.max(x as i64), b.3.max(y as i64));
            }
        }
    }
    if any { b } else { (16, 14, 47, 61) }
}

fn clip(id: &str) -> Option<Rc<fx::Clip>> {
    if id.is_empty() { return None; }
    CLIPS.with(|c| c.borrow_mut().entry(id.to_string()).or_insert_with(|| fx::load_clip(id).map(Rc::new)).clone())
}

pub fn fx_frames(id: &str) -> usize { clip(id).map_or(0, |c| c.frame_count()) }

/// fx_px's rows + launch: the (x, y) in them that leaves the casting hand (None: placed by the body).
#[derive(Clone)]
pub struct FxPx {
    pub px: Pix,
    pub launch: Option<(i64, i64)>,
}

/// Frame i of an fx clip (alpha >= 128). One cast from a hand (a launch point) is the whole frame; any other is cut to
/// its opaque box, then to at most FX_MAX x FX_MAX px around its centre. Never scaled.
pub fn fx_px(id: &str, i: usize) -> Option<FxPx> {
    let k = (id.to_string(), i);
    if let Some(g) = FXPX.with(|c| c.borrow().get(&k).cloned()) { return g; }
    let g = clip(id).and_then(|c| {
        let im = c.frame_img(i);
        let px: Pix = (0..im.height()).map(|y| (0..im.width()).map(|x| {
            let p = im.get_pixel(x, y).0;
            (p[3] >= 128).then_some((p[0], p[1], p[2]))
        }).collect()).collect();
        let ys: Vec<usize> = (0..px.len()).filter(|&y| px[y].iter().any(|p| p.is_some())).collect();
        let xs: Vec<usize> = px.iter().flat_map(|r| r.iter().enumerate().filter(|p| p.1.is_some()).map(|p| p.0)).collect();
        let (mut x0, mut x1) = (*xs.iter().min()?, xs.iter().max()? + 1);
        if c.launch.is_some() { return Some(FxPx { px, launch: c.launch }); }
        let (mut y0, mut y1) = (ys[0], ys[ys.len() - 1] + 1);
        if x1 - x0 > FX_MAX { x0 += (x1 - x0 - FX_MAX) / 2; x1 = x0 + FX_MAX; }
        if y1 - y0 > FX_MAX { y0 += (y1 - y0 - FX_MAX) / 2; y1 = y0 + FX_MAX; }
        Some(FxPx { px: px[y0..y1].iter().map(|r| r[x0..x1].to_vec()).collect(), launch: None })
    });
    FXPX.with(|c| c.borrow_mut().insert(k, g.clone()));
    g
}

/// The frame's top row in a ph px window: feet FEET_UP px above the bottom when the body fits with that margin, feet
/// on the bottom row when it just fits, else head-down (head on the top row, feet cut).
pub fn place(key: &str, ph: i64) -> i64 {
    let (_, y0, _, y1) = body_box(key);
    let bh = y1 - y0 + 1;
    if ph >= bh + FEET_UP { ph - FEET_UP - (y1 + 1) } else if ph >= bh { ph - (y1 + 1) } else { -y0 }
}

/// The casting hand in the 64 px frame, from the engine's weapon anchors (spritegen anchors.json, weapon::anchor): the
/// sword hand; the bow hand on shoot; on spellcast (no weapon template) the shield arm's hand, mirrored facing down /
/// up so it is the hand on the right, where every fx clip flies. None = no anchor for the pose (run).
pub fn hand(row: &str, dir: &str, col: usize) -> Option<(f64, f64)> {
    let grip = match row { "shoot" => "bow", "spellcast" => "off", _ => "hand" };
    let an = spritegen::weapon::anchor(row, dir, col, grip).0?;
    Some((if grip == "off" && (dir == "down" || dir == "up") { FRAME as f64 - an.x } else { an.x }, an.y))
}

/// One HERO window frame, pw x ph px: the 64 px LPC frame centred, placed by `place`, 1x; the fx frame over it: a
/// hand-cast fx's launch point on the casting hand (`hand`; at most pw - 1 - KEEP across, so some of it shows when the
/// hand is past the edge), any other fx (or a pose without a hand anchor) centred at 3/4 of the body's width and 2/5
/// of its height; all cut to the window.
pub fn cast_grid(key: &str, row: &str, dir: &str, col: usize, fx: Option<&FxPx>, pw: usize, ph: usize) -> Pix {
    let mut out: Pix = vec![vec![None; pw]; ph];
    let (x0, y0, x1, y1) = body_box(key);
    let (ox, oy) = ((pw as i64 - FRAME as i64).div_euclid(2), place(key, ph as i64));
    let body = frame_px(key, row, dir, col);
    let mut layers: Vec<(&Pix, i64, i64)> = vec![(&body, ox, oy)];
    if let Some(f) = fx.filter(|f| !f.px.is_empty()) {
        match (f.launch, f.launch.and_then(|_| hand(row, dir, col))) {
            (Some((lx, ly)), Some((hx, hy))) => {
                let (ax, ay) = ((ox + hx.floor() as i64).min(pw as i64 - 1 - KEEP), oy + hy.floor() as i64);
                layers.push((&f.px, ax - lx, ay - ly));
            }
            _ => {
                let (ax, ay) = (ox + x0 + (x1 - x0 + 1) * 3 / 4, oy + y0 + (y1 - y0 + 1) * 2 / 5);
                layers.push((&f.px, ax - f.px[0].len() as i64 / 2, ay - f.px.len() as i64 / 2));
            }
        }
    }
    for (px, lx, ly) in layers {
        for (j, r) in px.iter().enumerate() {
            let yy = ly + j as i64;
            if !(0..ph as i64).contains(&yy) { continue; }
            for (i, c) in r.iter().enumerate() {
                let xx = lx + i as i64;
                if c.is_some() && (0..pw as i64).contains(&xx) { out[yy as usize][xx as usize] = *c; }
            }
        }
    }
    out
}

/// python ROW_FRAMES: skillview rule rows (last wins), then backslash 6, walk 9 and the mundane row.
fn row_frames(row: &str) -> Option<i64> {
    let d = skillview::d();
    match row {
        "backslash" => Some(6),
        "walk" => Some(9),
        _ if d["mundane"]["row"].as_str() == Some(row) => d["mundane"]["frames"].as_i64(),
        _ => d["rules"].as_array()?.iter().rev().find(|r| r["row"].as_str() == Some(row)).and_then(|r| r["frames"].as_i64()),
    }
}

/// The loop: frames x 2 ticks of the row (fx from LPC frame 2 at FX_MS per clip frame, while the clip lasts), then
/// IDLE_TICKS standing. -> (row, dir, col, fx index or -1). Locked = standing + fx frame 0 (a "not yet").
pub fn cast_at(cast: &Value, tick: i64, locked: bool) -> (String, String, usize, i64) {
    let d = cast["dir"].as_str().unwrap_or("down").to_string();
    let fxid = cast["fx"].as_str().unwrap_or("");
    if locked { return ("walk".into(), d, 0, if fxid.is_empty() { -1 } else { 0 }); }
    let row = cast["row"].as_str().unwrap_or("walk");
    let n = row_frames(row).or(cast["frames"].as_i64()).unwrap_or(1).max(1);
    let t = tick.rem_euclid(n * TICKS_PER_FRAME + IDLE_TICKS);
    if t >= n * TICKS_PER_FRAME { return ("walk".into(), d, 0, -1); }
    let col = t / TICKS_PER_FRAME;
    if fxid.is_empty() || col < 2 { return (row.into(), d, col as usize, -1); }
    let k = (t - 2 * TICKS_PER_FRAME) * DRAW_MS / FX_MS;
    (row.into(), d, col as usize, if (k as usize) < fx_frames(fxid) { k } else { -1 })
}

/// The `a` chips: the skill's own row, then ANIM_ROWS.
pub fn chips(cast: &Value) -> Vec<String> {
    let own = cast["row"].as_str().unwrap_or("walk");
    std::iter::once(own).chain(ANIM_ROWS.iter().copied().filter(|r| *r != own)).map(str::to_string).collect()
}

/// The cast with its row swapped for chip `on` (dir = that rule's dir, else "right").
pub fn anim_cast(cast: &Value, on: &str) -> Value {
    if cast["row"].as_str() == Some(on) { return cast.clone(); }
    let dir = skillview::d()["rules"].as_array().and_then(|rs| rs.iter().find(|r| r["row"].as_str() == Some(on)))
        .map_or(json!("right"), |r| r["dir"].clone());
    let mut c = cast.clone();
    c["row"] = json!(on);
    c["dir"] = dir;
    c
}

/// The hero acting out a skill, 1x half-blocks. The caller sets `tick` (elapsed / DRAW_MS) and calls draw() each frame.
#[derive(Default)]
pub struct CastView { pub key: Option<String>, pub cast: Option<Value>, pub locked: bool, pub tick: i64 }

impl CastView {
    pub fn show(&mut self, spec: Option<&Value>, cast: Option<Value>, locked: bool) {
        let key = spec.map(spec_key);
        if key != self.key || cast != self.cast || locked != self.locked {
            *self = CastView { key, cast, locked, tick: 0 };
        }
    }

    pub fn draw(&self, buf: &mut Buffer, area: Rect, th: &Theme) {
        let (Some(key), Some(cast)) = (&self.key, &self.cast) else { return };
        if area.width < 8 || area.height < 4 { return; }
        let (row, d, col, fi) = cast_at(cast, self.tick, self.locked);
        let fx = if fi >= 0 { fx_px(cast["fx"].as_str().unwrap_or(""), fi as usize) } else { None };
        let g = cast_grid(key, &row, &d, col, fx.as_ref(), area.width as usize, 2 * area.height as usize);
        assetui::paint(buf, area, &g, th.panel);
    }
}

// ---------------------------------------------------------------- HERO panel (python bar_line / hero_text / info)
pub struct Pool { pub name: String, pub value: f64, pub max: f64, pub role: String }

pub struct HeroInfo { pub tracks: Vec<Pool>, pub cost: i64, pub pool: String, pub uses: Option<(i64, i64, String)>, pub realm: String, pub scale: String }

fn capitalize(s: &str) -> String {
    let mut c = s.chars();
    c.next().map_or(String::new(), |f| f.to_uppercase().chain(c.flat_map(|x| x.to_lowercase())).collect())
}

/// HERO numbers for an owned skill `o` (evomap entry; None = not owned): pools, its cost + pool, uses, realm, scale.
pub fn hero_info(root: &Path, genre: &str, o: Option<&Value>) -> HeroInfo {
    use crate::core::records::state_map_text;
    use crate::power::{ascend, power, skillatoms, skillfx};
    let read = |f: &str| std::fs::read_to_string(root.join(f)).map(|t| state_map_text(&t)).unwrap_or_default();
    let get = |m: &[(String, String)]| m.iter().find(|p| p.0 == "tracks").map(|p| p.1.clone()).unwrap_or_default();
    let prof = power::profile_of(root);
    let tracks: Vec<Pool> = crate::ui::hud::parse_tracks(&get(&read("STATE.md")), &get(&read("CAMPAIGN.md"))).into_iter()
        .filter_map(|t| match (t.value, t.max) {
            (Some(v), Some(m)) if m != 0.0 => Some(Pool { role: power::pool_role(&t.name, Some(&prof)), name: t.name, value: v, max: m }),
            _ => None,
        }).collect();
    let r = ascend::realm(root);
    let realm = ascend::realm_name(&prof, r) + &if r != 0 { format!(" · realm {r}") } else { String::new() };
    let mut out = HeroInfo { tracks, cost: 0, pool: String::new(), uses: None, realm, scale: String::new() };
    let sc = skillatoms::scale_for(genre, r);
    let unit = sc["unit"].as_str().unwrap_or("");
    out.scale = format!("scale ×{}", sc["factor"]) + &if unit.is_empty() { String::new() } else { format!(" · {unit}") };
    if let Some(o) = o {
        let name = o["name"].as_str().unwrap_or("");
        let (word, cost, uses) = skillfx::cast_cost(root, o["skill"].as_str().unwrap_or(""), o["rank"].as_i64().unwrap_or(0), name);
        if out.tracks.iter().any(|t| t.name == word) { out.pool = word; out.cost = cost; }
        if let Some((n, per)) = uses {
            let left = skillfx::usable(root, name, &json!({}))["left"].as_i64().unwrap_or(0);
            out.uses = Some((left, n, per));
        }
    }
    out
}

/// python round(): half to even.
fn round_even(x: f64) -> i64 {
    let f = x.floor();
    (if x - f == 0.5 { if f % 2.0 == 0.0 { f } else { f + 1.0 } } else { x.round() }) as i64
}

/// Label (8) + bar + " v/max"; the cost's share of the bar (its last filled cells) drawn dim.
pub fn bar_line(name: &str, v: f64, mx: f64, cost: i64, w: usize, fg: Color, th: &Theme) -> Line<'static> {
    let nums = format!(" {}/{}", v as i64, mx as i64);
    let n = (w as i64 - 8 - nums.chars().count() as i64).max(4);
    let full = if mx != 0.0 { round_even(n as f64 * v / mx).clamp(0, n) } else { 0 };
    let mxi = mx as i64;
    let dim = if mxi != 0 && cost != 0 { full.min(-((-cost * n).div_euclid(mxi))) } else { 0 };
    let lab: String = capitalize(name).chars().take(7).collect();
    Line::from(vec![
        Span::styled(format!("{lab:<8}"), Style::default().fg(th.muted)),
        Span::styled("█".repeat((full - dim).max(0) as usize), Style::default().fg(fg)),
        Span::styled("█".repeat(dim.max(0) as usize), Style::default().fg(th.accent_dim)),
        Span::styled("░".repeat((n - full).max(0) as usize), Style::default().fg(th.frame)),
        Span::styled(nums, Style::default().fg(th.text)),
    ])
}

/// Chips (the animations `a` steps) + POOLS + cast cost + USES + REALM + scale.
pub fn hero_lines(info: &HeroInfo, w: usize, chips: &[String], on: &str, th: &Theme) -> Vec<Line<'static>> {
    let st = |c: Color| Style::default().fg(c);
    let bold = |c: Color| st(c).add_modifier(Modifier::BOLD);
    let mut out = Vec::new();
    let (mut spans, mut len) = (Vec::new(), 0usize);
    for c in chips {
        if len + c.chars().count() + 2 > w { break; } // chips that do not fit stay off (`a` still steps them)
        len += c.chars().count() + 2;
        spans.push(Span::styled(format!(" {c} "), if c == on { bold(th.text).bg(th.panel_hi) } else { st(th.muted) }));
    }
    out.push(Line::from(spans));
    if !info.tracks.is_empty() {
        out.push(Line::styled("POOLS", bold(th.muted)));
        for t in &info.tracks {
            let fg = match t.role.as_str() { "power" => th.accent, "stamina" => GOOD, "vital" => th.bad, _ => th.text };
            out.push(bar_line(&t.name, t.value, t.max, if t.name == info.pool { info.cost } else { 0 }, w, fg, th));
        }
    }
    if !info.pool.is_empty() {
        out.push(Line::styled(format!("cast: −{} {}", info.cost, capitalize(&info.pool)), st(th.accent)));
    }
    if let Some((left, n, per)) = &info.uses {
        let l = (*left).clamp(0, 8);
        out.push(Line::from(vec![
            Span::styled("USES  ", bold(th.muted)),
            Span::styled("●".repeat(l as usize) + &"○".repeat(((*n).min(8) - l).max(0) as usize), st(th.accent)),
            Span::styled(format!(" {left}/{n} per {per}"), st(th.text)),
        ]));
    }
    out.push(Line::styled(trunc(&format!("REALM {}", info.realm), w), st(th.text)));
    if !info.scale.is_empty() { out.push(Line::styled(trunc(&info.scale, w), st(th.muted))); }
    out
}

// ---------------------------------------------------------------- FUSION preview (python fusion_lines / fusion_ready)
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

/// [(style key, line)]: a + b's reaction and the fused kind (evomap::neighbours fuse edge) with its step, power and
/// realm need; b None = every other owned skill's reaction with a. Keys: muted good frame head accent bad.
pub fn fusion_lines(m: &Value, a: &Value, b: Option<&Value>, others: &[&Value], realm: i64) -> Vec<(&'static str, String)> {
    use crate::power::{evomap, skillatoms as sa};
    let step = |r: &Value| r["step"].as_i64().unwrap_or(0);
    let res = |r: &Value| r["result"].as_str().unwrap_or("").to_string();
    let mut out = vec![];
    let Some(b) = b else {
        out.push(("muted", "f: pick a second owned skill".to_string()));
        for o in others {
            let r = sa::react(&a["atoms"], &o["atoms"]);
            let ok = matches!(res(&r).as_str(), "merge" | "amplify");
            out.push((if ok { "good" } else { "frame" }, format!("{} {}: {}", if ok { '+' } else { '×' }, o["name"].as_str().unwrap_or(""), res(&r))
                + &if step(&r) != 0 { format!(" {:+}", step(&r)) } else { String::new() }));
        }
        return out;
    };
    let r = sa::react(&a["atoms"], &b["atoms"]);
    out.push(("head", format!("{} + {}", a["name"].as_str().unwrap_or(""), b["name"].as_str().unwrap_or(""))));
    let ok = matches!(res(&r).as_str(), "merge" | "amplify");
    let pair = r["pair"].as_str().unwrap_or("");
    out.push((if ok { "good" } else { "frame" }, format!("react: {}", res(&r)) + &if pair.is_empty() { String::new() } else { format!(" ({pair}, step {:+})", step(&r)) }));
    if !ok {
        out.push(("frame", format!("no fusion: {}", if res(&r) == "cancel" { "these cancel" } else { "nothing reacts" })));
        return out;
    }
    let ns = evomap::neighbours(&strs(&a["atoms"]), a["rank"].as_i64().unwrap_or(0), a["realm"].as_i64().unwrap_or(0),
        m["genre"].as_str().unwrap_or(""), m["seed"].as_i64().unwrap_or(0), &[(b["name"].as_str().unwrap_or("").to_string(), strs(&b["atoms"]))]);
    let Some(n) = ns.iter().find(|x| x["edge"] == "fuse") else {
        out.push(("frame", "no fusion: nothing new (the atoms are already there)".into()));
        return out;
    };
    let s = |k: &str| match &n[k] { Value::String(x) => x.clone(), v => v.to_string() };
    out.push(("accent", s("kind_line")));
    out.push(("muted", format!("step {} · power {}", s("step"), s("power"))));
    let ready = n["realm"].as_i64().unwrap_or(0) <= realm;
    out.push(if ready { ("good", "realm ✓ · enter: ask the GM".into()) } else { ("bad", format!("needs realm {} · unlock: {}", s("realm"), s("unlock"))) });
    out
}

pub fn fusion_ready(ls: &[(&str, String)]) -> bool { ls.last().is_some_and(|l| l.1.starts_with("realm ✓")) }

// ---------------------------------------------------------------- GRIMOIRE map (python grim_keys / grim_grid)
type Hits = Vec<(usize, usize, usize, usize, String)>;

/// The ↑↓ order: the centre skill, its forms, then the witnessed skills.
pub fn grim_keys(m: &Value, oi: usize) -> Vec<String> {
    let mut ks = vec![];
    if let Some(o) = m["owned"].get(oi) {
        ks.push(format!("o{oi}"));
        ks.extend((0..o["next"].as_array().map_or(0, |a| a.len().min(6))).map(|j| format!("o{oi}.{j}")));
    }
    ks.extend((0..m["witnessed"].as_array().map_or(0, |a| a.len())).map(|k| format!("w{k}")));
    ks
}

/// The map of owned skill oi in W cols -> (grid, hits). Wide (W >= 70): forms 3 left + 3 right of the centre; narrow:
/// stacked under it as evomap::rows draws them.
pub fn grim_grid(m: &Value, oi: usize, key: &str, w: usize, t: &Theme) -> (Grid, Hits) {
    let s = |v: &Value| v.as_str().unwrap_or("").to_string();
    let fg = |c: Color| Style::default().fg(c);
    let bold = |c: Color| fg(c).add_modifier(Modifier::BOLD);
    let hi = |st: Style, on: bool| if on { st.bg(t.panel_hi) } else { st };
    let o = &m["owned"][oi];
    let forms: Vec<Value> = o["next"].as_array().map(|a| a.iter().take(6).cloned().collect()).unwrap_or_default();
    let seen = m["witnessed"].as_array().cloned().unwrap_or_default();
    let wide = w >= 70;
    let h = (if wide { 3 + 15 } else { 3 + 5 + 2 * forms.len() }) + 2 + 2 * seen.len() + 1;
    let mut g = Grid::new(w, h);
    let mut hits: Hits = vec![];
    let mut x = 0;
    for (i, sk) in m["owned"].as_array().into_iter().flatten().enumerate() { // the owned strip (←→)
        let chip = format!(" ● {} · {} ", s(&sk["name"]), s(&sk["rank_name"]));
        let n = chip.chars().count();
        g.put(x as i64, 0, &chip, if i == oi { bold(t.panel).bg(t.accent) } else { fg(t.accent).bg(t.panel_hi) });
        hits.push((x, 0, x + n, 1, format!("o{i}")));
        x += n + 1;
    }
    for (k, wv) in seen.iter().enumerate() {
        let chip = format!(" ◇ {} ", s(&wv["name"]));
        let n = chip.chars().count();
        g.put(x as i64, 0, &chip, t.muted());
        hits.push((x, 0, x + n, 1, format!("w{k}")));
        x += n + 1;
    }
    let path_on = key.starts_with(&format!("o{oi}."));
    let boxx = |g: &mut Grid, bx: usize, by: usize, bw: usize, lines: &[(String, Style)], foc: bool, owner: bool| {
        let c: Vec<char> = if foc || owner { "╔╗╚╝═║" } else { "┌┐└┘╌╎" }.chars().collect();
        let bst = hi(if foc || owner { bold(t.accent) } else { fg(t.frame) }, foc);
        let hz = c[4].to_string().repeat(bw.saturating_sub(2));
        let (bx, by) = (bx as i64, by as i64);
        g.put(bx, by, &format!("{}{hz}{}", c[0], c[1]), bst);
        for (j, (l, st)) in lines.iter().enumerate() {
            let y = by + 1 + j as i64;
            g.put(bx, y, &c[5].to_string(), bst);
            g.put(bx + 1, y, &format!("{:<w$}", trunc(l, bw.saturating_sub(2)), w = bw.saturating_sub(2)), hi(*st, foc));
            g.put(bx + bw as i64 - 1, y, &c[5].to_string(), bst);
        }
        g.put(bx, by + 1 + lines.len() as i64, &format!("{}{hz}{}", c[2], c[3]), bst);
    };
    let form_lines = |n: &Value, foc: bool| vec![
        (format!(" {} {}", if foc { '◉' } else { '◌' }, s(&n["kind_line"])), if foc { bold(t.text) } else { t.muted() }),
        (format!("   {} · {}", s(&n["edge"]), s(&n["unlock"])), fg(if foc { t.text } else { t.frame })),
    ];
    let kl = wrap(&s(&o["kind_line"]), 40);
    let centre = vec![(format!("● {} · {}", s(&o["name"]), s(&o["rank_name"])), bold(t.accent)),
        (kl.first().cloned().unwrap_or_default(), fg(t.accent_dim)), (kl.get(1..).map(|r| r.join(" ")).unwrap_or_default(), fg(t.accent_dim))];
    let mut y;
    if wide {
        let bw = ((w - 6) / 3).clamp(20, 30);
        let cw = w.saturating_sub(2 * (bw + 3));
        let (cx, cy) = (bw + 3, 8usize);
        let mut order: Vec<usize> = (0..forms.len()).collect();
        order.sort_by_key(|j| format!("o{oi}.{j}") == key); // the lit path drawn last (on top)
        for j in order {
            let foc = format!("o{oi}.{j}") == key;
            let left = j < 3;
            let by = 3 + (j % 3) * 5;
            let bx = if left { 0 } else { w - bw };
            let vc = if left { cx - 2 } else { cx + cw + 1 };
            let (hz, vt, st) = if foc { ("━", "┃", bold(t.accent)) } else { ("╌", "╎", fg(t.frame)) };
            let (a, b) = if left { (bw, vc) } else { (vc + 1, bx) };
            g.put(a.min(b) as i64, by as i64 + 1, &hz.repeat(a.abs_diff(b)), st);
            for yy in (by + 1).min(cy + 2)..=(by + 1).max(cy + 2) { g.put(vc as i64, yy as i64, vt, st); }
            g.put(if left { vc as i64 + 1 } else { vc as i64 - 1 }, cy as i64 + 2, hz, st);
        }
        for (j, n) in forms.iter().enumerate() {
            let foc = format!("o{oi}.{j}") == key;
            let (bx, by) = (if j < 3 { 0 } else { w - bw }, 3 + (j % 3) * 5);
            boxx(&mut g, bx, by, bw, &form_lines(n, foc), foc, false);
            hits.push((bx, by, bx + bw, by + 4, format!("o{oi}.{j}")));
        }
        boxx(&mut g, cx, cy, cw, &centre, key == format!("o{oi}"), true);
        hits.push((cx, cy, cx + cw, cy + 5, format!("o{oi}")));
        y = 3 + 15 + 1;
    } else {
        let cw = w.min(44);
        boxx(&mut g, 0, 2, cw, &centre, key == format!("o{oi}"), true);
        hits.push((0, 2, cw, 7, format!("o{oi}")));
        y = 7;
        let fi: i64 = if path_on { key.rsplit('.').next().and_then(|x| x.parse().ok()).unwrap_or(-1) } else { -1 };
        for (j, n) in forms.iter().enumerate() { // evomap::rows' own text, lit down to the focused form
            let (last, foc, lit) = (j == forms.len() - 1, j as i64 == fi, j as i64 <= fi);
            g.put(0, y as i64, &format!("  {}─", if last { '└' } else { '├' }), if lit { bold(t.accent) } else { fg(t.frame) });
            g.put(4, y as i64, &format!("{} {}", if foc { '◉' } else { '◌' }, s(&n["kind_line"])), if foc { bold(t.text).bg(t.panel_hi) } else { t.muted() });
            g.put(0, y as i64 + 1, &format!("  {}    {} · {}", if last { ' ' } else { '│' }, s(&n["edge"]), s(&n["unlock"])), fg(t.frame).add_modifier(Modifier::ITALIC));
            if lit && !last && (j as i64) < fi { g.put(2, y as i64 + 1, "│", bold(t.accent)); }
            hits.push((0, y, w, y + 2, format!("o{oi}.{j}")));
            y += 2;
        }
        y += 1;
    }
    if !seen.is_empty() {
        g.put(0, y as i64, &crate::power::evomap::tx("seen"), bold(t.accent));
        for (k, wv) in seen.iter().enumerate() {
            let foc = key == format!("w{k}");
            let yy = y + 1 + 2 * k;
            g.put(0, yy as i64, &format!("◇ {} ({}) · {}", s(&wv["name"]), s(&wv["actor_name"]), s(&wv["kind_line"])), if foc { bold(t.text).bg(t.panel_hi) } else { t.muted() });
            g.put(0, yy as i64 + 1, &format!("    {}", s(&wv["unlock"])), fg(t.frame).add_modifier(Modifier::ITALIC));
            hits.push((0, yy, w, yy + 2, format!("w{k}")));
        }
    }
    (g, hits)
}

/// 80 cols / no owned skills: evomap::rows as text (python grimoire_text): owned lit, silhouettes dim, the path to the
/// focused node in the accent, the focused row highlighted.
pub fn grim_rows(rs: &[Value], focus: usize, t: &Theme) -> (Grid, Hits) {
    let w = rs.iter().map(|r| r["t"].as_str().unwrap_or("").chars().count()).max().unwrap_or(0) + 1;
    let mut g = Grid::new(w, rs.len());
    let mut hits: Hits = vec![];
    let lit = crate::power::evomap::path(rs, focus);
    for (i, r) in rs.iter().enumerate() {
        let kind = r["s"].as_str().unwrap_or("");
        let mut st = match kind {
            "head" | "lit" => Style::default().fg(t.accent).add_modifier(Modifier::BOLD),
            "kind" => Style::default().fg(t.accent_dim),
            "unlock" => Style::default().fg(t.frame).add_modifier(Modifier::ITALIC),
            _ => t.muted(),
        };
        let mut ch: Vec<char> = r["t"].as_str().unwrap_or("").chars().collect();
        if i == focus {
            if kind == "dim" && ch.len() > 4 { ch[4] = '◉'; st = Style::default().fg(t.text).add_modifier(Modifier::BOLD); }
            st = st.bg(t.panel_hi);
        }
        let seg = |a: usize, b: usize| ch[a.min(ch.len())..b.min(ch.len())].iter().collect::<String>();
        let y = i as i64;
        if lit.contains(&i) {
            let acc = Style::default().fg(t.accent).add_modifier(Modifier::BOLD).bg(if i == focus { t.panel_hi } else { t.panel });
            g.put(0, y, &seg(0, 2), st);
            g.put(2, y, &seg(2, 5), acc);
            g.put(5, y, &seg(5, ch.len()), st);
        } else {
            g.put(0, y, &seg(0, ch.len()), st);
        }
        if let Some(k) = r["k"].as_str().filter(|k| !k.is_empty()) { hits.push((0, i, w.max(200), i + 1, k.to_string())); }
    }
    (g, hits)
}

/// A Grid into `r` from its (ox, oy); unstyled cells take the panel colours.
pub fn paint_grid(buf: &mut Buffer, r: Rect, g: &Grid, ox: usize, oy: usize, t: &Theme) {
    let base = Style::default().fg(t.text).bg(t.panel);
    for y in 0..(r.height as usize).min(g.h.saturating_sub(oy)) {
        for x in 0..(r.width as usize).min(g.w.saturating_sub(ox)) {
            let c = &mut buf[(r.x + x as u16, r.y + y as u16)];
            c.set_char(g.ch[y + oy][x + ox]);
            c.set_style(base.patch(g.st[y + oy][x + ox]));
        }
    }
}

// ---------------------------------------------------------------- the screen (python SkillScreen)
use super::Out;
use crate::art::pixelate::Asset;
use crossterm::event::{KeyCode, KeyEvent, MouseEvent};
use ratatui::widgets::{Block, Paragraph, Widget, Wrap};
use std::cell::Cell;
use std::path::PathBuf;
use std::time::Instant;

const SIDE_W: u16 = 32; // NODE + FUSION column at >= 120
const OVER_H: u16 = 9; // the d strip at 100..119
const LEGEND: &str = "● owned  ◈ can buy  ○ need DP  × locked";
const GRIM_LEGEND: &str = "● owned  ◌ predicted  ◇ witnessed";
const PANELS: [&str; 3] = ["TREE", "HERO", "NODE"]; // 80-col tab order

#[derive(Clone, PartialEq)]
enum Hit { Node(usize), Key(String) }

pub struct Screen {
    dir: PathBuf, pub sheet: Sheet, m: Value, chs: Vec<Chain>, lays: [Layout; 2], pools: Vec<(String, String)>,
    spec: Option<Value>, realm: i64,
    pub focus: Option<usize>, src: Option<usize>, pub grim: bool, panel: usize, over: bool, anim: usize, oi: usize, gkey: String,
    mode: Cell<usize>, scroll: Cell<(usize, usize)>, follow: Cell<bool>, hits: RefCell<Vec<(Rect, Hit)>>,
    cast: RefCell<CastView>, t0: Cell<Instant>, info: RefCell<Option<(String, HeroInfo)>>,
}

impl Screen {
    /// Re-read on open; a bad save never panics the view (evomap / LPC behind catch_unwind).
    pub fn open(dir: PathBuf, grim: bool) -> Screen {
        use crate::power::{ascend, power, skillatoms as sa};
        let sheet = charsheet::parse(&dir);
        let d2 = dir.clone();
        let m = std::panic::catch_unwind(move || crate::power::evomap::map(&d2))
            .unwrap_or_else(|_| json!({"genre": "", "ceiling": "", "seed": 0, "owned": [], "witnessed": []}));
        let owned = m["owned"].as_array().cloned().unwrap_or_default();
        let chs = chains(&sheet, &owned);
        let lays = [NODE_W.0, NODE_W.1].map(|nw| layout(&chs, chain_edges(&sheet, &chs), nw));
        let prof = power::profile_of(&dir);
        let names: Vec<String> = hero_info(&dir, "", None).tracks.into_iter().map(|t| t.name).collect();
        let pools = chs.iter().map(|c| {
            let pf = power::pool_for_atoms_k(&sa::roles(&c.atoms), &prof, &sa::power(&c.atoms), Some(&names), &c.atoms);
            let w = pf["word"].as_str().unwrap_or("").to_string();
            if names.contains(&w) { (capitalize(&w), power::pool_role(&w, Some(&prof))) } else { (String::new(), String::new()) }
        }).collect();
        let d3 = dir.clone();
        let spec = std::panic::catch_unwind(move || crate::ui::stage::save_look_spec(&d3, "@protagonist")).ok().flatten();
        let focus = chs.iter().position(|c| c.state == "affordable").or((!chs.is_empty()).then_some(0));
        let mut s = Screen { realm: ascend::realm(&dir), dir, sheet, m, chs, lays, pools, spec, focus, src: None, grim: false, panel: 0,
            over: false, anim: 0, oi: 0, gkey: "o0".into(), mode: Cell::new(0), scroll: Cell::new((0, 0)), follow: Cell::new(true),
            hits: RefCell::default(), cast: RefCell::default(), t0: Cell::new(Instant::now()), info: RefCell::new(None) };
        if grim { s.toggle_grim(); }
        s
    }

    /// The focused chain's current node (the 📌 pin's target).
    pub fn focused_node(&self) -> Option<&Node> { self.focus.and_then(|i| self.chs.get(i)).map(|c| &self.sheet.tree[c.cur]) }

    pub fn title(&self) -> &'static str { if self.grim { "GRIMOIRE" } else { "SKILL TREE" } }

    pub fn hint(&self) -> String {
        let mode = self.mode.get();
        let mut ks: Vec<String> = if self.grim { vec!["↑↓ path", "←→ skill", "a anim", "g tree", "esc back"] }
            else { vec!["←↑↓→ node", "enter buy", "f fuse with…", "a anim", "g grimoire", "i bag", "esc back"] }.into_iter().map(String::from).collect();
        if mode == 1 && !self.grim { let n = ks.len(); ks.insert(n - 2, "d detail".into()); }
        if mode == 2 {
            let n = ks.len();
            ks.insert(n - 1, format!("tab {}", PANELS.iter().enumerate().filter(|p| p.0 != self.panel).map(|p| p.1.to_lowercase()).collect::<Vec<_>>().join("/")));
        }
        ks.join(" · ")
    }

    fn rows(&self) -> Vec<Value> { crate::power::evomap::rows(&self.m) }
    fn has_owned(&self) -> bool { self.m["owned"].as_array().is_some_and(|a| !a.is_empty()) }

    fn toggle_grim(&mut self) {
        (self.grim, self.src, self.anim) = (!self.grim, None, 0);
        if self.grim {
            self.gkey = if self.has_owned() { format!("o{}", self.oi) }
                else { self.rows().iter().filter_map(|r| r["k"].as_str()).find(|k| !k.is_empty()).unwrap_or("").to_string() };
        }
        self.scroll.set((0, 0));
        self.follow.set(true);
    }

    fn set_gkey(&mut self, k: String) {
        if let Some(n) = k.strip_prefix('o').and_then(|r| r.split('.').next()).and_then(|x| x.parse().ok()) { self.oi = n; }
        self.gkey = k;
        self.follow.set(true);
    }

    fn step(&mut self, dx: i64, dy: i64) {
        if self.grim {
            let n = self.m["owned"].as_array().map_or(0, |a| a.len());
            if dx != 0 && n > 0 {
                self.set_gkey(format!("o{}", (self.oi as i64 + dx).rem_euclid(n as i64)));
            } else if dy != 0 {
                let ks: Vec<String> = if n > 0 { grim_keys(&self.m, self.oi) }
                    else { self.rows().iter().filter_map(|r| r["k"].as_str()).filter(|k| !k.is_empty()).map(String::from).collect() };
                if !ks.is_empty() {
                    let i = ks.iter().position(|k| *k == self.gkey).map_or(-1, |i| i as i64);
                    self.set_gkey(ks[(i + dy).clamp(0, ks.len() as i64 - 1) as usize].clone());
                }
            }
            return;
        }
        let Some(f) = self.focus else { return };
        let boxes = &self.lays[(self.mode.get() == 2) as usize].boxes;
        let (fx_, fy) = (boxes[f].0 as i64, boxes[f].1 as i64);
        let best = boxes.iter().enumerate().filter_map(|(i, &(x, y, _))| {
            let (ax, ay) = (x as i64 - fx_, y as i64 - fy);
            let along = ax * dx + ay * dy;
            (i != f && along > 0).then(|| (along + 2 * (ax * dy + ay * dx).abs(), i)) // prefer straight ahead
        }).min_by_key(|p| p.0);
        if let Some((_, i)) = best { self.focus = Some(i); self.follow.set(true); }
    }

    /// Fusion picked: a ready fusion -> an app line asking the GM to stage it. Else buy the focused chain's next node
    /// when the DP cover it (an app line too: the GM spends DP, code never does).
    fn enter(&mut self) -> Out {
        let Some(f) = self.focus.filter(|_| !self.grim) else { return Out::None };
        if let Some(s) = self.src {
            if let (Some(a), Some(b)) = (&self.chs[s].owned, &self.chs[f].owned) {
                if s != f {
                    let ls = fusion_lines(&self.m, a, Some(b), &[], self.realm);
                    if fusion_ready(&ls) {
                        let line = format!("(The player asks to fuse {} with {}: {}; {}. The GM names the new skill and stages it.)",
                            a["name"].as_str().unwrap_or(""), b["name"].as_str().unwrap_or(""), ls[1].1, ls[2].1);
                        self.src = None;
                        return Out::Queue(line);
                    }
                }
            }
            return Out::None;
        }
        let c = &self.chs[f];
        let Some(i) = (if c.state == "owned" { c.nxt } else { Some(c.cur) }) else { return Out::None };
        let n = &self.sheet.tree[i];
        if node_state(&self.sheet, n) == "affordable" {
            Out::Queue(format!("(The player spends {} DP on {} from the skill tree.)", n.cost_dp, n.name))
        } else {
            Out::Notice(format!("{}: not buyable now ({} DP, you have {}).", n.name, n.cost_dp, self.sheet.dp))
        }
    }

    pub fn key(&mut self, k: KeyEvent) -> Out {
        match k.code {
            KeyCode::Esc if self.src.is_some() => self.src = None, // esc leaves the fusion pick first
            KeyCode::Esc | KeyCode::Char('k') => return Out::Close,
            KeyCode::Char('g') => self.toggle_grim(),
            KeyCode::Enter => return self.enter(),
            KeyCode::Char('f') if !self.grim => if let Some(f) = self.focus {
                self.src = if self.src.is_some() || self.chs[f].owned.is_none() { None } else { Some(f) };
            },
            KeyCode::Char('a') => self.anim += 1,
            KeyCode::Char('d') if self.mode.get() == 1 => self.over = !self.over,
            KeyCode::Tab if self.mode.get() == 2 => self.panel = (self.panel + 1) % PANELS.len(),
            KeyCode::BackTab if self.mode.get() == 2 => self.panel = (self.panel + PANELS.len() - 1) % PANELS.len(),
            KeyCode::Left => self.step(-1, 0),
            KeyCode::Right => self.step(1, 0),
            KeyCode::Up => self.step(0, -1),
            KeyCode::Down => self.step(0, 1),
            _ => {}
        }
        Out::None
    }

    /// Click = select (a node / a map key); the wheel scrolls the middle canvas.
    pub fn mouse(&mut self, m: &MouseEvent) -> Out {
        use crate::ui::pointer::{act, inside, Act};
        match act(m) {
            Some(Act::Wheel(_, _, d)) => {
                let (sx, sy) = self.scroll.get();
                self.scroll.set((sx, (sy as i64 + 3 * d as i64).max(0) as usize)); // clamped by the next draw
                self.follow.set(false);
            }
            Some(Act::Click(x, y)) => {
                let hit = self.hits.borrow().iter().rev().find(|(r, _)| inside(*r, x, y)).map(|h| h.1.clone());
                match hit {
                    Some(Hit::Node(i)) => { self.focus = Some(i); self.follow.set(true); }
                    Some(Hit::Key(k)) => self.set_gkey(k),
                    None => {}
                }
            }
            None => {}
        }
        Out::None
    }

    /// (skillview cast, the owned evomap entry, locked) of the focused chain, or of the Grimoire's centre skill.
    fn cast_of(&self, c: Option<&Chain>) -> (Option<Value>, Option<Value>, bool) {
        use crate::power::skillview::cast;
        if self.grim {
            let o = self.m["owned"].get(self.oi).cloned();
            return (o.as_ref().map(|o| cast(&strs(&o["atoms"]))), o, false);
        }
        match c { Some(c) => (Some(cast(&c.atoms)), c.owned.clone(), c.state == "locked"), None => (None, None, false) }
    }

    fn node_lines(&self, c: Option<&Chain>, w: usize, t: &Theme) -> Vec<Line<'static>> {
        let fg = |c: Color| Style::default().fg(c);
        let bold = |c: Color| fg(c).add_modifier(Modifier::BOLD);
        if self.grim {
            if !self.has_owned() && !self.gkey.starts_with('w') { return vec![]; }
            return crate::power::evomap::detail(&self.m, &self.gkey).into_iter().map(|(st, x)| Line::styled(x, match st.as_str() {
                "title" | "accent" => bold(t.accent), "text" => fg(t.text), "bad" => fg(t.bad), _ => t.muted(),
            })).collect();
        }
        let Some(c) = c else { return vec![Line::styled("No skills yet.", t.muted().add_modifier(Modifier::ITALIC))] };
        let (sh, tree) = (&self.sheet, &self.sheet.tree);
        let n = &tree[c.cur];
        let mut out = vec![];
        if c.state == "owned" { out.push(Line::styled(format!("{} {}", pips(c.rank), c.rank_name), fg(t.accent))); }
        // python views.node_detail
        out.push(Line::styled(n.name.clone(), bold(t.accent)));
        out.push(Line::styled(format!("{} · tier {} · {}", if n.kind.is_empty() { "node" } else { &n.kind }, n.tier,
            if n.branch.is_empty() { "—" } else { &n.branch }), t.muted()));
        let state = node_state(sh, n);
        let short = n.cost_dp - sh.dp;
        let (lab, st) = match state {
            "owned" => ("● owned".to_string(), bold(t.accent)),
            "affordable" => ("◈ available — can buy".into(), bold(GOOD)),
            "available" => (if short > 0 { format!("○ need {short} more DP") } else { "○ available — requirements missing".into() }, bold(t.text)),
            _ => ("× locked".into(), bold(t.muted)),
        };
        out.push(Line::styled(lab, st));
        if state != "owned" {
            out.push(Line::from(vec![Span::styled(format!("cost {} DP", n.cost_dp), fg(t.text)),
                Span::styled(format!(" · you have {}", sh.dp), fg(if short <= 0 { GOOD } else { t.bad }))]));
        }
        for ((rid, mn), met) in charsheet::requirement_status(sh, n) {
            let name = find_node(tree, &rid, mn).map_or(rid.clone(), |j| tree[j].name.clone());
            out.push(Line::from(vec![Span::styled(if met { "✓ " } else { "✗ " }, bold(if met { GOOD } else { t.bad })),
                Span::styled(trunc(&(name + &mn.map_or(String::new(), |m| format!(" ≥ {m}"))), w.saturating_sub(2)), if met { fg(t.text) } else { t.muted() })]));
        }
        if !n.since.is_empty() { out.push(Line::styled(format!("since {}", n.since), t.muted())); }
        out.push(if n.desc.is_empty() { Line::styled("(no description yet)", fg(t.frame).add_modifier(Modifier::ITALIC)) }
            else { Line::styled(n.desc.clone(), fg(t.text).add_modifier(Modifier::ITALIC)) });
        let fx = crate::power::skillfx::fx_detail(&self.dir, &n.name); // python views.fx_detail
        if !fx.is_empty() { out.push(Line::raw("")); }
        for l in fx {
            let st = if l.starts_with("flaws:") { t.muted() } else if l.starts_with("uses ") { fg(t.accent) } else { fg(t.text) };
            out.push(Line::styled(l, st));
        }
        if let (Some(i), "owned") = (c.nxt, c.state) {
            let nx = &tree[i];
            let st = node_state(sh, nx);
            out.push(Line::styled(format!("{} next: {} · {} DP", match st { "affordable" => '◈', "available" => '○', _ => '×' }, nx.name, nx.cost_dp),
                if st == "affordable" { bold(GOOD) } else { t.muted() }));
        }
        if let Some(e) = c.owned.as_ref().and_then(|o| o["next"].as_array()).and_then(|a| a.iter().min_by_key(|x| x["distance"].as_i64().unwrap_or(0))) {
            out.push(Line::styled(format!("evolves: {} → {}", e["edge"].as_str().unwrap_or(""), e["unlock"].as_str().unwrap_or("")), fg(t.accent)));
        }
        out
    }

    fn fuse_lines(&self, c: Option<&Chain>, t: &Theme) -> Vec<Line<'static>> {
        let a = match self.src { Some(s) => self.chs.get(s), None => c };
        let Some((a, ao)) = a.and_then(|a| a.owned.as_ref().map(|o| (a, o))) else {
            return vec![Line::styled("Fusion needs an owned skill.", t.muted().add_modifier(Modifier::ITALIC))];
        };
        let mut b = None;
        if let (Some(s), Some(f)) = (self.src, self.focus) {
            if f != s {
                match &self.chs[f].owned {
                    Some(o) => b = Some(o),
                    None => return vec![Line::styled(format!("{} + …", ao["name"].as_str().unwrap_or("")), t.muted()),
                                        Line::styled("pick a second OWNED skill", t.muted())],
                }
            }
        }
        let others: Vec<&Value> = self.chs.iter().filter(|x| x.key != a.key).filter_map(|x| x.owned.as_ref()).collect();
        fusion_lines(&self.m, ao, b, &others, self.realm).into_iter().map(|(k, s)| Line::styled(s, match k {
            "good" => Style::default().fg(GOOD), "frame" => Style::default().fg(t.frame), "head" => Style::default().fg(t.text).add_modifier(Modifier::BOLD),
            "accent" => Style::default().fg(t.accent), "bad" => Style::default().fg(t.bad), _ => t.muted(),
        })).collect()
    }

    /// The three widths: >= 120 HERO | TREE | NODE+FUSION; 100..119 HERO | TREE (+ the `d` strip); < 100 one panel (tab).
    #[allow(clippy::too_many_arguments)]
    pub fn draw(&self, buf: &mut Buffer, a: Rect, full_w: u16, t: &Theme, hover: Option<(u16, u16)>, now: Instant, art: Option<&Asset>) {
        let mode = if full_w >= 120 { 0 } else if full_w >= 100 { 1 } else { 2 };
        self.mode.set(mode);
        let hov = if self.grim { None } else {
            hover.and_then(|(x, y)| self.hits.borrow().iter().rev().find(|(r, _)| crate::ui::pointer::inside(*r, x, y))
                .and_then(|h| if let Hit::Node(i) = h.1 { Some(i) } else { None }))
        };
        self.hits.borrow_mut().clear();
        let c = hov.or(self.focus).and_then(|i| self.chs.get(i));
        let (hero, mid, side, over) = if mode == 2 {
            match self.panel { 0 => (None, Some(a), None, None), 1 => (Some(a), None, None, None), _ => (None, None, Some(a), None) }
        } else {
            let hw = (if mode == 0 { HERO_W.0 } else { HERO_W.1 }).min(a.width);
            let sw = if mode == 0 { SIDE_W.min(a.width - hw) } else { 0 };
            let mut m = Rect::new(a.x + hw, a.y, a.width - hw - sw, a.height);
            let side = (mode == 0).then(|| Rect::new(m.right(), a.y, sw, a.height));
            let over = (mode == 1 && self.over).then(|| {
                let h = OVER_H.min(m.height.saturating_sub(4));
                m.height -= h;
                Rect::new(m.x, m.bottom(), m.width, h)
            });
            (Some(Rect { width: hw, ..a }), Some(m), side, over)
        };
        let window = |buf: &mut Buffer, r: Rect, title: &str, sub: &str| -> Rect {
            let mut b = Block::bordered().border_style(Style::default().fg(t.frame)).title(Span::styled(format!(" {title} "), t.label()));
            if !sub.is_empty() { b = b.title_bottom(Line::styled(format!(" {sub} "), t.muted()).right_aligned()); }
            let i = b.inner(r);
            b.render(r, buf);
            i
        };
        if let Some(r) = mid {
            let derived = if self.sheet.tree_derived { " · derived from your sheet" } else { "" };
            let inner = if self.grim { window(buf, r, "GRIMOIRE · evolution map", GRIM_LEGEND) }
                else { window(buf, r, "SKILL TREE", &format!("{LEGEND}{derived}")) };
            let (g, hits, want) = if self.grim {
                let (g, h) = if mode == 2 || !self.has_owned() {
                    let rs = self.rows();
                    let fi = rs.iter().position(|r| r["k"] == self.gkey.as_str()).unwrap_or(0);
                    grim_rows(&rs, fi, t)
                } else { grim_grid(&self.m, self.oi, &self.gkey, (inner.width as usize).max(20), t) };
                (g, h.into_iter().map(|(x0, y0, x1, y1, k)| (x0, y0, x1, y1, Hit::Key(k))).collect::<Vec<_>>(), Hit::Key(self.gkey.clone()))
            } else if self.chs.is_empty() {
                let mut g = Grid::new(60, 1);
                g.put(0, 0, "no skills yet — the GM adds them as the story offers paths", t.muted());
                (g, vec![], Hit::Node(usize::MAX))
            } else {
                let lay = &self.lays[(mode == 2) as usize];
                let g = tree_grid(&self.chs, lay, self.focus, self.src, &self.pools, t);
                let hs = lay.boxes.iter().enumerate().map(|(i, &(bx, by, _))| (bx, by, bx + lay.nw, by + NH, Hit::Node(i))).collect();
                (g, hs, Hit::Node(self.focus.unwrap_or(usize::MAX)))
            };
            // scroll: follow the focus (keys / clicks), else where the wheel left it; clamp
            let (vw, vh) = (inner.width as usize, inner.height as usize);
            let (mut sx, mut sy) = self.scroll.get();
            if self.follow.get() {
                if let Some(&(x0, y0, x1, y1, _)) = hits.iter().find(|h| h.4 == want) {
                    if x0 < sx { sx = x0 } else if x1 > sx + vw { sx = x1.saturating_sub(vw).min(x0) }
                    if y0 < sy { sy = y0 } else if y1 > sy + vh { sy = y1.saturating_sub(vh).min(y0) }
                }
            }
            (sx, sy) = (sx.min(g.w.saturating_sub(vw)), sy.min(g.h.saturating_sub(vh)));
            self.scroll.set((sx, sy));
            paint_grid(buf, inner, &g, sx, sy, t);
            for (x0, y0, x1, y1, h) in hits {
                let (cx0, cy0) = (x0.max(sx) - sx, y0.max(sy) - sy);
                let (cx1, cy1) = (x1.saturating_sub(sx).min(vw), y1.saturating_sub(sy).min(vh));
                if cx0 < cx1 && cy0 < cy1 {
                    self.hits.borrow_mut().push((Rect::new(inner.x + cx0 as u16, inner.y + cy0 as u16, (cx1 - cx0) as u16, (cy1 - cy0) as u16), h));
                }
            }
        }
        if let Some(r) = hero {
            let (cast, owner, locked) = self.cast_of(c);
            let chs = cast.as_ref().map(chips).unwrap_or_default();
            let on = if chs.is_empty() { String::new() } else { chs[self.anim % chs.len()].clone() };
            let title = owner.as_ref().map_or("HERO".to_string(), |o| o["name"].as_str().unwrap_or("").to_uppercase())
                + &if on.is_empty() { String::new() } else { format!(" · {on}") };
            let inner = window(buf, r, &title, "");
            let ok = owner.as_ref().map_or(String::new(), |o| o["name"].as_str().unwrap_or("").to_string());
            if self.info.borrow().as_ref().map(|i| &i.0) != Some(&ok) {
                *self.info.borrow_mut() = Some((ok, hero_info(&self.dir, self.m["genre"].as_str().unwrap_or(""), owner.as_ref())));
            }
            let lines = hero_lines(&self.info.borrow().as_ref().unwrap().1, inner.width as usize, &chs, &on, t);
            let rows = ((inner.height as i64 - lines.len() as i64 - 1).clamp(6, CAST_ROWS_MAX as i64) as u16).min(inner.height);
            let cast = cast.map(|cv| if cv["row"].as_str() != Some(on.as_str()) { anim_cast(&cv, &on) } else { cv });
            let mut cv = self.cast.borrow_mut();
            let before = (cv.key.clone(), cv.cast.clone(), cv.locked);
            cv.show(self.spec.as_ref(), cast, locked);
            if before != (cv.key.clone(), cv.cast.clone(), cv.locked) { self.t0.set(now); }
            cv.tick = now.saturating_duration_since(self.t0.get()).as_millis() as i64 / DRAW_MS; // the 8 fps tick
            cv.draw(buf, Rect { height: rows, ..inner }, t);
            Paragraph::new(lines).render(Rect { y: inner.y + rows, height: inner.height - rows, ..inner }, buf);
        }
        for (r, stacked) in [(side, true), (over, false)] {
            let Some(r) = r else { continue };
            let fuse = !self.grim;
            let (nr, fr) = match (fuse, stacked) {
                (false, _) => (r, None),
                (true, true) => { let h = r.height / 2; (Rect { height: h, ..r }, Some(Rect { y: r.y + h, height: r.height - h, ..r })) }
                (true, false) => { let w = r.width / 2; (Rect { width: w, ..r }, Some(Rect { x: r.x + w, width: r.width - w, ..r })) }
            };
            let mut ni = window(buf, nr, if self.grim { "GRIMOIRE NODE" } else { "NODE" }, "");
            if let Some(a) = art.filter(|_| !self.grim && stacked && ni.height > 12) { // player-assets.md: the node's imported art
                let px = crate::art::pixel_scene::fit(assetui::pixels(a), 16, 8);
                assetui::paint(buf, Rect::new(ni.x + 1, ni.y, 16, 8).intersection(ni), &px, t.panel);
                ni = Rect { y: ni.y + 8, height: ni.height - 8, ..ni };
            }
            Paragraph::new(self.node_lines(c, ni.width as usize, t)).wrap(Wrap { trim: true }).render(ni, buf);
            if let Some(fr) = fr {
                let fi = window(buf, fr, "FUSION PREVIEW", if self.src.is_some() { "enter: ask the GM" } else { "f fuse" });
                Paragraph::new(self.fuse_lines(c, t)).wrap(Wrap { trim: true }).render(fi, buf);
            }
        }
    }
}
