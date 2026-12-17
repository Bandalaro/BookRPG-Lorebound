//! LPC look + wardrobe — twin of python/rpgtui/art/lpc_look.py (docs/features/lpc-look.md).
//! Data: python/rpgtui/data/lpc_look.json (+ the `harmony` section of lpc_vocab.json). Vectors: lpc_look_vectors.json.
//! Every character stays LPC; nothing here makes pixels from a photo. Layering of the hero's look, highest first:
//!     player override (LOOK.md slot rows) > equipped gear (item_look, grade = finish) > description words > harmonised fill
//! LOOK.md: | who | slot | item | color |  who = hero | npc:<id>; slot = a look slot, or item:<slug> = how that item
//! looks when worn; item - = keep, none = take off; color - = keep. Dropped from world packs.
use crate::{art::engine as E, art::lpc, art::lpc_words as w, art::pixelate};
use serde_json::{json, Value};
use std::collections::HashMap;
use std::path::Path;
use std::sync::{Arc, Mutex, OnceLock};

pub const DOC: &str = "LOOK.md";
const HEAD: &str = "# LOOK\n\nThe LPC look set in the app (/look, imported pictures); presentation only. Slots not listed follow \
the description and the gear.\n\n| who | slot | item | color |\n|---|---|---|---|\n";

#[derive(Clone, Debug, PartialEq)]
pub struct Row {
    pub item: String,
    pub color: String,
}
/// {slot | item:<slug>: row} in file order.
pub type Rows = Vec<(String, Row)>;
/// {who: rows} in file order.
pub type Looks = Vec<(String, Rows)>;
/// (slot, part, colour) — colour None = no key (Python None), "-" = keep the worn colour.
pub type Look = (String, String, Option<String>);
pub type Cell = Option<(u8, u8, u8)>;

fn keep(s: &str) -> bool {
    s.is_empty() || s == "-"
}

pub fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/lpc_look.json")).expect("lpc_look.json"))
}

fn strs(v: &Value) -> Vec<String> {
    v.as_array().map_or(vec![], |a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
}
fn truthy_arr(v: &Value) -> bool {
    v.as_array().is_some_and(|a| !a.is_empty())
}

/// Look rows lookup.
pub fn get<'a>(rows: &'a Rows, k: &str) -> Option<&'a Row> {
    rows.iter().find(|r| r.0 == k).map(|r| &r.1)
}
fn upsert<T>(v: &mut Vec<(String, T)>, k: &str, x: T) {
    match v.iter_mut().find(|r| r.0 == k) {
        Some(r) => r.1 = x,
        None => v.push((k.to_string(), x)),
    }
}
pub fn rows_of<'a>(looks: &'a Looks, who: &str) -> Option<&'a Rows> {
    looks.iter().find(|r| r.0 == who).map(|r| &r.1)
}

pub fn slot_of(item: &str) -> Option<&'static str> {
    w::slot_of(item)
}

/// A part this body can wear: drawn for the body type, not broken, has a walk row, not banned by the rating.
pub fn fits(item: &str, bt: &str, rating: &str) -> bool {
    let p = lpc::part(item);
    let v = w::vocab();
    let has = |a: &Value, x: &str| a.as_array().is_some_and(|a| a.iter().any(|e| e.as_str() == Some(x)));
    !p.is_null() && truthy_arr(&p["layers"]) && p["layers"][0]["paths"].get(bt).is_some() && !has(&p["broken"], bt)
        && lpc::has_row(p, "walk") && !has(&v["rating_ban"][rating], item) && !has(&v["skip_items"], item)
}

pub fn who_key(nid: &str) -> String {
    if matches!(nid, "@protagonist" | "hero" | "") { "hero".into() } else { nid.into() }
}

/// The one npc id form, used where LOOK.md rows are saved (assetui::who_for) and looked up (stage npc_id):
/// npc:<tokens joined by ->, a typed `npc:` prefix never doubled (a `present` npc:ann-vey with no card was npc:npc-ann-vey).
pub fn npc_key(text: &str) -> String {
    let t = text.trim();
    let t = if t.get(..4).is_some_and(|p| p.eq_ignore_ascii_case("npc:")) { &t[4..] } else { t };
    format!("npc:{}", crate::art::wordread::toks(t).join("-"))
}

// ---------------------------------------------------------------- LOOK.md
pub fn parse_md(text: &str) -> Looks {
    let mut out: Looks = vec![];
    for ln in text.lines() {
        let t = ln.trim();
        if !t.starts_with('|') {
            continue;
        }
        let c: Vec<&str> = t.trim_matches('|').split('|').map(str::trim).collect();
        if c.len() == 4 && !c[0].is_empty() && c[0] != "who" && !c[0].starts_with("---") {
            let row = Row { item: if c[2].is_empty() { "-" } else { c[2] }.into(), color: if c[3].is_empty() { "-" } else { c[3] }.into() };
            match out.iter_mut().find(|r| r.0 == c[0]) {
                Some(r) => upsert(&mut r.1, c[1], row),
                None => out.push((c[0].into(), vec![(c[1].into(), row)])),
            }
        }
    }
    out
}

pub fn dump_md(looks: &Looks) -> String {
    let mut s = HEAD.to_string();
    for (who, rows) in looks {
        for (k, r) in rows {
            s += &format!("| {who} | {k} | {} | {} |\n", r.item, r.color);
        }
    }
    s
}

/// {who: rows} from LOOK.md (empty without one).
pub fn load(game_dir: Option<&Path>) -> Looks {
    game_dir.and_then(|g| crate::core::store::read_to_string(&g.join(DOC)).ok()).map(|t| parse_md(&t)).unwrap_or_default()
}

/// body-mutations.md: the hero's looks row with the active mutations' look words appended (the new species leads:
/// lpc_words takes the first species word). LOOK.md rows still win over words (apply / dress).
pub(crate) fn hero_row(game_dir: &Path, row: Option<crate::memory::ftsindex::looks::Look>) -> Option<crate::memory::ftsindex::looks::Look> {
    let (sp, words) = crate::power::mutations::look_words(game_dir);
    if sp.is_empty() && words.is_empty() {
        return row;
    }
    let mut r = row.unwrap_or_else(|| crate::memory::ftsindex::looks::Look { id: String::new(), kind: String::new(), place_kind: None, words: String::new(),
        faction: None, parent: None, label: None, src: String::new(), file: String::new(), text: String::new() });
    r.text = [sp, r.text.clone(), words.join(", ")].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n");
    Some(r)
}

/// Replace one character's rows (empty = the character follows words + gear again).
pub fn save(game_dir: &Path, who: &str, rows: &Rows) -> std::io::Result<()> {
    let mut looks = load(Some(game_dir));
    let kept: Rows = rows.iter().filter(|(_, r)| !keep(&r.item) || !keep(&r.color)).cloned().collect();
    if kept.is_empty() {
        looks.retain(|r| r.0 != who);
    } else {
        upsert(&mut looks, who, kept);
    }
    crate::core::store::write_atomic(&game_dir.join(DOC), dump_md(&looks))
}

// ---------------------------------------------------------------- merge
/// A material's scheme keys in palettes.json order (serde_json sorts; Python keeps file order).
fn scheme_keys(mat: &str) -> Vec<String> {
    #[derive(serde::Deserialize)]
    struct Mat { default: String, schemes: HashMap<String, w::Ordered> }
    static P: OnceLock<HashMap<String, Vec<String>>> = OnceLock::new();
    P.get_or_init(|| {
        std::fs::read_to_string(lpc::art_dir().join("palettes.json")).ok()
            .and_then(|s| serde_json::from_str::<HashMap<String, Mat>>(&s).ok())
            .map(|m| m.into_iter().map(|(k, m)| {
                let keys = m.schemes.get(&m.default).map(|o| o.0.iter().map(|e| e.0.clone()).collect()).unwrap_or_default();
                (k, keys)
            }).collect())
            .unwrap_or_default()
    }).get(mat).cloned().unwrap_or_default()
}

fn material(p: &Value) -> &str {
    p["recolor"][0]["material"].as_str().unwrap_or("")
}

/// What a part's colour cycles through: its main material's schemes (+ extras), or its variants.
pub fn colours(item: &str) -> Vec<String> {
    let p = lpc::part(item);
    if truthy_arr(&p["recolor"]) {
        let mat = material(p);
        let mut out = scheme_keys(mat);
        out.extend(strs(&d()["extra_colours"][mat]));
        return out;
    }
    strs(&p["variants"])
}

/// Set a colour key on a selection when the part takes it (recolour ramp / variant); a variant part always ends with
/// a variant (its first when the key does not fit).
fn colour(sel: &mut serde_json::Map<String, Value>, key: Option<&str>) {
    let p = lpc::part(sel["item"].as_str().unwrap_or(""));
    if truthy_arr(&p["recolor"]) {
        if let Some(k) = key.filter(|k| !k.is_empty() && lpc::ramp(material(p), k).is_some()) {
            sel.insert("color".into(), json!(k));
        }
    } else if truthy_arr(&p["variants"]) {
        let vs = strs(&p["variants"]);
        let alias = w::vocab()["variant_alias"][key.unwrap_or("")].as_str();
        let v = [key, alias].into_iter().flatten().find(|k| vs.iter().any(|x| x == k)).map(String::from).unwrap_or_else(|| vs[0].clone());
        sel.insert("variant".into(), json!(v));
    }
}

fn key_of(sel: &Value) -> Option<String> {
    sel["color"].as_str().filter(|s| !s.is_empty()).or_else(|| sel["variant"].as_str().filter(|s| !s.is_empty())).map(String::from)
}

fn sel_slot(s: &Value) -> String {
    let it = s["item"].as_str().unwrap_or("");
    slot_of(it).unwrap_or(it).to_string()
}

/// A copy of spec with one slot changed: item '-' keeps the part, 'none' takes it off; color '-' keeps the old
/// colour when the new part takes it.
pub fn put(spec: &Value, slot: &str, item: &str, color: Option<&str>) -> Value {
    // gear / a row in the weapon or shield slot drops the words' engine weapon tag (engine::worded_weapon)
    let stripped;
    let spec = if (slot == "weapon" || slot == "shield") && spec["engine"].is_array() {
        let mut s = spec.clone();
        s["engine"].as_array_mut().unwrap().retain(|t| !t.as_str().unwrap_or("").starts_with("weapon:"));
        stripped = s;
        &stripped
    } else {
        spec
    };
    let mut parts: Vec<Value> = spec["parts"].as_array().cloned().unwrap_or_default();
    let i = parts.iter().position(|s| sel_slot(s) == slot);
    let old = i.map(|i| parts[i].clone()).unwrap_or(json!({}));
    let mut out = spec.clone();
    if item == "none" {
        if let Some(i) = i {
            parts.remove(i);
        }
        out["parts"] = json!(parts);
        return out;
    }
    let it = if keep(item) { old["item"].as_str().unwrap_or("").to_string() } else { item.to_string() };
    if it.is_empty() {
        return spec.clone();
    }
    let mut sel = serde_json::Map::new();
    sel.insert("item".into(), json!(it));
    if old["item"].as_str() == Some(&it) && old["colors"].as_object().is_some_and(|o| !o.is_empty()) {
        sel.insert("colors".into(), old["colors"].clone());
    }
    let ok = key_of(&old);
    colour(&mut sel, match color { Some(c) if !keep(c) => Some(c), _ => ok.as_deref() });
    match i {
        Some(i) => parts[i] = Value::Object(sel),
        None => parts.push(Value::Object(sel)),
    }
    out["parts"] = json!(parts);
    out
}

/// The player's slot rows over a spec (item:<slug> rows are read by item_look).
pub fn apply(spec: &Value, rows: Option<&Rows>) -> Value {
    let mut spec = spec.clone();
    for (k, r) in rows.into_iter().flatten() {
        if !k.starts_with("item:") {
            spec = put(&spec, k, &r.item, Some(&r.color));
        }
    }
    spec
}

// ---------------------------------------------------------------- items (gear + wardrobe)
pub fn finish_step(it: &Value) -> usize {
    let wd = &d()["finish"]["words"];
    let top = d()["finish"]["steps"].as_array().map_or(1, |a| a.len()) - 1;
    let s = ["rarity", "grade"].iter().find_map(|k| it[*k].as_str().and_then(|x| wd[x].as_u64()))
        .or_else(|| crate::art::wordread::toks(it["name"].as_str().unwrap_or("")).iter().find_map(|x| wd[x.as_str()].as_u64()))
        .unwrap_or(0) as usize;
    top.min(s + usize::from(it["upgrade"].as_i64().unwrap_or(0) > 0))
}

/// An item {name, kind?, grade?, rarity?, upgrade?} -> (slot, item, colour) or None (nothing LPC can wear).
/// Shape: the first slot the name's words name (slot_rank), its parts then the slot's default, else the kind's
/// default; the first that fits the body. Finish: a colour / metal word bound in the name, else the grade ladder
/// (legendary arming / longsword -> the glowing sword). A picture's item:<slug> row wins over both.
/// Item kinds nothing wears (python lpc_look.NO_WEAR).
const NO_WEAR: [&str; 6] = ["consumable", "key", "misc", "manual", "book", "scroll"];

pub fn item_look(it: &Value, bt: &str, rows: Option<&Rows>, rating: &str) -> Option<Look> {
    // live 12-16: a "manual of Cloudstep Sword" is no sword
    if NO_WEAR.contains(&it["kind"].as_str().unwrap_or("").trim().to_lowercase().as_str()) {
        return None;
    }
    let v = w::vocab();
    let name = it["name"].as_str().unwrap_or("");
    let (n, nc, loose, _) = w::parse_lines(&[name.to_string()])?;
    let s = strs(&d()["slot_rank"]).into_iter().find(|s| n.contains_key(s));
    let cands: Vec<String> = match &s {
        Some(s) => n[s].clone().unwrap_or_default().into_iter().chain(strs(&d()["slot_default"][s.as_str()])).collect(),
        None => strs(&d()["kind_default"][it["kind"].as_str().unwrap_or("")]),
    };
    let mut pick = cands.iter().find(|i| fits(i, bt, rating)).cloned()
        .or_else(|| cands.iter().flat_map(|i| strs(&v["fallback"][i.as_str()])).find(|f| fits(f, bt, rating)));
    let row = rows.and_then(|r| get(r, &format!("item:{}", crate::art::assetlib::slug(name))));
    if let Some(r) = row.filter(|r| !keep(&r.item) && r.item != "none" && fits(&r.item, bt, rating)) {
        pick = Some(r.item.clone());
    }
    let pick = pick?;
    let slot = slot_of(&pick).unwrap_or("").to_string();
    if let Some(r) = row.filter(|r| !keep(&r.color)) {
        let mut sel = serde_json::Map::new();
        sel.insert("item".into(), json!(pick));
        colour(&mut sel, Some(&r.color));
        return Some((slot, pick, key_of(&Value::Object(sel))));
    }
    let c = nc.get(&slot).cloned().or_else(|| loose.first().cloned());
    let words = c.map(|c| v["colors"][c.as_str()].clone()).filter(|x| x.is_object()).unwrap_or(json!({}));
    let step = &d()["finish"]["steps"][finish_step(it)];
    let p = lpc::part(&pick);
    let ws = |k: &str| words[k].as_str().filter(|x| !x.is_empty()).map(String::from);
    if truthy_arr(&p["recolor"]) {
        let mat = material(p);
        let key = ws(mat).unwrap_or_else(|| if mat == "metal" { step["metal"].as_str().unwrap_or("-").into() } else { "-".into() });
        let ok = key == "-" || lpc::ramp(mat, &key).is_some();
        return Some((slot, pick, Some(if ok { key } else { "-".into() })));
    }
    let glow = &d()["glow"][pick.as_str()];
    let no_words = words.as_object().is_none_or(|o| o.is_empty());
    if step["glow"].as_bool() == Some(true) && no_words && glow.is_array() && fits(glow[0].as_str().unwrap_or(""), bt, rating) {
        return Some((slot, glow[0].as_str()?.into(), glow[1].as_str().map(String::from)));
    }
    let vs = strs(&p["variants"]);
    let alias = ws("cloth").and_then(|c| v["variant_alias"][c.as_str()].as_str().map(String::from));
    let cand = [ws("metal"), ws("cloth"), alias, step["metal"].as_str().map(String::from)];
    let k = cand.into_iter().flatten().find(|k| vs.contains(k)).unwrap_or_else(|| "-".into()); // "-": keeps the worn colour
    Some((slot, pick, Some(k)))
}

/// Spec (words) -> + equipped gear (item_look) -> + the player's slot rows: the layering order.
pub fn dress(spec: &Value, gear: &[Value], rows: Option<&Rows>, rating: &str) -> Value {
    let mut spec = spec.clone();
    for g in gear {
        let bt = spec["body_type"].as_str().unwrap_or("male").to_string();
        if let Some((s, i, c)) = item_look(g, &bt, rows, rating) {
            spec = put(&spec, &s, &i, c.as_deref());
        }
    }
    covered(&apply(&spec, rows), rating)
}

/// Never bare below the waist: gear that swaps a dress for a shirt (or a row taking the legs off) leaves no legs
/// part, so plain trousers go back on. Twin: python covered.
pub fn covered(spec: &Value, rating: &str) -> Value {
    let ps = spec["parts"].as_array().cloned().unwrap_or_default();
    if ps.iter().any(|s| { let it = s["item"].as_str().unwrap_or(""); slot_of(it) == Some("legs") || lpc::part(it)["type"] == "dress" }) {
        return spec.clone();
    }
    let bt = spec["body_type"].as_str().unwrap_or("male");
    match ["legs_pants", "legs_childpants"].into_iter().find(|i| fits(i, bt, rating)) {
        Some(it) => put(spec, "legs", it, None),
        None => spec.clone(),
    }
}

/// The hero's equipped items with their finish facts (read from CHARACTER.md + LOOT.md).
pub fn gear_of(game_dir: &Path) -> Vec<Value> {
    let lr = crate::items::loot::loot_rows(game_dir);
    crate::items::charsheet::parse(game_dir).items.into_iter().filter(|it| crate::items::charsheet::SLOTS.contains(&it.slot.as_str())).map(|it| {
        let row = lr.get(&it.item.to_lowercase());
        json!({"name": it.item, "kind": it.kind, "rarity": row.map(|r| r.rarity.clone()).filter(|r| !r.is_empty()),
               "upgrade": row.map_or(0, |r| r.upgrade)})
    }).collect()
}

fn slot_label(slot: &str) -> String {
    d()["slots"].as_array().into_iter().flatten().find(|p| p[0] == slot).and_then(|p| p[1].as_str()).unwrap_or(slot).to_string()
}

/// The wardrobe's WITH figure + a note. Every pose of WITH equal to NOW's -> note "looks the same as your <worn
/// item>" (the item itself when worn, else the gear item in that slot, else the slot), so two identical pictures are
/// never shown without a reason.
pub fn try_on(now: &Value, look: &Look, name: &str, gear: &[Value]) -> (Value, String) {
    let with = put(now, &look.0, &look.1, look.2.as_deref());
    let frames = |sp: &Value| poses(sp).iter().map(|p| p.1.clone()).collect::<Vec<_>>();
    if frames(&with) != frames(now) {
        return (with, String::new());
    }
    let bt = now["body_type"].as_str().unwrap_or("male");
    let gname = |g: &Value| g["name"].as_str().unwrap_or("").to_string();
    let worn = gear.iter().map(gname).find(|g| g.to_lowercase() == name.to_lowercase())
        .or_else(|| gear.iter().find(|g| item_look(g, bt, None, "teen").is_some_and(|l| l.0 == look.0)).map(gname));
    let same = worn.as_ref().is_some_and(|g| g.to_lowercase() == name.to_lowercase());
    let note = format!("looks the same as your {}{}", worn.unwrap_or_else(|| slot_label(&look.0)), if same { " (worn now)" } else { "" });
    (with, note)
}

/// The wardrobe's first pose: weapons open on the attack frame (where the grade's metal reads best).
pub fn default_pose(section: Option<&str>) -> &'static str {
    if section == Some("weapons") { "attack" } else { "front" }
}

pub fn section_of(slot: &str, item: &str) -> Option<String> {
    d()["section_of"].as_array()?.iter()
        .find(|p| p[0].as_str().is_some_and(|k| item.starts_with(k) || slot == k))
        .and_then(|p| p[1].as_str().map(String::from))
}

// ---------------------------------------------------------------- /look cycles
/// The parts a slot cycles through (vocab parts that fit the body), + 'none' for a slot that may be empty.
pub fn candidates(slot: &str, bt: &str, rating: &str) -> Vec<String> {
    if slot == "body" {
        return vec!["body".into()];
    }
    let mut out: Vec<String> = w::vocab_parts().iter().filter(|i| slot_of(i) == Some(slot) && fits(i, bt, rating)).cloned().collect();
    if !strs(&d()["must"]).iter().any(|m| m == slot) {
        out.push("none".into());
    }
    out
}

pub fn selection<'a>(spec: &'a Value, slot: &str) -> Option<&'a Value> {
    spec["parts"].as_array()?.iter().find(|s| sel_slot(s) == slot)
}

// ---------------------------------------------------------------- previews
pub fn attack_of(spec: &Value) -> Option<(String, usize)> {
    let it = selection(spec, "weapon")?["item"].as_str()?.to_string();
    d()["attack"].as_array()?.iter().find(|a| it.starts_with(a[0].as_str().unwrap_or("")))
        .map(|a| (a[1].as_str().unwrap_or("slash").to_string(), a[2].as_u64().unwrap_or(0) as usize))
}

pub fn canvas() -> usize {
    d()["canvas"].as_u64().unwrap_or(192) as usize
}

/// (label, RGBA canvas x canvas frame): front, side, + the weapon's attack frame (shoot / thrust / spellcast /
/// slash), the body centred, oversize weapons whole. Cached by spec.
pub fn poses(spec: &Value) -> Arc<Vec<(&'static str, lpc::Frame)>> {
    static C: OnceLock<Mutex<HashMap<String, Arc<Vec<(&'static str, lpc::Frame)>>>>> = OnceLock::new();
    let sub = crate::art::lpc_words::drawn(spec);
    let key = sub.to_string();
    let c = C.get_or_init(Default::default);
    if let Some(f) = c.lock().unwrap_or_else(|e| e.into_inner()).get(&key) {
        return f.clone();
    }
    let n = canvas();
    let mut out = vec![("front", E::frame_sized(&sub, "walk", "down", 0, n)), ("side", E::frame_sized(&sub, "walk", "right", 0, n))];
    if let Some((r, col)) = attack_of(spec) {
        out.push(("attack", E::frame_sized(&sub, &r, "right", col, n)));
    }
    let out = Arc::new(out);
    let mut g = c.lock().unwrap_or_else(|e| e.into_inner());
    if g.len() >= 64 {
        g.clear(); // ponytail: dropped whole at 64 (python LRU 64)
    }
    g.insert(key, out.clone());
    out
}

/// Frames (RGBA, n x n each) -> the same window of each as rows of (r, g, b) | None (alpha >= 128): the union of
/// their opaque px, head to feet: taller than max_h -> every z-th px picked (z whole, feet row kept, never averaged;
/// was cut from the feet up until 2026-12-01), cut to max_w around the centre column; height made even (python twin).
pub fn crop(frames: &[&lpc::Frame], max_w: usize, max_h: usize) -> Vec<Vec<Vec<Cell>>> {
    let n = canvas();
    let (mut x0, mut x1, mut y0, mut y1) = (i64::MAX, -1i64, i64::MAX, -1i64);
    for f in frames {
        for (i, c) in f.iter().enumerate() {
            if c[3] >= 128 {
                let (x, y) = ((i % n) as i64, (i / n) as i64);
                x0 = x0.min(x);
                x1 = x1.max(x + 1);
                y0 = y0.min(y);
                y1 = y1.max(y + 1);
            }
        }
    }
    if x1 < 0 {
        return frames.iter().map(|_| vec![vec![None; 2]; 2]).collect();
    }
    let (mw, mh) = (max_w as i64, max_h as i64);
    let z = ((y1 - y0 + mh.max(1) - 1) / mh.max(1)).max(1); // taller than max_h: every z-th px picked, feet kept
    if x1 - x0 > mw * z {
        x0 = x0.max((n as i64 / 2 - mw * z / 2).min(x1 - mw * z));
        x1 = x0 + mw * z;
    }
    let mut rows: Vec<i64> = (y0..y1).rev().step_by(z as usize).collect();
    rows.reverse();
    if rows.len() % 2 == 1 { rows.insert(0, rows[0] - z); }
    frames.iter().map(|f| rows.iter().map(|&y| (x0..x1).step_by(z as usize).map(|x| {
        if y < 0 { return None; }
        let c = f[y as usize * n + x as usize];
        (c[3] >= 128).then_some((c[0], c[1], c[2]))
    }).collect()).collect()).collect()
}

// ---------------------------------------------------------------- ware icons (ui-merchant-skilltree-design.md 3.2)
/// Rows cut to their opaque edges; nothing opaque -> [[None]] (python _bbox).
pub fn bbox(px: &[Vec<Cell>]) -> Vec<Vec<Cell>> {
    let ys: Vec<usize> = (0..px.len()).filter(|&y| px[y].iter().any(|c| c.is_some())).collect();
    let xs: Vec<usize> = px.iter().flat_map(|r| r.iter().enumerate().filter(|(_, c)| c.is_some()).map(|(x, _)| x)).collect();
    if xs.is_empty() {
        return vec![vec![None]];
    }
    let (x0, x1) = (*xs.iter().min().unwrap(), *xs.iter().max().unwrap());
    px[ys[0]..=*ys.last().unwrap()].iter().map(|r| r[x0..=x1].to_vec()).collect()
}

/// The ware's own LPC layer alone (no body): clothes walk/down 0; polearm / ranged walk/left 0 at 128; other
/// weapons slash/right 3 at 128. Rows of (r, g, b) | None (alpha cut 128). Cached (python lru 256).
fn layer(bt: &str, slot: &str, item: &str, colour: Option<&str>) -> Arc<Vec<Vec<Cell>>> {
    static C: OnceLock<Mutex<HashMap<String, Arc<Vec<Vec<Cell>>>>>> = OnceLock::new();
    let key = format!("{bt}|{slot}|{item}|{colour:?}");
    let c = C.get_or_init(Default::default);
    if let Some(v) = c.lock().unwrap_or_else(|e| e.into_inner()).get(&key) {
        return v.clone();
    }
    let sp = put(&json!({"body_type": bt, "parts": []}), slot, item, colour);
    let (row, dir, col, n) = if slot != "weapon" {
        ("walk", "down", 0, 64)
    } else if item.starts_with("weapon_polearm") || item.starts_with("weapon_ranged") {
        ("walk", "left", 0, 128)
    } else {
        ("slash", "right", 3, 128)
    };
    let f = E::layer(&sp, row, dir, col, n);
    let out = Arc::new(f.chunks(n).map(|r| r.iter().map(|c| (c[3] >= 128).then_some((c[0], c[1], c[2]))).collect()).collect());
    let mut g = c.lock().unwrap_or_else(|e| e.into_inner());
    if g.len() >= 256 {
        g.clear(); // ponytail: dropped whole at 256 (python LRU 256)
    }
    g.insert(key, Arc::clone(&out));
    out
}

/// An item -> (t x t rows, "lpc" | "bag"): its LPC layer cut to its edges, else the bag icon. Fits t: 1x centred;
/// z = 2: every 2nd px; long (sides >= 2:1) with z >= 3: a 1x t x t window on its busiest part (most opaque px; ties
/// -> the lowest, then rightmost window, step 2); else every z-th px (python twin).
pub fn ware_icon(it: &Value, t: usize, bt: &str, rows: Option<&Rows>, rating: &str) -> (Vec<Vec<Cell>>, &'static str) {
    let (mut px, src) = match item_look(it, bt, rows, rating) {
        Some((slot, item, colour)) => (bbox(&layer(bt, &slot, &item, colour.as_deref())), "lpc"),
        None => {
            use crate::items::bagart;
            let c = bagart::icon(&bagart::kind_for(it["kind"].as_str().unwrap_or(""), it["name"].as_str().unwrap_or("")));
            let px: Vec<Vec<Cell>> = c.px.iter().map(|r| r.iter().map(|&v| (v >= 0).then(|| bagart::rgb(v))).collect()).collect();
            (bbox(&px), "bag")
        }
    };
    let (h, w) = (px.len(), px[0].len());
    let z = h.max(w).div_ceil(t).max(1);
    if z > 2 && h.max(w) >= 2 * h.min(w) {
        let mut best = (0usize, 0usize, 0usize);
        for y in (0..(h + 1).saturating_sub(t).max(1)).step_by(2) {
            for x in (0..(w + 1).saturating_sub(t).max(1)).step_by(2) {
                let n = px[y..(y + t).min(h)].iter().map(|q| q[x.min(q.len())..(x + t).min(q.len())].iter().filter(|c| c.is_some()).count()).sum();
                best = best.max((n, y, x));
            }
        }
        let (_, y0, x0) = best;
        px = px[y0..(y0 + t).min(h)].iter().map(|q| q[x0..(x0 + t).min(w)].to_vec()).collect();
    } else if z > 1 {
        px = px.iter().step_by(z).map(|q| q.iter().step_by(z).copied().collect()).collect();
    }
    let mut out = vec![vec![None; t]; t];
    let (oy, ox) = ((t - px.len()) / 2, (t - px[0].len()) / 2);
    for (j, q) in px.iter().enumerate() {
        for (i, c) in q.iter().enumerate() {
            out[oy + j][ox + i] = *c;
        }
    }
    (out, src)
}

// ---------------------------------------------------------------- pictures -> parts + colours
/// A picture's subject colours, most used first, minus colours that look like its border (= background).
pub fn subject_colours(pic: &pixelate::Picture) -> Vec<[u8; 3]> {
    let c = &d()["picture"];
    let g = |k: &str| c[k].as_i64().unwrap_or(0);
    let (w, h, raw) = (pic.w as i64, pic.h as i64, &pic.rgba);
    let (step, b) = (1.max(w.max(h) / g("step_px")), g("border_pct"));
    let ce: Vec<i64> = c["centre"].as_array().map_or(vec![], |a| a.iter().filter_map(Value::as_i64).collect());
    let (mut cols, mut border) = (vec![], vec![]);
    for y in (0..h).step_by(step as usize) {
        for x in (0..w).step_by(step as usize) {
            let i = ((y * w + x) * 4) as usize;
            if raw[i + 3] < 128 {
                continue;
            }
            let px = [raw[i], raw[i + 1], raw[i + 2]];
            if 100 * x < w * b || 100 * x > w * (100 - b) || 100 * y < h * b || 100 * y > h * (100 - b) {
                border.push(px);
            } else if w * ce[0] < 100 * x && 100 * x < w * ce[1] && h * ce[2] < 100 * y && 100 * y < h * ce[3] {
                cols.push(px);
            }
        }
    }
    if cols.is_empty() {
        return vec![];
    }
    let clusters = pixelate::median_cut(&cols, g("k") as usize);
    let bg = if border.is_empty() { vec![] } else { pixelate::median_cut(&border, g("k_bg") as usize) };
    let mut count: HashMap<[u8; 3], i64> = HashMap::new();
    for px in &cols {
        let q = *clusters.iter().min_by_key(|q| (pixelate::dist(*px, **q), **q)).unwrap();
        *count.entry(q).or_default() += 1;
    }
    let mut ranked = clusters.clone();
    ranked.sort_by_key(|q| (-count.get(q).copied().unwrap_or(0), *q));
    let keep: Vec<[u8; 3]> = ranked.iter().filter(|q| bg.iter().all(|z| pixelate::dist(**q, *z) > g("bg_dist"))).copied().collect();
    if keep.is_empty() { ranked } else { keep }
}

fn ramp_of(item: &str, key: &str) -> Option<Vec<lpc::Rgb>> {
    let p = lpc::part(item);
    if truthy_arr(&p["recolor"]) {
        return lpc::ramp(material(p), key);
    }
    lpc::ramp("metal", key).or_else(|| lpc::ramp("cloth", key))
        .or_else(|| lpc::ramp("cloth", w::vocab()["variant_alias"][key].as_str().unwrap_or("")))
}

/// The colour key of this part whose ramp's lit shade (index len * 2 / 3) is nearest to rgb (ties: list order); '-' if none.
pub fn nearest(item: &str, rgb: [u8; 3]) -> String {
    let (mut best, mut bd) = ("-".to_string(), None);
    for k in colours(item) {
        if let Some(r) = ramp_of(item, &k) {
            let x = pixelate::dist(r[r.len() * 2 / 3], rgb);
            if bd.is_none_or(|b| x < b) {
                best = k;
                bd = Some(x);
            }
        }
    }
    best
}

/// Image + tag (+ the target / caption words) -> LOOK rows {slot | item:<slug>: {item, color}}; empty = no look.
/// hero / npc: the subject colours dress main (outer, else torso), legs, cape; outfit:<slot>: that slot's part (from
/// the words, else the worn one, else the slot default) in the nearest colour; weapon / a worn item: item:<slug>.
pub fn from_picture(pic: &pixelate::Picture, tag: &str, target: &str, words: &str, spec: Option<&Value>) -> Rows {
    let cols = subject_colours(pic);
    let blank = json!({"body_type": "male", "parts": []});
    let spec = spec.unwrap_or(&blank);
    let bt = spec["body_type"].as_str().unwrap_or("male");
    let mut rows: Rows = vec![];
    if cols.is_empty() {
        return rows;
    }
    let (kind, sub) = tag.split_once(':').unwrap_or((tag, ""));
    let Some((n, ..)) = w::parse_lines(&[words.to_string()]) else { return rows };
    let worn = |slot: &str| -> (Option<String>, Option<String>) {
        let named = n.get(slot).cloned().flatten().unwrap_or_default().into_iter().find(|i| fits(i, bt, "teen"));
        let cur = selection(spec, slot).and_then(|c| c["item"].as_str()).map(String::from);
        let item = named.clone().or(cur.clone())
            .or_else(|| strs(&d()["slot_default"][slot]).into_iter().find(|i| fits(i, bt, "teen")));
        (if named.is_none() && cur.is_some() { Some("-".into()) } else { item.clone() }, item)
    };
    if kind == "hero" || kind == "npc" {
        let mut slots = vec![if selection(spec, "outer").is_some() { "outer" } else { "torso" }, "legs"];
        if selection(spec, "cape").is_some() {
            slots.push("cape");
        }
        for (s, c) in slots.into_iter().zip(&cols) {
            if let (Some(show), Some(item)) = worn(s) {
                rows.push((s.into(), Row { item: show, color: nearest(&item, *c) }));
            }
        }
    } else if kind == "outfit" {
        let s = strs(&d()["slot_rank"]).into_iter().find(|s| n.get(s).is_some_and(|x| x.as_ref().is_some_and(|v| !v.is_empty())))
            .unwrap_or_else(|| d()["outfit_slot"][sub].as_str().unwrap_or(sub).to_string());
        let known = strs(&w::vocab()["order"]).contains(&s);
        if let (true, (_, Some(item))) = (known, worn(&s)) {
            let show = if selection(spec, &s).is_some() { worn(&s).0.unwrap_or_default() } else { item.clone() };
            rows.push((s.clone(), Row { item: show, color: nearest(&item, cols[0]) }));
        }
    } else {
        let it = json!({"name": format!("{target} {words}").trim(), "kind": if kind == "weapon" { "weapon" } else { "" }});
        if let Some((_, part, _)) = item_look(&it, bt, None, "teen") {
            rows.push((format!("item:{}", crate::art::assetlib::slug(target)), Row { color: nearest(&part, cols[0]), item: part }));
        }
    }
    rows
}

#[cfg(test)]
mod tests {
    use super::*;
    use sha2::{Digest, Sha256};

    fn vec_() -> Value {
        serde_json::from_str(include_str!("../../../python/rpgtui/data/lpc_look_vectors.json")).unwrap()
    }
    fn desc(v: &Value, k: &str) -> Value {
        v["desc"][k].clone()
    }
    fn look_json(l: Option<Look>) -> Value {
        l.map_or(json!([]), |(s, i, c)| json!([s, i, c]))
    }
    fn rows_json(r: &Rows) -> Value {
        Value::Object(r.iter().map(|(k, r)| (k.clone(), json!({"item": r.item, "color": r.color}))).collect())
    }
    fn row(i: &str, c: &str) -> Row {
        Row { item: i.into(), color: c.into() }
    }
    fn digest(f: &lpc::Frame) -> String {
        let b: Vec<u8> = f.iter().flatten().copied().collect();
        Sha256::digest(&b).iter().map(|x| format!("{x:02x}")).collect::<String>()[..16].to_string()
    }
    fn pic(f: &str) -> pixelate::Picture {
        pixelate::from_path(&format!("{}/../python/rpgtui/data/pixelate_fixtures/{f}", env!("CARGO_MANIFEST_DIR"))).unwrap()
    }
    const POC: [(&str, &str, &str); 3] = [
        ("red_samurai", "she/her", "A tall woman with long red hair, wearing black plate armour and a crimson cloak. She carries a katana."),
        ("old_wizard", "he/him", "An old man with a long white beard and grey hair, in a blue robe and a pointed hat, holding a staff."),
        ("rogue", "he/him", "A lean young thief with short black hair, dark leather armour, a hood, brown boots and two daggers."),
    ];

    #[test]
    fn lpc_look_vectors_match_python() {
        if !lpc::available() {
            return;
        }
        let v = vec_();
        // desc: the POC descriptions through lpc_words (harmonised fill, bound colours, new vocab)
        for (k, a, b) in POC {
            let got = w::spec("poc-world", "@protagonist", &[a.into(), b.into()], None, &[], &[], None, None, "teen").unwrap();
            assert_eq!(*got, v["desc"][k], "desc {k}");
        }
        for (i, c) in v["items"].as_array().unwrap().iter().enumerate() {
            for bt in ["female", "male"] {
                assert_eq!(look_json(item_look(&c["in"], bt, None, "teen")), c[bt], "item {i} {bt}");
            }
            assert_eq!(json!(finish_step(&c["in"])), v["steps"][i], "step {i}");
            let sec = item_look(&c["in"], "male", None, "teen").and_then(|l| section_of(&l.0, &l.1));
            assert_eq!(json!(sec), v["sections"][i], "section {i}");
        }
        for c in v["nearest"].as_array().unwrap() {
            let rgb: Vec<u8> = c[1].as_array().unwrap().iter().map(|x| x.as_u64().unwrap() as u8).collect();
            assert_eq!(nearest(c[0].as_str().unwrap(), [rgb[0], rgb[1], rgb[2]]), c[2].as_str().unwrap());
        }
        let hero = desc(&v, "red_samurai");
        for c in v["pictures"].as_array().unwrap() {
            let s = |i: usize| c[i].as_str().unwrap();
            let p = pic(s(0));
            let cols: Vec<Value> = subject_colours(&p).iter().map(|x| json!(x)).collect();
            assert_eq!(json!(cols), c[4], "colours {}", s(0));
            assert_eq!(rows_json(&from_picture(&p, s(1), s(2), s(3), Some(&hero))), c[5], "picture {} {}", s(0), s(1));
        }
        let rows: Rows = vec![("hair".into(), row("hair_braid", "-")), ("outer".into(), row("none", "-")),
            ("torso".into(), row("-", "maroon")), ("item:moon-blade".into(), row("weapon_sword_saber", "-"))];
        let m = &v["merge"];
        let gear = m["gear"].as_array().unwrap().clone();
        let out = dress(&m["spec"], &gear, Some(&rows), "teen");
        assert_eq!(out, m["out"], "merge");
        let looks: Looks = vec![("hero".into(), rows.clone()), ("npc:ann-vey".into(), vec![("torso".into(), row("-", "red"))])];
        assert_eq!(dump_md(&looks), v["md"].as_str().unwrap());
        assert_eq!(parse_md(&dump_md(&looks)), looks);
        for (k, ..) in POC {
            let got: Vec<Value> = poses(&desc(&v, k)).iter().map(|(l, f)| json!([l, digest(f)])).collect();
            assert_eq!(json!(got), v["frames"][k], "frames {k}");
        }
        // checks of python lpc_look.check: grade ladder, glow, sections, layering, try-on note, default pose
        let sw: Vec<Value> = v["items"].as_array().unwrap()[..5].iter().map(|r| r["male"].clone()).collect();
        assert_eq!(sw.iter().take(4).map(|x| x[2].clone()).collect::<Vec<_>>(), vec![json!("iron"), json!("steel"), json!("silver"), json!("gold")]);
        assert_eq!(sw[4][1], "weapon_sword_glowsword");
        let sel = |sp: &Value, s: &str| selection(sp, s).cloned();
        assert!(sel(&out, "outer").is_none() && sel(&out, "hair").unwrap()["item"] == "hair_braid");
        assert_eq!(sel(&out, "weapon").unwrap()["item"], "weapon_sword_saber");
        assert_eq!(key_of(&sel(&out, "torso").unwrap()).as_deref(), Some("maroon"));
        assert_eq!(sel(&out, "hat").unwrap()["color"], "iron");
        assert_eq!(dress(&hero, &[], Some(&vec![]), "teen"), hero);
        // 5b try-on: WITH differs from NOW in some pose, or a note says why not; weapons open on the attack frame
        let gear = vec![json!({"name": "Arming Sword", "kind": "weapon"})];
        let worn = dress(&hero, &gear, None, "teen");
        for c in v["items"].as_array().unwrap() {
            let it = &c["in"];
            if let Some(l) = item_look(it, worn["body_type"].as_str().unwrap(), None, "teen") {
                let (wv, note) = try_on(&worn, &l, it["name"].as_str().unwrap(), &gear);
                let f = |sp: &Value| poses(sp).iter().map(|p| p.1.clone()).collect::<Vec<_>>();
                assert!(!note.is_empty() || f(&wv) != f(&worn), "{it}");
            }
        }
        let first = item_look(&v["items"][0]["in"], "male", None, "teen").unwrap();
        assert_eq!(try_on(&worn, &first, "Arming Sword", &gear).1, "looks the same as your Arming Sword (worn now)");
        assert_eq!((default_pose(Some("weapons")), default_pose(Some("armour"))), ("attack", "front"));
        assert!(from_picture(&pixelate::Picture { w: 1, h: 1, rgba: vec![0; 4] }, "outfit:torso", "", "", None).is_empty());
        let ps = poses(&hero);
        let fr = crop(&ps.iter().map(|p| &p.1).collect::<Vec<_>>(), 60, 40);
        assert!(fr.iter().all(|f| f.len() == fr[0].len() && f[0].len() == fr[0][0].len()) && fr[0].len() % 2 == 0 && fr[0][0].len() <= 60);
        let sh = crop(&ps.iter().map(|p| &p.1).collect::<Vec<_>>(), 60, 24); // short panel: whole figure, picked
        assert!(sh[0].len() <= 24 && sh.iter().any(|f| f.last().unwrap().iter().any(|c| c.is_some())) && sh.iter().any(|f| f[..2].iter().any(|r| r.iter().any(|c| c.is_some()))));
    }
}
