//! Party companions (docs/features/party-companions.md, Phase 3 wave 1). Up to `cap` companions travel with the hero;
//! each is its own NPC agent in the crew. Code owns the `party` table in game.db (crew-only state, like agenda):
//! membership (joined / away / left), loyalty (bounded meter with named bands, AI-proposed deltas clamped per turn),
//! skills + gear lists, the personal quest id. Code decides join validation, low-loyalty warn-then-may-leave, who keeps
//! watch at rest, and the CODE FACTS lines. Tuning + text: python/rpgtui/data/party.json.
//! Twin: python rpgtui/social/party.py (vectors data/party_vectors.json). Rows are JSON values so the vectors compare 1:1.
use rusqlite::{params, Connection};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/party.json")).expect("party.json"))
}

pub(crate) fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
pub(crate) fn l(k: &str) -> i64 { d()["loyalty"][k].as_i64().unwrap_or(0) }
pub(crate) fn t(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }

const COLS: &str = "npc, name, status, loyalty, skills, gear, quest, joined_turn, warned_turn, moved_turn, moved";
const SCHEMA: &str = "CREATE TABLE IF NOT EXISTS party (npc TEXT PRIMARY KEY, name TEXT, status TEXT, loyalty INTEGER, \
                      skills TEXT, gear TEXT, quest TEXT, joined_turn INTEGER, warned_turn INTEGER, moved_turn INTEGER, \
                      moved INTEGER)";

/// The table's .md copy (phase3-wave1-integration.md): export / skill saves / world packs carry it.
pub const DOC: &str = "PARTY.md";

/// Create the party table; a save without it (new, or just imported from .md) fills it from PARTY.md.
pub fn ensure_schema(c: &Connection) -> rusqlite::Result<()> {
    let have = c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='party'", [], |_| Ok(())).is_ok();
    if have {
        return Ok(());
    }
    c.execute_batch(SCHEMA)?;
    let body: Vec<u8> = c.query_row("SELECT body FROM doc WHERE path=?1", [DOC], |r| r.get(0)).unwrap_or_default();
    let int = |x: &str| { let d = x.trim_start_matches('-'); !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit()) };
    for line in String::from_utf8_lossy(&body).split('\n') {
        let c2: Vec<&str> = line.trim().trim_matches('|').split('|').map(str::trim).collect();
        if c2.len() == 11 && c2[0].starts_with("npc:") && int(c2[3]) && c2[7..].iter().all(|x| int(*x)) {
            let i = |k: usize| c2[k].parse::<i64>().unwrap_or(0);
            c.execute(&format!("INSERT OR REPLACE INTO party({COLS}) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11)"),
                      params![c2[0], c2[1], c2[2], i(3), c2[4], c2[5], c2[6], i(7), i(8), i(9), i(10)])?;
        }
    }
    Ok(())
}

/// Rewrite PARTY.md from the table (inside the caller's transaction). Twin: party._save_doc.
fn save_doc(c: &Connection) -> Result<(), String> {
    let rows = crate::core::store::md_rows(c, &format!("SELECT {COLS} FROM party ORDER BY joined_turn, npc"))?;
    let head = d()["doc_head"].as_str().unwrap_or("");
    crate::core::store::put_on(c, DOC, format!("{head}{rows}").as_bytes(), None)
}

#[derive(Clone, Debug, PartialEq)]
pub struct Member {
    pub npc: String,
    pub name: String,
    pub status: String,
    pub loyalty: i64,
    pub skills: Vec<String>,
    pub gear: Vec<String>,
    pub quest: String,
    pub joined_turn: i64,
    pub warned_turn: i64,
    pub moved_turn: i64,
    pub moved: i64,
}

impl Member {
    pub fn to_json(&self) -> Value {
        json!({"npc": self.npc, "name": self.name, "status": self.status, "loyalty": self.loyalty,
               "skills": self.skills, "gear": self.gear, "quest": self.quest, "joined_turn": self.joined_turn,
               "warned_turn": self.warned_turn, "moved_turn": self.moved_turn, "moved": self.moved})
    }
}

fn fill(s: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(s.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

/// A string from the AI, whitespace collapsed, at most n chars (anything not a string -> "").
fn clean(v: &Value, n: usize) -> String {
    v.as_str().map(|s| s.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(n).collect()).unwrap_or_default()
}

fn list(s: &str) -> Vec<String> { serde_json::from_str(s).unwrap_or_default() }

// ---------------------------------------------------------------- the table

fn all(root: &Path) -> Vec<Member> {
    let Some(s) = crate::core::store::save_of(root) else { return vec![] };
    let c = s.con();
    let _ = ensure_schema(&c);
    let Ok(mut st) = c.prepare(&format!("SELECT {COLS} FROM party ORDER BY joined_turn, npc")) else { return vec![] };
    st.query_map([], |r| {
        Ok(Member {
            npc: r.get(0)?, name: r.get(1)?, status: r.get(2)?, loyalty: r.get(3)?,
            skills: list(&r.get::<_, Option<String>>(4)?.unwrap_or_default()),
            gear: list(&r.get::<_, Option<String>>(5)?.unwrap_or_default()),
            quest: r.get::<_, Option<String>>(6)?.unwrap_or_default(), joined_turn: r.get(7)?,
            warned_turn: r.get::<_, Option<i64>>(8)?.unwrap_or(0), moved_turn: r.get(9)?, moved: r.get(10)?,
        })
    }).map(|it| it.flatten().collect()).unwrap_or_default()
}

fn put(root: &Path, m: &Member) -> Result<(), String> {
    let s = crate::core::store::save_of(root).ok_or("party needs a game.db save")?;
    s.tx(|c| {
        ensure_schema(c).map_err(|e| e.to_string())?;
        c.execute(&format!("INSERT OR REPLACE INTO party({COLS}) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11)"),
                  params![m.npc, m.name, m.status, m.loyalty, Value::from(m.skills.clone()).to_string(),
                          Value::from(m.gear.clone()).to_string(), m.quest, m.joined_turn, m.warned_turn, m.moved_turn,
                          m.moved])
            .map_err(|e| e.to_string())?;
        save_doc(c)
    })
}

/// Companions in the party (with the hero or away), in join order.
pub fn members(root: &Path) -> Vec<Member> {
    all(root).into_iter().filter(|m| m.status == "joined" || m.status == "away").collect()
}

/// (npc id, name) of companions with the hero: the crew's cast should always include them.
pub fn present(root: &Path) -> Vec<(String, String)> {
    members(root).into_iter().filter(|m| m.status == "joined").map(|m| (m.npc, m.name)).collect()
}

pub fn band(loyalty: i64) -> String {
    d()["bands"].as_array().into_iter().flatten()
        .filter(|b| loyalty >= b[0].as_i64().unwrap_or(0))
        .last().and_then(|b| b[1].as_str()).unwrap_or("").to_string()
}

pub fn can_watch(m: &Member) -> bool { m.status == "joined" && m.loyalty >= l("watch_min") }

/// Someone keeps watch while the hero sleeps: needs::sleep(.., watch = party::watch(root)).
pub fn watch(root: &Path) -> bool { members(root).iter().any(can_watch) }

/// Low loyalty lets a companion leave on its own, only after CODE FACTS warned on an earlier turn.
pub fn may_leave(m: &Member, turn: i64) -> bool { m.loyalty < l("leave_below") && 0 < m.warned_turn && m.warned_turn < turn }

// ---------------------------------------------------------------- change requests

fn items(v: &Value) -> Vec<String> {
    let k = n("item_len") as usize;
    match v {
        Value::String(_) => vec![clean(v, k)],
        Value::Array(a) => a.iter().map(|x| clean(x, k)).collect(),
        _ => vec![],
    }.into_iter().filter(|x| !x.is_empty()).collect()
}

fn delta(v: &Value) -> Result<i64, String> {
    let s = match v {
        Value::Number(x) if x.is_i64() || x.is_u64() => x.to_string(),
        Value::String(x) => x.trim().to_string(),
        _ => String::new(),
    };
    let digits = s.strip_prefix(['+', '-']).unwrap_or(&s);
    if digits.is_empty() || digits.len() > 6 || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return Err("loyalty needs a whole-number delta".into());
    }
    s.parse::<i64>().map_err(|_| "loyalty needs a whole-number delta".into())
}

/// Validate + apply one party change request ({"op":"party","act":..}); Err = the reason it was refused. Ok = the
/// committed-delta text for the turn file. Twin: party.apply_op.
pub fn apply_op(root: &Path, c: &Value, turn: i64) -> Result<String, String> {
    if crate::core::store::save_of(root).is_none() {
        return Err("party needs a game.db save".into());
    }
    let acts: Vec<&str> = d()["acts"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).collect();
    let (act, npc) = (clean(&c["act"], 20), clean(&c["npc"], 80).to_lowercase());
    if !acts.contains(&act.as_str()) {
        return Err(format!("unknown party act '{act}' (acts: {})", acts.join(", ")));
    }
    let row = all(root).into_iter().find(|m| m.npc == npc);
    let who = if npc.is_empty() { "?".to_string() } else { npc.clone() };
    if act == "join" {
        let Some((_, card)) = crate::social::crew::cards(root).into_iter().find(|(k, _)| *k == npc) else {
            return Err(format!("{who} is not a known NPC (no card)"));
        };
        if row.as_ref().is_some_and(|r| r.status != "left") {
            return Err(format!("{npc} is already in the party"));
        }
        if members(root).len() as i64 >= n("cap") {
            return Err(format!("the party is full ({} companions)", n("cap")));
        }
        let quest = if c["quest"].is_string() { clean(&c["quest"], 80) } else { row.as_ref().map(|r| r.quest.clone()).unwrap_or_default() };
        let name = crate::social::crew::name(&card, &npc);
        put(root, &Member {
            npc: npc.clone(), name: name.clone(), status: "joined".into(), loyalty: l("start"),
            skills: row.as_ref().map(|r| r.skills.clone()).unwrap_or_default(),
            gear: row.as_ref().map(|r| r.gear.clone()).unwrap_or_default(), quest, joined_turn: turn,
            warned_turn: 0, moved_turn: 0, moved: 0,
        })?;
        return Ok(format!("{name} joins the party (loyalty {})", l("start")));
    }
    let Some(mut row) = row.filter(|r| r.status != "left") else { return Err(format!("{who} is not in the party")) };
    let name = row.name.clone();
    let what = match act.as_str() {
        "leave" => {
            if c["by"].as_str() == Some("self") && !may_leave(&row, turn) {
                return Err(format!("{name} cannot leave on their own (loyalty {}, needs < {} and a warning on an earlier turn)",
                                   row.loyalty, l("leave_below")));
            }
            row.status = "left".into();
            format!("{name} leaves the party")
        }
        "away" | "back" => {
            let away = act == "away";
            if row.status != if away { "joined" } else { "away" } {
                return Err(format!("{name} is already {}", if away { "away" } else { "with the hero" }));
            }
            row.status = if away { "away" } else { "joined" }.into();
            format!("{name} {}", if away { "goes away" } else { "is back with the hero" })
        }
        "loyalty" => {
            let (dl, cap) = (delta(&c["delta"])?, crate::power::skillfx::vali(root, "party.loyalty.turn_cap", l("turn_cap"), None));
            let used = if row.moved_turn == turn { row.moved } else { 0 };
            let step = (used + dl).clamp(-cap, cap) - used; // per-turn clamp on the summed change
            let old = row.loyalty;
            row.loyalty = (old + step).clamp(0, l("max"));
            row.moved_turn = turn;
            row.moved = used + row.loyalty - old;
            if row.loyalty >= l("leave_below") {
                row.warned_turn = 0;
            }
            let mut w = format!("{name} loyalty {old} -> {} ({})", row.loyalty, band(row.loyalty));
            if row.loyalty - old != dl {
                w += &format!(" (asked {dl:+}, clamped)");
            }
            w
        }
        "skills" | "gear" => {
            let mut lst = if act == "skills" { row.skills.clone() } else { row.gear.clone() };
            for x in items(&c["remove"]) {
                let Some(i) = lst.iter().position(|y| y.to_lowercase() == x.to_lowercase()) else {
                    return Err(format!("{name} has no {act} entry '{x}'"));
                };
                lst.remove(i);
            }
            for x in items(&c["add"]) {
                if lst.iter().all(|y| y.to_lowercase() != x.to_lowercase()) {
                    lst.push(x);
                }
            }
            if lst.len() as i64 > n("list_max") {
                return Err(format!("{name} can hold at most {} {act} entries", n("list_max")));
            }
            let w = format!("{name} {act}: {}", if lst.is_empty() { t("none") } else { lst.join(", ") });
            if act == "skills" { row.skills = lst } else { row.gear = lst }
            w
        }
        _ => {
            row.quest = clean(&c["quest"], 80);
            format!("{name} personal quest: {}", if row.quest.is_empty() { t("none") } else { row.quest.clone() })
        }
    };
    put(root, &row)?;
    Ok(what)
}

// ---------------------------------------------------------------- CODE FACTS

/// One line per companion + low-loyalty warnings. A first warning is stored (warned_turn), so a companion may only
/// walk out on a LATER turn: warned first, always. Twin: party.facts_lines.
pub fn facts_lines(root: &Path, turn: i64) -> Vec<String> {
    let ms = members(root);
    if ms.is_empty() {
        return vec![];
    }
    let none = t("none");
    let or_none = |s: String| if s.is_empty() { none.clone() } else { s };
    let mut out = vec![fill(&t("head"), &[("n", ms.len().to_string()), ("cap", n("cap").to_string())])];
    for mut m in ms {
        let v = vec![("name", m.name.clone()), ("npc", m.npc.clone()), ("loyalty", m.loyalty.to_string()),
                     ("max", l("max").to_string()), ("band", band(m.loyalty))];
        let mut f = v.clone();
        f.extend([("where", d()["text"]["where"][&m.status].as_str().unwrap_or("").to_string()),
                  ("skills", or_none(m.skills.join(", "))), ("gear", or_none(m.gear.join(", "))),
                  ("quest", or_none(m.quest.clone())),
                  ("watch", t(if can_watch(&m) { "watch_yes" } else { "watch_no" }))]);
        out.push(fill(&t("fact"), &f));
        if m.loyalty < l("leave_below") {
            if may_leave(&m, turn) {
                out.push(fill(&t("may_leave"), &v));
            } else {
                if m.warned_turn == 0 {
                    m.warned_turn = turn;
                    let _ = put(root, &m);
                }
                out.push(fill(&t("warn"), &v));
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/party_vectors.json");

    #[test]
    fn party_bands() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["band"].as_array().unwrap() {
            assert_eq!(band(c[0].as_i64().unwrap()), c[1].as_str().unwrap(), "{c}");
        }
    }

    #[test]
    fn party_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let dir = std::env::temp_dir().join(format!("lb_party_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        crate::core::store::Save::open(&dir).unwrap();
        for (name, text) in v["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let want = v["want"].as_array().unwrap();
        let steps = v["steps"].as_array().unwrap();
        assert_eq!(steps.len(), want.len());
        for (s, w) in steps.iter().zip(want) {
            let turn = s["turn"].as_i64().unwrap_or(0);
            let got = match s["call"].as_str().unwrap() {
                "apply" => match apply_op(&dir, &s["op"], turn) {
                    Ok(x) => json!({"ok": x}),
                    Err(x) => json!({"error": x}),
                },
                "facts" => json!(facts_lines(&dir, turn)),
                "members" => Value::from(members(&dir).iter().map(Member::to_json).collect::<Vec<_>>()),
                "present" => json!(present(&dir).into_iter().map(|(a, b)| vec![a, b]).collect::<Vec<_>>()),
                _ => json!(watch(&dir)),
            };
            assert_eq!(&got, w, "step {s}");
        }
        // PARTY.md round trip: the table rebuilt from its .md copy (an import) is the same party
        let before = all(&dir);
        crate::core::store::save_of(&dir).unwrap().tx(|c| c.execute_batch("DROP TABLE party").map_err(|e| e.to_string())).unwrap();
        assert_eq!(all(&dir), before);
        crate::core::store::close_dir(&dir);
        let _ = std::fs::remove_dir_all(dir.parent().unwrap());
    }
}
