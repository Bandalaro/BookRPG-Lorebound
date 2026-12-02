//! charsheet.rs — inventory + skill-tree save format: parse the sheet, derive a tree for old saves,
//! and write app-side equip changes (docs/features/inventory-and-skill-tree.md, "Save format
//! v-next" + "App-side equipping"). Twin of python/rpgtui/items/charsheet.py; both pinned by
//! python/rpgtui/data/charsheet_vectors.json (`cargo test charsheet`).
//!
//! The app writes ONLY equip changes: the `slot` column of CHARACTER.md's item table (an old
//! 2-column table is upgraded to the 5-column form in place, every other line byte-identical) and
//! the STATE `equipped` mirror row. equip() returns the change line for the next player message.
#![allow(dead_code)] // the inventory / skill-tree views wire this in

use crate::memory::ftsindex::looks::split_sections;
use crate::core::validate::{parse_tables, Row};
use serde::Serialize;
use std::collections::BTreeMap;

use std::path::Path;

pub const SLOTS: [&str; 7] = ["main-hand", "off-hand", "both-hands", "body", "armor", "head", "accessory"]; // body = outfit; armor = worn OVER body
const KINDS: [&str; 9] = ["weapon", "armor", "outfit", "shield", "tool", "consumable", "trinket", "key", "misc"];
const MAX_RATING: i64 = 5; // attributes / skills are 0-5; abilities cap at ability_tiers.len()
const BRANCHES: [(&str, &str, &str, &str); 3] = [
    ("attributes", "attr", "Attributes", "attribute"),
    ("skills", "sk", "Skills", "skill"),
    ("abilities", "ab", "Abilities", "ability"),
];

#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct Item { pub item: String, pub kind: String, pub slot: String, pub qty: i64, pub note: String }

#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct Resource { pub name: String, pub amount: String }

#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct Stat { pub name: String, pub rating: i64, pub desc: String }

#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct Costs { pub skill: [i64; 2], pub attribute: [i64; 2], pub specialization: [i64; 2], pub ability_tiers: Vec<i64> }

impl Default for Costs {
    fn default() -> Self {
        Costs { skill: [2, 2], attribute: [6, 4], specialization: [3, 3], ability_tiers: vec![4, 8, 14, 22] }
    }
}

#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct Node {
    pub node: String, pub name: String, pub branch: String, pub kind: String, pub tier: i64,
    pub requires: Vec<(String, Option<i64>)>, pub cost_dp: i64, pub status: String,
    pub desc: String, pub since: String,
}

#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct Sheet {
    pub items: Vec<Item>,
    pub resources: Vec<Resource>,
    pub equipped: BTreeMap<String, String>, // every SLOTS key; "" = empty
    pub equipped_source: String,            // character | state | none
    pub mirror_ok: bool,                    // STATE `equipped` row agrees with the slot column
    pub attributes: Vec<Stat>,
    pub skills: Vec<Stat>,
    pub abilities: Vec<Stat>,
    pub dp: i64,
    pub costs: Costs,
    pub tree_derived: bool,
    pub tree: Vec<Node>,
}

fn read(p: &Path) -> String {
    crate::core::store::read_to_string(p).unwrap_or_default()
}

/// First run of ASCII digits, else `default`.
fn int(s: &str, default: Option<i64>) -> Option<i64> {
    let d: String = s.chars().skip_while(|c| !c.is_ascii_digit()).take_while(|c| c.is_ascii_digit()).collect();
    if d.is_empty() { default } else { d.parse().ok().or(default) }
}

pub fn slug(s: &str) -> String {
    let mut out = String::new();
    for c in s.to_lowercase().chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() {
            out.push(c);
        } else if !out.ends_with('-') {
            out.push('-');
        }
    }
    out.trim_matches('-').to_string()
}

fn cells(line: &str) -> Vec<String> {
    let s = line.trim();
    let s = s.strip_prefix('|').unwrap_or(s);
    let s = s.strip_suffix('|').unwrap_or(s);
    s.split('|').map(|c| c.trim().to_string()).collect()
}

fn is_sep(line: &str) -> bool {
    let s = line.trim();
    s.starts_with('|')
        && cells(s).iter().all(|c| {
            let c = c.strip_prefix(':').unwrap_or(c);
            let c = c.strip_suffix(':').unwrap_or(c);
            !c.is_empty() && c.bytes().all(|b| b == b'-')
        })
}

fn get(c: &[String], i: usize) -> String {
    c.get(i).cloned().unwrap_or_default()
}

fn rget(r: &Row, k: &str) -> String {
    r.get(k).unwrap_or("").to_string()
}

/// first-wins `| field | value |` map keyed by the lowercased first cell.
fn fields(rows: &[Row]) -> BTreeMap<String, String> {
    let mut out = BTreeMap::new();
    for r in rows {
        let p = r.pairs();
        if p.len() >= 2 {
            out.entry(p[0].1.to_lowercase()).or_insert_with(|| p[1].1.clone());
        }
    }
    out
}

struct ItemTable { hdr: usize, sep: Option<usize>, cols: Vec<String>, rows: Vec<usize> }

/// Item tables (a header with an `item` column) inside `## Equipment...` sections.
fn item_tables(lines: &[String]) -> Vec<ItemTable> {
    let (mut out, mut in_eq, mut i, n) = (Vec::new(), false, 0, lines.len());
    while i < n {
        let s = lines[i].trim_end_matches('\r');
        if let Some(h) = s.strip_prefix("## ") {
            in_eq = h.trim().to_lowercase().starts_with("equipment");
            i += 1;
            continue;
        }
        if !(in_eq && s.trim().starts_with('|')) {
            i += 1;
            continue;
        }
        let mut j = i;
        while j < n && lines[j].trim().starts_with('|') {
            j += 1;
        }
        let cols: Vec<String> = cells(&lines[i]).iter().map(|c| c.to_lowercase()).collect();
        if let Some(ii) = cols.iter().position(|c| c == "item") {
            let sep = if i + 1 < j && is_sep(&lines[i + 1]) { Some(i + 1) } else { None };
            let rows = (i + 1..j).filter(|&k| !is_sep(&lines[k]) && !get(&cells(&lines[k]), ii).is_empty()).collect();
            out.push(ItemTable { hdr: i, sep, cols, rows });
        }
        i = j;
    }
    out
}

fn col(cols: &[String], c: &[String], k: &str) -> String {
    cols.iter().position(|x| x == k).map(|i| get(c, i)).unwrap_or_default()
}

fn item(cols: &[String], c: &[String]) -> Item {
    let (kind, slot) = (col(cols, c, "kind").to_lowercase(), col(cols, c, "slot").to_lowercase());
    Item {
        item: col(cols, c, "item"),
        kind: if KINDS.contains(&kind.as_str()) { kind } else { "misc".into() },
        slot: if SLOTS.contains(&slot.as_str()) || slot == "pack" { slot } else { "pack".into() },
        qty: int(&col(cols, c, "qty"), Some(1)).unwrap(),
        note: col(cols, c, "note"),
    }
}

fn kv_list(s: &str, sep: char) -> Vec<(String, String)> {
    s.split(sep)
        .filter_map(|p| {
            let (k, v) = p.split_once('=').unwrap_or((p, ""));
            (!k.trim().is_empty()).then(|| (k.trim().to_string(), v.trim().to_string()))
        })
        .collect()
}

fn equipped_of(items: &[Item], slots: &[String]) -> BTreeMap<String, String> {
    let mut eq: BTreeMap<String, String> = SLOTS.iter().map(|s| (s.to_string(), String::new())).collect();
    for (it, s) in items.iter().zip(slots) {
        if s != "pack" && eq.get(s).map_or(false, |v| v.is_empty()) {
            eq.insert(s.clone(), it.item.clone());
        }
    }
    eq
}

/// Byte positions where `key` occurs at a word boundary, followed by `\s*=\s*`; returns the rest.
fn after_key<'a>(s: &'a str, key: &str) -> Vec<&'a str> {
    let mut out = Vec::new();
    for (i, _) in s.match_indices(key) {
        let prev = s[..i].chars().last();
        if prev.map_or(false, |c| c.is_alphanumeric() || c == '_') {
            continue;
        }
        let rest = s[i + key.len()..].trim_start();
        if let Some(r) = rest.strip_prefix('=') {
            out.push(r.trim_start());
        }
    }
    out
}

fn digits(s: &str) -> Option<(i64, &str)> {
    let n = s.bytes().take_while(|b| b.is_ascii_digit()).count();
    if n == 0 { None } else { Some((s[..n].parse().ok()?, &s[n..])) }
}

/// `"a+b*r"` (quote, `*` optional, spaces anywhere).
fn linear(s: &str) -> Option<[i64; 2]> {
    let s = s.strip_prefix('"').unwrap_or(s).trim_start();
    let (a, s) = digits(s)?;
    let s = s.trim_start().strip_prefix('+')?.trim_start();
    let (b, s) = digits(s)?;
    let s = s.trim_start();
    let s = s.strip_prefix('*').unwrap_or(s).trim_start();
    s.starts_with('r').then_some([a, b])
}

fn costs_of(campaign: &str) -> Costs {
    let mut c = Costs::default();
    let f = fields(&parse_tables(campaign));
    let s = f.get("advancement_costs").map(String::as_str).unwrap_or("");
    for (k, slot) in [("skill", &mut c.skill), ("attribute", &mut c.attribute), ("specialization", &mut c.specialization)] {
        if let Some(v) = after_key(s, k).into_iter().find_map(linear) {
            *slot = v;
        }
    }
    for r in after_key(s, "ability_tiers") {
        let Some(body) = r.strip_prefix('[') else { continue };
        let Some(end) = body.find(']') else { continue };
        let inner = &body[..end];
        if !inner.chars().all(|ch| ch.is_ascii_digit() || ch == ',' || ch.is_whitespace()) {
            continue;
        }
        let tiers: Vec<i64> = inner.split(',').filter(|x| !x.trim().is_empty()).filter_map(|x| x.trim().parse().ok()).collect();
        if !tiers.is_empty() {
            c.ability_tiers = tiers;
        }
        break;
    }
    c
}

/// DP to reach `tier` (resolution §6: a + b*r for the new rating r; ability rank N = tiers[N-1]).
pub fn cost(c: &Costs, kind: &str, tier: i64) -> Option<i64> {
    let lin = |[a, b]: [i64; 2]| Some(a + b * tier);
    match kind {
        "ability" => (tier >= 1).then(|| c.ability_tiers.get(tier as usize - 1).copied()).flatten(),
        "skill" => lin(c.skill),
        "attribute" => lin(c.attribute),
        "specialization" => lin(c.specialization),
        _ => None,
    }
}

fn requires(s: &str) -> Vec<(String, Option<i64>)> {
    s.split(',')
        .map(str::trim)
        .filter(|p| !p.is_empty() && !matches!(p.to_lowercase().as_str(), "-" | "none"))
        .map(|p| match p.split_once(">=") {
            Some((id, n)) => (id.trim().to_string(), int(n, None)),
            None => (p.to_string(), None),
        })
        .collect()
}

#[allow(clippy::too_many_arguments)]
fn node(node: String, name: String, branch: &str, kind: &str, tier: i64, requires: Vec<(String, Option<i64>)>,
        cost_dp: i64, status: &str, desc: String, since: String) -> Node {
    Node { node, name, branch: branch.into(), kind: kind.into(), tier, requires, cost_dp, status: status.into(), desc, since }
}

fn derive(sh: &Sheet) -> Vec<Node> {
    let mut out = Vec::new();
    for (key, pre, branch, kind) in BRANCHES {
        let table = match key { "attributes" => &sh.attributes, "skills" => &sh.skills, _ => &sh.abilities };
        for e in table {
            let (nid, r) = (format!("{pre}:{}", slug(&e.name)), e.rating);
            out.push(node(nid.clone(), e.name.clone(), branch, kind, r, vec![], cost(&sh.costs, kind, r).unwrap_or(0),
                          "owned", e.desc.clone(), String::new()));
            if let Some(nxt) = cost(&sh.costs, kind, r + 1) {
                if kind == "ability" || r < MAX_RATING {
                    out.push(node(format!("{nid}@{}", r + 1), format!("{} {}", e.name, r + 1), branch, kind, r + 1,
                                  vec![(nid, None)], nxt, "available", String::new(), String::new()));
                }
            }
        }
    }
    out
}

pub fn parse(dir: &Path) -> Sheet {
    let (ch, st, cp) = (read(&dir.join("CHARACTER.md")), read(&dir.join("STATE.md")), read(&dir.join("CAMPAIGN.md")));
    parse_text(&ch, &st, &cp)
}

/// parse() over the CHARACTER / STATE / CAMPAIGN text already in hand (the game.db doc bodies).
pub fn parse_text(ch: &str, st: &str, cp: &str) -> Sheet {
    let secs = split_sections(ch);
    let section_rows = |prefix: &str| -> Vec<Row> {
        secs.iter().filter(|(h, _)| h.to_lowercase().starts_with(prefix)).flat_map(|(_, b)| parse_tables(b)).collect()
    };
    let rows = |prefix: &str, key: &str| -> Vec<Row> {
        section_rows(prefix).into_iter().filter(|r| r.get(key).map_or(false, |v| !v.is_empty())).collect()
    };
    let state = fields(&parse_tables(&st));
    let lines: Vec<String> = ch.split('\n').map(String::from).collect();
    let (mut items, mut has_slot) = (Vec::new(), false);
    for t in item_tables(&lines) {
        has_slot = has_slot || t.cols.iter().any(|c| c == "slot");
        items.extend(t.rows.iter().map(|&i| item(&t.cols, &cells(&lines[i]))));
    }
    let mut state_eq: Vec<(String, String)> = Vec::new(); // dict semantics: last value wins, first position kept
    for (k, v) in kv_list(state.get("equipped").map(String::as_str).unwrap_or(""), ';') {
        if v.is_empty() {
            continue;
        }
        let k = k.to_lowercase();
        match state_eq.iter_mut().find(|(x, _)| *x == k) {
            Some(e) => e.1 = v,
            None => state_eq.push((k, v)),
        }
    }
    let mut source = if has_slot { "character" } else { "none" };
    if !has_slot && !state_eq.is_empty() {
        source = "state";
        for (s, name) in &state_eq {
            let found = items.iter_mut().find(|x| x.item.to_lowercase() == name.to_lowercase() && x.slot == "pack");
            if let Some(it) = found {
                if SLOTS.contains(&s.as_str()) {
                    it.slot = s.clone();
                }
            }
        }
    }
    let slots: Vec<String> = items.iter().map(|i| i.slot.clone()).collect();
    let equipped = equipped_of(&items, &slots);
    let mut mirror_ok = true;
    if has_slot && state.contains_key("equipped") {
        let a: BTreeMap<String, String> = state_eq.iter().map(|(k, v)| (k.clone(), v.to_lowercase())).collect();
        let b: BTreeMap<String, String> =
            equipped.iter().filter(|(_, v)| !v.is_empty()).map(|(k, v)| (k.clone(), v.to_lowercase())).collect();
        mirror_ok = a == b;
    }
    let resources = match state.get("resources") {
        Some(s) => kv_list(s, ',').into_iter().map(|(name, amount)| Resource { name, amount }).collect(),
        None => rows("equipment", "resource").iter().map(|r| Resource { name: rget(r, "resource"), amount: rget(r, "amount") }).collect(),
    };
    let stats = |prefix: &str, key: &str, rating_keys: &[&str]| -> Vec<Stat> {
        rows(prefix, key)
            .iter()
            .map(|r| {
                let rating = rating_keys.iter().find_map(|k| r.get(k).filter(|v| !v.is_empty())).unwrap_or("");
                Stat { name: rget(r, key), rating: int(rating, Some(0)).unwrap(), desc: rget(r, "desc") }
            })
            .collect()
    };
    let dp = int(state.get("dp").map(String::as_str).unwrap_or(""), None).unwrap_or_else(|| {
        let prog = fields(&section_rows("progression"));
        int(prog.get("dp").map(String::as_str).unwrap_or(""), Some(0)).unwrap()
    });
    let tree: Vec<Node> = rows("skill tree", "node")
        .iter()
        .map(|r| {
            let status = rget(r, "status");
            node(rget(r, "node"), r.get("name").filter(|v| !v.is_empty()).unwrap_or(r.get("node").unwrap_or("")).to_string(),
                 &rget(r, "branch"), &rget(r, "kind").to_lowercase(), int(&rget(r, "tier"), Some(0)).unwrap(),
                 requires(&rget(r, "requires")), int(&rget(r, "cost_dp"), Some(0)).unwrap(),
                 &if status.is_empty() { "locked".to_string() } else { status.to_lowercase() },
                 rget(r, "desc"), rget(r, "since"))
        })
        .collect();
    let mut sh = Sheet {
        items, resources, equipped, equipped_source: source.into(), mirror_ok,
        attributes: stats("attributes", "attribute", &["rating"]),
        skills: stats("skills", "skill", &["rating"]),
        abilities: stats("abilities", "ability", &["rank", "rating"]),
        dp, costs: costs_of(cp), tree_derived: tree.is_empty(), tree,
    };
    if sh.tree_derived {
        sh.tree = derive(&sh);
    }
    sh
}

// ------------------------------------------------------------------ tree helpers

fn base(r: &str) -> String {
    r.to_lowercase().split('@').next().unwrap_or("").to_string()
}

fn level(sh: &Sheet, rid: &str) -> Option<i64> {
    let b = base(rid);
    let (pre, name) = b.split_once(':').unwrap_or((b.as_str(), ""));
    let table = match pre { "attr" => Some(&sh.attributes), "sk" => Some(&sh.skills), "ab" => Some(&sh.abilities), _ => None };
    let mut best: Option<i64> = None;
    for e in table.into_iter().flatten().filter(|e| slug(&e.name) == name) {
        best = Some(best.map_or(e.rating, |x| x.max(e.rating)));
    }
    for n in sh.tree.iter().filter(|n| n.status == "owned" && base(&n.node) == b) {
        best = Some(best.map_or(n.tier, |x| x.max(n.tier)));
    }
    best
}

/// [((id, min), met)] — `id@N` without `>=` needs tier N of id.
pub fn requirement_status(sh: &Sheet, n: &Node) -> Vec<((String, Option<i64>), bool)> {
    n.requires
        .iter()
        .map(|(rid, mn)| {
            let need = mn.or_else(|| rid.split_once('@').and_then(|(_, t)| int(t, None)));
            let met = level(sh, rid).map_or(false, |l| need.map_or(true, |k| l >= k));
            ((rid.clone(), *mn), met)
        })
        .collect()
}

pub fn affordable(sh: &Sheet, n: &Node) -> bool {
    n.status != "owned" && n.cost_dp <= sh.dp && requirement_status(sh, n).iter().all(|(_, m)| *m)
}

// ------------------------------------------------------------------ equip (the only app write)

fn keep_cr(old: &str, new: String) -> String {
    if old.ends_with('\r') { new + "\r" } else { new }
}

fn row(c: &[String]) -> String {
    let parts: Vec<String> = c.iter().map(|x| if x.is_empty() { " ".into() } else { format!(" {x} ") }).collect();
    format!("|{}|", parts.join("|"))
}

fn write_character(text: &str, items: &[Item], new: &[String]) -> String {
    let mut lines: Vec<String> = text.split('\n').map(String::from).collect();
    let mut k = 0;
    for t in item_tables(&lines) {
        if let Some(si) = t.cols.iter().position(|c| c == "slot") {
            for &i in &t.rows {
                if new[k] != items[k].slot {
                    let mut c = cells(&lines[i]);
                    if c.len() <= si {
                        c.resize(si + 1, String::new());
                    }
                    c[si] = new[k].clone();
                    lines[i] = keep_cr(&lines[i], row(&c));
                }
                k += 1;
            }
        } else {
            // upgrade the old `| item | note |` table to the 5-column form
            lines[t.hdr] = keep_cr(&lines[t.hdr], "| item | kind | slot | qty | note |".into());
            if let Some(s) = t.sep {
                lines[s] = keep_cr(&lines[s], "|---|---|---|---|---|".into());
            }
            for &i in &t.rows {
                let it = &items[k];
                let c = [it.item.clone(), it.kind.clone(), new[k].clone(), it.qty.to_string(), it.note.clone()];
                lines[i] = keep_cr(&lines[i], row(&c));
                k += 1;
            }
        }
    }
    lines.join("\n")
}

fn state_value(eq: &BTreeMap<String, String>) -> String {
    let g = |s: &str| eq.get(s).cloned().unwrap_or_default();
    let mut parts = vec![format!("main-hand={}", g("main-hand")), format!("off-hand={}", g("off-hand"))];
    if !g("both-hands").is_empty() {
        parts.push(format!("both-hands={}", g("both-hands")));
    }
    parts.extend(["body", "armor", "head", "accessory"].iter().map(|s| format!("{s}={}", g(s))));
    parts.join("; ")
}

fn write_state(text: &str, value: &str) -> String {
    let mut lines: Vec<String> = text.split('\n').map(String::from).collect();
    let row = format!("| equipped | {value} |");
    let keys: Vec<Option<String>> = lines
        .iter()
        .map(|l| {
            let s = l.trim();
            s.starts_with('|').then(|| cells(s)[0].to_lowercase())
        })
        .collect();
    let pos = |k: &str| keys.iter().position(|x| x.as_deref() == Some(k));
    if let Some(i) = pos("equipped") {
        lines[i] = keep_cr(&lines[i], row);
    } else {
        let at = ["resources", "dp"].iter().find_map(|a| pos(a))
            .or_else(|| keys.iter().rposition(Option::is_some))
            .unwrap_or(lines.len().saturating_sub(1));
        let cr = lines.get(at).cloned().unwrap_or_default();
        lines.insert(at + 1, keep_cr(&cr, row));
    }
    lines.join("\n")
}

fn atomic(p: &Path, text: &str) -> Result<(), String> {
    crate::core::store::write_atomic(p, text).map_err(|e| e.to_string()) // disk: temp + rename; game.db: one transaction
}

/// What the hero wears, for the figure renderer (npckit `equip`): STATE.md's `equipped` row as written, slot ->
/// item, "" = empty (an old row without `armor=` stays without it); no row -> CHARACTER.md's slot column when it
/// has one; else None. python charsheet.equipped_row.
pub fn equipped_row(dir: &Path) -> Option<BTreeMap<String, String>> {
    let st = crate::core::validate::state_map(dir);
    if let Some(row) = crate::core::validate::map_get(&st, "equipped") {
        return Some(kv_list(row, ';').into_iter().map(|(k, v)| (k.to_lowercase(), v)).collect());
    }
    let sh = parse(dir);
    (sh.equipped_source == "character").then_some(sh.equipped)
}

/// Move `item` to `slot` (or "pack" to unequip). Ok(change line) / Err(reason).
pub fn equip(dir: &Path, item: &str, slot: &str) -> Result<String, String> {
    let slot = slot.trim().to_lowercase();
    if !SLOTS.contains(&slot.as_str()) && slot != "pack" {
        return Err(format!("unknown slot: {slot}"));
    }
    let sh = parse(dir);
    let items = &sh.items;
    let want = item.trim().to_lowercase();
    let Some(idx) = items.iter().position(|it| it.item.to_lowercase() == want) else {
        return Err(format!("no such item: {}", item.trim()));
    };
    if items[idx].slot == slot {
        return Err(format!("already in {slot}: {}", items[idx].item));
    }
    let clear: &[&str] = match slot.as_str() {
        "both-hands" => &["main-hand", "off-hand", "both-hands"],
        "main-hand" => &["main-hand", "both-hands"],
        "off-hand" => &["off-hand", "both-hands"],
        "pack" => &[],
        s => &SLOTS[SLOTS.iter().position(|x| *x == s).unwrap()..][..1],
    };
    let mut new: Vec<String> = items
        .iter()
        .enumerate()
        .map(|(i, it)| if i != idx && clear.contains(&it.slot.as_str()) { "pack".into() } else { it.slot.clone() })
        .collect();
    new[idx] = slot;
    // double-edged-items.md LOOT-09: a worn cursed piece stays put (twin: charsheet.py equip)
    for (i, it) in items.iter().enumerate() {
        if it.slot != "pack" && new[i] != it.slot {
            let why = crate::items::loot::bound(dir, &it.item);
            if !why.is_empty() {
                return Err(why);
            }
        }
    }
    let kg = if new[idx] == "pack" { String::new() } else { crate::items::loot::karma_gate(dir, &items[idx].item) }; // karma.md gates
    if !kg.is_empty() {
        return Err(kg);
    }
    let after = equipped_of(items, &new);
    let e = |s: &str, m: &BTreeMap<String, String>| m.get(s).filter(|v| !v.is_empty()).cloned().unwrap_or_else(|| "empty".into());
    let changes: Vec<String> = SLOTS
        .iter()
        .filter(|s| sh.equipped.get(**s) != after.get(**s))
        .map(|s| format!("{s}: {} -> {}", e(s, &sh.equipped), e(s, &after)))
        .collect();
    atomic(&dir.join("CHARACTER.md"), &write_character(&read(&dir.join("CHARACTER.md")), items, &new))?;
    if crate::core::store::is_file(&dir.join("STATE.md")) {
        atomic(&dir.join("STATE.md"), &write_state(&read(&dir.join("STATE.md")), &state_value(&after)))?;
    }
    if let Some(s) = crate::core::store::save_of(dir) {
        crate::core::store::derive(&s)?; // the character window reads the typed view
    }
    Ok(format!("[app: equipment changed outside the story — {}]", changes.join("; ")))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use serde_json::{json, Value};
    use std::path::PathBuf;

    fn fixture(files: &Value, n: usize) -> PathBuf {
        let d = std::env::temp_dir().join(format!("charsheet-{}-{n}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        for (name, t) in files.as_object().unwrap() {
            fs::write(d.join(name), t.as_str().unwrap().as_bytes()).unwrap();
        }
        d
    }

    #[test]
    fn charsheet_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/charsheet_vectors.json")).unwrap();
        let mut n = 0;
        for case in v["parse"].as_array().unwrap() {
            let d = fixture(&v["fixtures"][case["fixture"].as_str().unwrap()], n);
            let sh = parse(&d);
            fs::remove_dir_all(&d).unwrap();
            assert_eq!(serde_json::to_value(&sh).unwrap(), case["sheet"], "parse {}", case["fixture"]);
            for r in case["reqs"].as_array().into_iter().flatten() {
                let node = sh.tree.iter().find(|x| x.node == r["node"].as_str().unwrap()).unwrap();
                let st: Vec<Value> = requirement_status(&sh, node).into_iter().map(|((i, m), met)| json!([i, m, met])).collect();
                assert_eq!(Value::from(st), r["status"], "reqs {}", r["node"]);
                assert_eq!(Value::from(affordable(&sh, node)), r["affordable"], "affordable {}", r["node"]);
            }
            n += 1;
        }
        for case in v["equip"].as_array().unwrap() {
            let d = fixture(&v["fixtures"][case["fixture"].as_str().unwrap()], n);
            let got = match equip(&d, case["item"].as_str().unwrap(), case["slot"].as_str().unwrap()) {
                Ok(line) => {
                    let mut files = serde_json::Map::new();
                    for f in ["CHARACTER.md", "STATE.md"] {
                        if d.join(f).exists() {
                            files.insert(f.into(), Value::from(read(&d.join(f))));
                        }
                    }
                    json!({"ok": true, "line": line, "files": files})
                }
                Err(e) => json!({"ok": false, "error": e}),
            };
            let leftovers = fs::read_dir(&d).unwrap().filter(|e| e.as_ref().unwrap().path().extension().map_or(false, |x| x == "tmp")).count();
            fs::remove_dir_all(&d).unwrap();
            assert_eq!(leftovers, 0, "temp file left behind");
            assert_eq!(got, case["want"], "equip {case}");
            n += 1;
        }
        assert!(n > 0);
        // the figure renderer's view: the STATE row as written (old row: no armor key)
        let m = |kv: &[(&str, &str)]| kv.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect::<BTreeMap<_, _>>();
        let d = fixture(&v["fixtures"]["new"], 900);
        assert_eq!(equipped_row(&d), Some(m(&[("main-hand", "silver letter-opener"), ("off-hand", "reading lens"), ("body", "greyweave coat"), ("head", ""), ("accessory", "")])));
        equip(&d, "greyweave coat", "armor").unwrap();
        let r = equipped_row(&d).unwrap();
        assert!(r["armor"] == "greyweave coat" && r["body"].is_empty());
        fs::remove_dir_all(&d).unwrap();
        let d = fixture(&v["fixtures"]["nostate"], 901); // no STATE row: CHARACTER's slot column
        assert!(equipped_row(&d) == Some(parse(&d).equipped) && equipped_row(&d).unwrap()["both-hands"] == "maul");
        fs::write(d.join("CHARACTER.md"), "# CHARACTER\n").unwrap();
        assert_eq!(equipped_row(&d), None);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Real saves parse without panicking (READ-ONLY; skipped when the folder is absent).
    #[test]
    fn charsheet_real_save_smoke() {
        let Some(root) = crate::core::config::user_home().map(|h| h.join(".rpgtui").join("games")) else { return };
        let Ok(rd) = fs::read_dir(&root) else { return };
        for e in rd.flatten() {
            if e.path().join("CHARACTER.md").is_file() {
                let sh = parse(&e.path());
                assert!(!sh.tree.is_empty(), "{:?}", e.path());
            }
        }
    }
}
