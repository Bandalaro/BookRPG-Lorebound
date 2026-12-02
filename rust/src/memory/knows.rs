//! Phase 1d: `/knows <npc>` and NPC diaries for the story book (docs/features/knows-and-diaries.md).
//! Twin of python/rpgtui/memory/knows.py; shared data data/knows.json, parity vectors data/knows_vectors.json.
//! Pure code: the only model call is the `ask` callback the app hands to `diaries` (one per NPC, in parallel).
//! Every filter (gm-secret, other actors' private rows) runs here, before any model sees anything.
#![allow(dead_code)]

use crate::social::crew;
use crate::core::records::{cells, tables};
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::path::Path;
use std::sync::OnceLock;

const DATA: &str = include_str!("../../../python/rpgtui/data/knows.json");
const CLASSES: [&str; 4] = ["player-visible", "character-known", "actor-known", "gm-secret"];

fn k() -> &'static Value {
    static V: OnceLock<Value> = OnceLock::new();
    V.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(DATA).expect("knows.json")))
}
pub fn kn(key: &str) -> usize {
    k()[key].as_u64().unwrap_or(0) as usize
}
fn ks(key: &str) -> String {
    k()[key].as_str().unwrap_or("").to_string()
}
fn in_list(key: &str, v: &str) -> bool {
    k()[key].as_array().map_or(false, |a| a.iter().any(|x| x.as_str() == Some(v)))
}

fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if !crate::core::store::is_file(&p) {
        return String::new();
    }
    String::from_utf8_lossy(&crate::core::store::read(&p).unwrap_or_default()).replace("\r\n", "\n").replace('\r', "\n")
}

/// ASCII word tokens, lowercased (python re.findall(r"[A-Za-z0-9]+")).
pub fn toks(s: &str) -> Vec<String> {
    s.split(|c: char| !c.is_ascii_alphanumeric()).filter(|t| !t.is_empty()).map(|t| t.to_ascii_lowercase()).collect()
}

pub fn turn_no(s: &str) -> i64 {
    let b = s.as_bytes();
    for i in 0..b.len() {
        if b[i] == b'T' && i + 1 < b.len() && b[i + 1].is_ascii_digit() {
            let d: String = s[i + 1..].chars().take_while(|c| c.is_ascii_digit()).take(9).collect();
            return d.parse().unwrap_or(0);
        }
    }
    0
}

fn cut(s: &str, stops: &str) -> String {
    s.find(|c: char| stops.contains(c)).map_or(s, |i| &s[..i]).trim().to_string()
}

fn is_turn(c: &str) -> bool {
    c.len() > 1 && c.starts_with('T') && c[1..].chars().all(|ch| ch.is_ascii_digit())
}

fn is_sep(s: &str) -> bool {
    let s = s.trim();
    s.starts_with('|') && s.contains('-') && s.chars().all(|c| "|-: ".contains(c))
}

/// Every pipe row with the cell count of the first table whose header has `need` (stray rows count too).
fn rows(text: &str, need: &[&str]) -> Vec<BTreeMap<String, String>> {
    rows_ordered(text, need).into_iter().map(|r| r.into_iter().collect()).collect()
}

fn rows_ordered(text: &str, need: &[&str]) -> Vec<Vec<(String, String)>> {
    let Some(head) = tables(text).into_iter().map(|t| t.head).find(|h| need.iter().all(|c| h.iter().any(|x| x == c))) else {
        return vec![];
    };
    let mut out = Vec::new();
    for ln in text.split('\n') {
        if !ln.trim().starts_with('|') || is_sep(ln) {
            continue;
        }
        let cs = cells(ln);
        if cs.len() == head.len() && cs.iter().map(|c| c.to_lowercase()).collect::<Vec<_>>() != head {
            out.push(head.iter().cloned().zip(cs).collect());
        }
    }
    out
}

fn id_of(x: &str) -> String {
    let x = crate::core::records::ascii_text(x.trim()).to_lowercase();
    if x.starts_with("npc:") {
        x.split('@').next().unwrap_or("").to_string()
    } else {
        x
    }
}

/// Split after . ! ? ; followed by a space; an initial ('S. Groer') does not end a sentence.
pub fn sentences(text: &str) -> Vec<String> {
    let cs: Vec<char> = text.chars().collect();
    let (mut out, mut start) = (Vec::new(), 0usize);
    for i in 0..cs.len() {
        let ch = cs[i];
        if ch == '.' && i >= 1 && cs[i - 1].is_ascii_alphabetic() && (i < 2 || !cs[i - 2].is_ascii_alphanumeric()) {
            continue;
        }
        if ".!?;".contains(ch) && i + 1 < cs.len() && cs[i + 1] == ' ' {
            let piece = cs[start..=i].iter().collect::<String>().trim().to_string();
            out.push(match piece.strip_suffix(';') { Some(p) => format!("{p}."), None => piece });
            start = i + 1;
        }
    }
    out.push(cs[start..].iter().collect::<String>().trim().to_string());
    out.into_iter().filter(|x| !x.is_empty()).collect()
}

fn visible(cls: &str) -> bool {
    CLASSES.contains(&cls) && cls != "gm-secret"
}

struct Know {
    owner: String,
    status: String,
    content: String,
    cls: String,
    turn: i64,
}

struct Rel {
    src: String,
    tgt: String,
    row: Vec<(String, String)>,
    turn: i64,
}

/// The save, parsed once.
pub struct Save<'a> {
    root: &'a Path,
    know: Vec<Know>,
    journal: Vec<(i64, Vec<(String, Vec<String>)>)>,
    rels: Vec<Rel>,
    ids: Vec<String>,
    names: HashMap<String, String>,
    phrases: HashMap<String, Vec<Vec<String>>>,
    singles: HashMap<String, BTreeSet<String>>,
    hero: String,
}

impl<'a> Save<'a> {
    pub fn load(root: &'a Path) -> Save<'a> {
        let cards: HashMap<String, String> = crew::cards(root).into_iter().collect();
        let mut know = Vec::new();
        for r in rows(&read(root, "KNOWLEDGE.md"), &["owner", "content"]) {
            let g = |c: &str| r.get(c).cloned().unwrap_or_default();
            if g("content").is_empty() {
                continue;
            }
            let st = g("status").to_lowercase();
            know.push(Know { owner: id_of(&g("owner")), status: if st.is_empty() { "known".into() } else { st },
                             content: g("content"), cls: crate::core::records::ascii_text(&g("class")).to_lowercase(), turn: turn_no(&g("turn")) });
        }
        let journal = journal(&read(root, "JOURNAL.md")).into_iter()
            .map(|(t, d)| (t, sentences(&d).into_iter().map(|x| { let tt = toks(&x); (x, tt) }).collect())).collect();
        let rels: Vec<Rel> = rows_ordered(&read(root, "RELATIONSHIPS.md"), &["source", "target"]).into_iter().map(|row| {
            let g = |c: &str| row.iter().find(|(k, _)| k == c).map(|(_, v)| v.clone()).unwrap_or_default();
            Rel { src: id_of(&g("source")), tgt: id_of(&g("target")), turn: turn_no(&g("turn")), row: row.clone() }
        }).collect();
        let mut ids: BTreeSet<String> = cards.keys().cloned().collect();
        ids.extend(know.iter().filter(|k| k.owner.starts_with("npc:")).map(|k| k.owner.clone()));
        for r in &rels {
            ids.extend([&r.src, &r.tgt].into_iter().filter(|x| x.starts_with("npc:")).cloned());
        }
        let ids: Vec<String> = ids.into_iter().collect();
        let mut names = HashMap::new();
        let mut phrases = HashMap::new();
        for n in &ids {
            let card = cards.get(n).map(String::as_str).unwrap_or("");
            let nm = crew::name(card, n);
            let mut ps: Vec<Vec<String>> = Vec::new();
            for p in [toks(&nm), toks(&identity(card)), toks(n.split_once(':').map_or("", |x| x.1))] {
                if !p.is_empty() && !ps.contains(&p) {
                    ps.push(p);
                }
            }
            names.insert(n.clone(), nm);
            phrases.insert(n.clone(), ps);
        }
        let mut count: HashMap<String, usize> = HashMap::new();
        for n in &ids {
            let set: BTreeSet<&String> = phrases[n].iter().flatten().filter(|t| t.len() >= 3 && !in_list("name_stop", t)).collect();
            for t in set {
                *count.entry(t.clone()).or_default() += 1;
            }
        }
        let singles = ids.iter().map(|n| {
            (n.clone(), phrases[n].iter().flatten().filter(|t| count.get(*t) == Some(&1)).cloned().collect())
        }).collect();
        Save { root, know, journal, rels, ids, names, phrases, singles, hero: hero(&read(root, "CHARACTER.md")) }
    }

    fn who(&self, x: &str) -> String {
        let x = x.to_lowercase();
        if x == crew::HERO { self.hero.clone() } else { self.names.get(&x).cloned().unwrap_or(x) }
    }

    fn mentions(&self, nid: &str, tt: &[String]) -> bool {
        if let Some(one) = self.singles.get(nid) {
            if tt.iter().any(|t| one.contains(t)) {
                return true;
            }
        }
        self.phrases.get(nid).map_or(false, |ps| ps.iter().any(|p| p.len() >= 2 && tt.windows(p.len()).any(|w| w == p.as_slice())))
    }
}

fn identity(card: &str) -> String {
    for ln in card.split('\n') {
        let mut s = ln.trim();
        if let Some(r) = s.strip_prefix('|') {
            s = r.trim_start();
        }
        if s.len() >= 8 && s.is_char_boundary(8) && s[..8].eq_ignore_ascii_case("identity") {
            let r = s[8..].trim_start();
            if let Some(r) = r.strip_prefix(':').or_else(|| r.strip_prefix('|')) {
                let v = cut(r, ";,|(");
                if !v.is_empty() {
                    return v;
                }
            }
        }
    }
    String::new()
}

fn hero(text: &str) -> String {
    for ln in text.split('\n') {
        if ln.trim().starts_with('|') {
            let cs = cells(ln);
            if cs.len() > 1 && cs[0].to_lowercase() == "name" {
                let v = cut(&cs[1], "(/;,");
                if !v.is_empty() {
                    return v;
                }
            }
        }
    }
    "the hero".into()
}

/// (turn, deed) from table rows and `- [T0001] date — deed` bullets; gm-secret / actor-known rows dropped.
fn journal(text: &str) -> Vec<(i64, String)> {
    let mut out = Vec::new();
    for ln in text.split('\n') {
        let s = ln.trim();
        if s.starts_with('|') {
            if is_sep(s) {
                continue;
            }
            let cs = cells(s);
            if cs.is_empty() || !is_turn(&cs[0]) {
                continue;
            }
            let cls = cs.iter().map(|c| c.to_lowercase()).find(|c| CLASSES.contains(&c.as_str())).unwrap_or_default();
            if cls == "gm-secret" || cls == "actor-known" {
                continue;
            }
            let deed = cs.iter().rev().find(|c| !c.is_empty()).cloned().unwrap_or_default();
            if !deed.is_empty() && cs.len() > 1 {
                out.push((turn_no(&cs[0]), deed));
            }
        } else if let Some(r) = s.strip_prefix("- ").or_else(|| s.strip_prefix("* ")) {
            let r = r.trim_start();
            if let Some(close) = r.find(']').filter(|&c| c > 0 && r.starts_with('[') && is_turn(&r[1..c])) {
                let mut body = r[close + 1..].trim();
                if let Some((_, b)) = body.split_once(" — ") {
                    body = b.trim();
                }
                if !body.is_empty() {
                    out.push((turn_no(&r[1..close]), body.to_string()));
                }
            }
        }
    }
    out
}

// ---------------------------------------------------------------- /knows

pub fn resolve(sv: &Save, query: &str) -> Vec<String> {
    let q = query.trim().to_lowercase();
    for nid in [q.clone(), format!("npc:{q}")] {
        if sv.names.contains_key(&nid) {
            return vec![nid];
        }
    }
    let qt = toks(query);
    if qt.is_empty() {
        return vec![];
    }
    let exact: Vec<String> = sv.ids.iter().filter(|n| sv.phrases[*n].contains(&qt)).cloned().collect();
    if !exact.is_empty() {
        return exact;
    }
    sv.ids.iter().filter(|n| qt.iter().all(|t| sv.phrases[*n].iter().flatten().any(|x| x == t))).cloned().collect()
}

fn keyset(text: &str) -> BTreeSet<String> {
    toks(text).into_iter().filter(|t| t.len() >= 4).collect()
}

fn covered(c: &BTreeSet<String>, own: &[BTreeSet<String>]) -> bool {
    own.iter().any(|o| !o.is_empty() && 5 * c.intersection(o).count() >= 3 * c.len().min(o.len()))
}

pub struct Report {
    pub knows: Vec<(i64, String)>,
    pub suspects: Vec<(i64, String)>,
    pub never: Vec<(i64, String)>,
}

pub fn report(sv: &Save, nid: &str) -> Report {
    let mut own: Vec<(usize, &Know)> = sv.know.iter().enumerate()
        .filter(|(_, k)| k.owner == nid && visible(&k.cls) && !in_list("drop", &k.status)).collect();
    own.sort_by_key(|(i, k)| (-k.turn, -(*i as i64)));
    let knows = own.iter().filter(|(_, k)| !in_list("suspect", &k.status)).map(|(_, k)| (k.turn, k.content.clone())).collect();
    let suspects = own.iter().filter(|(_, k)| in_list("suspect", &k.status)).map(|(_, k)| (k.turn, k.content.clone())).collect();
    let mine: Vec<BTreeSet<String>> = own.iter().map(|(_, k)| keyset(&k.content)).collect();
    let mut pool: Vec<(u8, i64, usize, i64, String)> = Vec::new();
    let mut seen = BTreeSet::new();
    for (i, k) in sv.know.iter().enumerate() {
        if k.owner == nid || in_list("suspect", &k.status) || in_list("drop", &k.status) || in_list("belief_only", &k.status) {
            continue;
        }
        if !(k.cls == "player-visible" || (k.owner == crew::HERO && k.cls == "character-known")) {
            continue;
        }
        let key = toks(&k.content).join(" ");
        let c = keyset(&k.content);
        if c.is_empty() || seen.contains(&key) || covered(&c, &mine) {
            continue;
        }
        seen.insert(key);
        pool.push((if sv.mentions(nid, &toks(&k.content)) { 0 } else { 1 }, -k.turn, i, k.turn, k.content.clone()));
    }
    pool.sort();
    Report { knows, suspects, never: pool.into_iter().take(kn("never_max")).map(|p| (p.3, p.4)).collect() }
}

fn list(items: &[(i64, String)], cap: usize) -> Vec<String> {
    let mut out: Vec<String> = items.iter().take(cap).map(|(t, c)| format!("- T{t:04} · {c}")).collect();
    if out.is_empty() {
        out.push("- (nothing recorded)".into());
    }
    if items.len() > cap {
        out.push(format!("- (+{} more)", items.len() - cap));
    }
    out
}

pub fn report_text(sv: &Save, nid: &str) -> String {
    let (r, name, cap) = (report(sv, nid), &sv.names[nid], kn("list_max"));
    let mut v = vec![format!("What {name} knows ({nid})"), format!("Knows ({}):", r.knows.len())];
    v.extend(list(&r.knows, cap));
    v.push(format!("Suspects ({}):", r.suspects.len()));
    v.extend(list(&r.suspects, cap));
    v.push(format!("Never saw — things you know that {name} has no record of:"));
    v.extend(list(&r.never, cap));
    v.join("\n")
}

/// The whole `/knows <npc>` reply (code only).
pub fn command(root: &Path, arg: &str) -> String {
    if arg.trim().is_empty() {
        return "Usage: /knows <npc name>".into();
    }
    let sv = Save::load(root);
    let hits = resolve(&sv, arg);
    match hits.len() {
        0 => format!("No one called \"{}\" in this save.", arg.trim()),
        1 => report_text(&sv, &hits[0]),
        _ => format!("Which one? {}", hits.iter().take(8).map(|n| format!("{} ({n})", sv.names[n])).collect::<Vec<_>>().join(", ")),
    }
}

// ---------------------------------------------------------------- diaries

#[derive(Clone, Debug)]
pub struct Entry {
    pub turn: i64,
    pub kind: String,
    pub text: String,
}

#[derive(Clone, Debug)]
pub struct Consolidated {
    pub id: String,
    pub name: String,
    pub hero: String,
    pub entries: Vec<Entry>,
}

impl Consolidated {
    pub fn to_json(&self) -> Value {
        json!({"id": self.id, "name": self.name, "hero": self.hero,
               "entries": self.entries.iter().map(|e| json!({"turn": e.turn, "kind": e.kind, "text": e.text})).collect::<Vec<_>>()})
    }
}

fn consolidate_in(sv: &Save, nid: &str) -> Consolidated {
    let mut ent: Vec<(i64, &str, String)> = Vec::new();
    for k in &sv.know {
        if k.owner == nid && visible(&k.cls) && !in_list("drop", &k.status) {
            ent.push((k.turn, if in_list("suspect", &k.status) { "suspected" } else { "learned" }, k.content.clone()));
        }
    }
    for (t, ss) in &sv.journal {
        let d: Vec<&str> = ss.iter().filter(|(_, tt)| sv.mentions(nid, tt)).map(|(x, _)| x.as_str()).collect();
        if !d.is_empty() {
            ent.push((*t, "did", d.join(" ")));
        }
    }
    let mut last: HashMap<String, Vec<(String, String)>> = HashMap::new();
    for r in sv.rels.iter().filter(|r| r.src == nid) {
        let mut cur = last.get(&r.tgt).cloned().unwrap_or_default();
        let mut ch = Vec::new();
        for (a, v) in &r.row {
            let v = v.trim();
            if a == "source" || a == "target" || a == "turn" || v.is_empty() {
                continue;
            }
            match cur.iter_mut().find(|(k, _)| k == a) {
                Some((_, old)) if old == v => continue,
                Some((_, old)) => {
                    ch.push(format!("{a} {old} → {v}"));
                    *old = v.to_string();
                }
                None => {
                    ch.push(format!("{a} {v}"));
                    cur.push((a.clone(), v.to_string()));
                }
            }
        }
        last.insert(r.tgt.clone(), cur);
        if !ch.is_empty() {
            ent.push((r.turn, "felt", format!("toward {}: {}", sv.who(&r.tgt), ch.join(", "))));
        }
    }
    if let Some(s) = crate::core::store::save_of(sv.root) {
        let r = s.con().query_row("SELECT goal, plan, mood, updated_turn FROM agenda WHERE npc=?1", [nid], |r| {
            Ok((r.get::<_, Option<String>>(0)?, r.get::<_, Option<String>>(1)?, r.get::<_, Option<String>>(2)?, r.get::<_, Option<i64>>(3)?))
        });
        if let Ok((g, p, m, t)) = r {
            ent.push((t.unwrap_or(0), "aims", format!("{}; plan: {}; mood: {}", g.unwrap_or_default(), p.unwrap_or_default(), m.unwrap_or_default())));
        }
    }
    let order: Vec<&str> = k()["kind_order"].as_array().map(|a| a.iter().filter_map(|x| x.as_str()).collect()).unwrap_or_default();
    let pos = |kd: &str| order.iter().position(|o| *o == kd).unwrap_or(order.len());
    let mut idx: Vec<usize> = (0..ent.len()).collect();
    idx.sort_by_key(|&i| (ent[i].0, pos(ent[i].1), i));
    let keep = idx.len().saturating_sub(kn("diary_entries_max"));
    Consolidated {
        id: nid.to_string(),
        name: sv.names.get(nid).cloned().unwrap_or_else(|| nid.to_string()),
        hero: sv.hero.clone(),
        entries: idx[keep..].iter().map(|&i| Entry { turn: ent[i].0, kind: ent[i].1.to_string(), text: ent[i].2.clone() }).collect(),
    }
}


/// The NPCs with the most recorded life (>= diary_min entries), max diary_npcs.
pub fn majors(root: &Path) -> Vec<Consolidated> {
    let sv = Save::load(root);
    let mut cs: Vec<Consolidated> = sv.ids.iter().map(|n| consolidate_in(&sv, n)).filter(|c| c.entries.len() >= kn("diary_min")).collect();
    cs.sort_by(|a, b| b.entries.len().cmp(&a.entries.len()).then_with(|| a.id.cmp(&b.id)));
    cs.truncate(kn("diary_npcs"));
    cs
}

pub fn record_text(c: &Consolidated) -> String {
    c.entries.iter().map(|e| format!("T{:04} {}: {}", e.turn, e.kind, e.text)).collect::<Vec<_>>().join("\n")
}

/// [system, user] messages for one NPC's diary call.
pub fn diary_messages(c: &Consolidated, rules_text: &str) -> Vec<Value> {
    let sys = ks("diary_system").replace("{name}", &c.name).replace("{rules}", rules_text.trim()).trim().to_string();
    let user = ks("diary_user").replace("{name}", &c.name).replace("{record}", &record_text(c));
    vec![json!({"role": "system", "content": sys}), json!({"role": "user", "content": user})]
}

/// The model's diary, cleaned (no fences, headings or @@ lines); None when nothing usable came back.
pub fn parse_diary(text: &str) -> Option<String> {
    let t = text.replace("\r\n", "\n");
    let lines: Vec<&str> = t.split('\n').filter(|l| {
        let s = l.trim();
        !(s.starts_with("```") || s.starts_with('#') || s.starts_with("@@"))
    }).map(|l| l.trim_end()).collect();
    let mut out = lines.join("\n");
    while out.contains("\n\n\n") {
        out = out.replace("\n\n\n", "\n\n");
    }
    let out = out.trim().to_string();
    (out.chars().count() >= 40).then_some(out)
}

fn sentence(t: &str) -> String {
    let t = t.trim();
    match t.chars().last() {
        None => String::new(),
        Some(c) if ".!?…\"”".contains(c) => t.to_string(),
        _ => format!("{t}."),
    }
}

/// No model: the consolidated record as a plain dated diary, one paragraph per turn.
pub fn fallback(c: &Consolidated) -> String {
    let mut paras: Vec<(i64, Vec<String>)> = Vec::new();
    for e in &c.entries {
        let s = sentence(&k()["fallback"][e.kind.as_str()].as_str().unwrap_or("{t}").replace("{t}", &e.text));
        match paras.last_mut() {
            Some((t, ss)) if *t == e.turn => ss.push(s),
            _ => paras.push((e.turn, vec![s])),
        }
    }
    paras.iter().map(|(t, ss)| format!("Turn {t}. {}", ss.join(" "))).collect::<Vec<_>>().join("\n\n")
}

#[derive(Clone, Debug)]
pub struct Diary {
    pub id: String,
    pub name: String,
    pub text: String,
    pub ai: bool,
}

/// The major NPCs' diaries. `ask(messages)` = one model call per NPC (run in parallel); None / Err / an unusable
/// reply falls back to the plain diary for that NPC. Pass `None` offline.
pub fn diaries(root: &Path, ask: Option<&(dyn Fn(&[Value]) -> Result<String, String> + Sync)>, rules_text: &str) -> Vec<Diary> {
    let cs = majors(root);
    let one = |c: &Consolidated| {
        let t = ask.and_then(|a| a(&diary_messages(c, rules_text)).ok()).and_then(|r| parse_diary(&r));
        match t {
            Some(text) => Diary { id: c.id.clone(), name: c.name.clone(), text, ai: true },
            None => Diary { id: c.id.clone(), name: c.name.clone(), text: fallback(c), ai: false },
        }
    };
    if ask.is_none() || cs.len() < 2 {
        return cs.iter().map(one).collect();
    }
    std::thread::scope(|s| {
        let hs: Vec<_> = cs.iter().map(|c| s.spawn(move || one(c))).collect();
        hs.into_iter().zip(cs.iter()).map(|(h, c)| h.join().unwrap_or_else(|_| Diary { id: c.id.clone(), name: c.name.clone(), text: fallback(c), ai: false })).collect()
    })
}

/// (TOC <li>, <section>) for the story book; ("", "") with no diaries.
pub fn book_html(items: &[Diary]) -> (String, String) {
    use crate::pack::export::esc;
    if items.is_empty() {
        return (String::new(), String::new());
    }
    let n = items.len();
    let nav = format!("<li><a href=\"#diaries\">Diaries</a> <span>{n} voice{}</span></li>", if n == 1 { "" } else { "s" });
    let mut body = String::from("<section class=\"book\" id=\"diaries\">\n<h2>Diaries</h2>\n");
    for d in items {
        let slug = d.id.split_once(':').map_or(d.id.as_str(), |x| x.1);
        body.push_str(&format!("<article id=\"diary-{}\">\n<h3>{}</h3>\n", esc(slug), esc(&d.name)));
        for p in d.text.split("\n\n") {
            if !p.trim().is_empty() {
                body.push_str(&format!("<p>{}</p>\n", p.trim().split('\n').map(|x| esc(x.trim())).collect::<Vec<_>>().join("<br>")));
            }
        }
        body.push_str("</article>\n");
    }
    body.push_str("</section>\n");
    (nav, body)
}

#[cfg(test)]
mod tests {
    use super::*;

    const VEC: &str = include_str!("../../../python/rpgtui/data/knows_vectors.json");

    #[test]
    fn knows_vectors() {
        let v: Value = serde_json::from_str(VEC).unwrap();
        let d = std::env::temp_dir().join(format!("lbknows-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        for (rel, body) in v["files"].as_object().unwrap() {
            let p = d.join(rel);
            std::fs::create_dir_all(p.parent().unwrap()).unwrap();
            std::fs::write(&p, body.as_str().unwrap()).unwrap();
        }
        let e = &v["expect"];
        let sv = Save::load(&d);
        let strs = |k: &str| v[k].as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect::<Vec<_>>();
        for a in strs("knows_args") {
            assert_eq!(command(&d, &a), e["knows"][&a].as_str().unwrap(), "/knows {a:?}");
        }
        let ids = strs("consolidate_ids");
        for n in &ids {
            let c = consolidate_in(&sv, n);
            assert_eq!(c.to_json(), e["consolidate"][n], "consolidate {n}");
            assert_eq!(fallback(&c), e["fallback"][n].as_str().unwrap(), "fallback {n}");
        }
        assert_eq!(Value::from(majors(&d).iter().map(|c| c.id.clone()).collect::<Vec<_>>()), e["majors"]);
        assert_eq!(Value::from(diary_messages(&consolidate_in(&sv, &ids[0]), "RATING: teen")), e["messages"]);
        let parse: Vec<Value> = strs("parse_in").iter().map(|t| parse_diary(t).map_or(Value::Null, Value::from)).collect();
        assert_eq!(Value::from(parse), e["parse"]);
        for (i, t) in strs("sentences_in").iter().enumerate() {
            assert_eq!(Value::from(sentences(t)), e["sentences"][i], "sentences {t:?}");
            assert_eq!(Value::from(toks(t)), e["toks"][i], "toks {t:?}");
        }
        let (nav, sec) = book_html(&[Diary { id: "npc:bo-renn".into(), name: "Bo <Renn>".into(), text: "Turn 1. A & B.\nline 2\n\nTurn 2.".into(), ai: false }]);
        assert_eq!(Value::from(vec![nav, sec]), e["book"]);
        // offline / failing model -> plain diaries; a good reply is used
        assert!(diaries(&d, Some(&|_: &[Value]| Err("offline".to_string())), "").iter().all(|x| !x.ai));
        let good = diaries(&d, Some(&|_: &[Value]| Ok("```\n# Diary\nTurn 1. The mill floods and I am afraid of the water.\n```".to_string())), "");
        assert!(!good.is_empty() && good.iter().all(|x| x.ai && x.text.starts_with("Turn 1. The mill")));
        let _ = std::fs::remove_dir_all(&d);
    }
}
