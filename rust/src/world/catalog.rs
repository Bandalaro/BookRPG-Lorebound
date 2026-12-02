//! catalog.rs — CLASS + MONSTER (bestiary) CATALOGUES (docs/features/class-bestiary-catalogues.md; power-system step 4b).
//! Twin of python/rpgtui/world/catalog.py; both read python/rpgtui/data/classes.json + bestiary.json and are pinned by
//! catalog_vectors.json. AI leads (names, story), code supports: classes are a MENU (CLASS-01..03 unchanged), monsters
//! are composed from skillatoms (traits = compose() at the tier's rank), weaknesses = what react() CANCELS against the
//! family's nature, shown only once a hero-visible KNOWLEDGE row teaches them (codex unlock rules).
#![allow(dead_code)] // monster / codex_entry / weakness_hint / facts_lines / trial_classes: called by other agents' wiring

use crate::world::codex::{self, Row};
use crate::ui::hud::fnv1a32;
use crate::memory::knows::toks;
use crate::power::skillatoms::{self, key};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn c() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/classes.json")).expect("classes.json"))
}
fn b() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/bestiary.json")).expect("bestiary.json"))
}
fn sk() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/skillatoms.json")).expect("skillatoms.json"))
}
fn cx() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/codex.json")).expect("codex.json"))
}
fn strs(v: &Value) -> Vec<String> {
    v.as_array().into_iter().flatten().filter_map(|x| x.as_str()).map(String::from).collect()
}
fn t(k: &str) -> String {
    b()["text"][k].as_str().unwrap_or("").to_string()
}
fn fill(s: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(s.to_string(), |a, (k, x)| a.replace(&format!("{{{k}}}"), x))
}
fn arr(v: &Value) -> &Vec<Value> {
    static E: Vec<Value> = Vec::new();
    v.as_array().unwrap_or(&E)
}
fn pidx(p: &str) -> usize {
    strs(&sk()["powers"]).iter().position(|x| x == p).unwrap_or(0)
}

/// Any lens id / genre text -> (lens id or "", reskin group or "", power profile).
fn resolve(lens: &str) -> (String, String, Value) {
    let p = crate::power::power::profile_for(lens);
    let ln = p["lens"].as_str().unwrap_or("").to_string();
    let g = c()["groups"][&ln].as_str().map(String::from).filter(|_| !ln.is_empty())
        .or_else(|| key(lens).split('-').find_map(|w| c()["words"][w].as_str().map(String::from)))
        .or_else(|| if p["derived"] == json!(true) { c()["tier_groups"][p["power"].as_str().unwrap_or("")].as_str().map(String::from) } else { None })
        .unwrap_or_default();
    (ln, g, p)
}

fn name_of(e: &Value, lens: &str, group: &str) -> String {
    e["lens"][lens].as_str().filter(|_| !lens.is_empty())
        .or_else(|| e["reskins"][group].as_str().filter(|_| !group.is_empty()))
        .or_else(|| e["name"].as_str()).unwrap_or("").to_string()
}

// ---------------------------------------------------------------- classes

fn card(a: &Value, lens: &str, group: &str) -> Value {
    let n = name_of(a, lens, group);
    let skills = strs(&a["skills"]);
    let mut c = json!({"id": a["id"], "name": n, "base": a["name"], "family": a["family"], "roles": a["roles"],
        "atoms": skillatoms::validate(&a["atoms"])["atoms"], "affinity": a["atoms"], "skills": skills,
        "lens": lens, "group": group});
    c["text"] = json!(class_text(&c));
    c["proposal"] = json!({"archetype": n.chars().take(40).collect::<String>(), "skills": skills.iter().take(4).collect::<Vec<_>>()});
    c
}

/// The New Game pick's "Your own" label (no catalogue class: the player types a role, the GM shapes it).
pub fn own_label() -> String {
    c()["own"].as_str().unwrap_or("Your own").to_string()
}

/// "Cultivator — Meditation, Inner Sight, Spirit Breath" (the New Game pick + the brief line).
pub fn class_text(card: &Value) -> String {
    fill(c()["text"]["class"].as_str().unwrap_or(""), &[("name", card["name"].as_str().unwrap_or("").into()),
        ("skills", strs(&card["skills"]).join(", "))])
}

/// Every archetype as it reads in this lens (catalogue order): the New Game menu.
pub fn classes_for(lens: &str) -> Vec<Value> {
    let (ln, g, _) = resolve(lens);
    arr(&c()["archetypes"]).iter().map(|a| card(a, &ln, &g)).collect()
}

/// One archetype by id, base name or any of its names (case / punctuation free), reskinned for the lens.
pub fn class_for(lens: &str, archetype: &str) -> Option<Value> {
    let k = key(archetype);
    let (ln, g, _) = resolve(lens);
    arr(&c()["archetypes"]).iter().find(|a| {
        let mut ns = vec![a["id"].as_str().unwrap_or("").to_string(), key(a["name"].as_str().unwrap_or(""))];
        for m in [&a["reskins"], &a["lens"]] {
            ns.extend(m.as_object().into_iter().flatten().map(|(_, v)| key(v.as_str().unwrap_or(""))));
        }
        ns.contains(&k)
    }).map(|a| card(a, &ln, &g))
}

/// THE SECT-TEST HOOK (trials agent): the archetypes an institution of this lens can grant. Institution words come
/// from `test` or, when empty, the lens's power-profile tests; each keyword hit adds its families. No hit -> all.
pub fn trial_classes(lens: &str, test: &str) -> Vec<Value> {
    let (_, _, p) = resolve(lens);
    let words: Vec<String> = key(&if test.is_empty() { strs(&p["tests"]).join(" ") } else { test.to_string() }).split('-').map(String::from).collect();
    let fams: Vec<String> = arr(&c()["institutions"]).iter().filter(|r| words.iter().any(|w| r[0].as_str() == Some(w)))
        .flat_map(|r| strs(&r[1])).collect();
    let cards = classes_for(lens);
    if fams.is_empty() { cards } else { cards.into_iter().filter(|x| fams.iter().any(|f| x["family"].as_str() == Some(f))).collect() }
}

// ---------------------------------------------------------------- bestiary

fn family(id: &str) -> Option<&'static Value> {
    arr(&b()["families"]).iter().find(|f| f["id"].as_str() == Some(id))
}

fn one(n: &str) -> Option<String> {
    strs(&skillatoms::validate(&json!([n]))["atoms"]).into_iter().next()
}

fn nature(f: &Value, seed: i64) -> Vec<String> {
    let mut nat = strs(&f["nature"]);
    let pick = strs(&f["pick"]);
    if !pick.is_empty() {
        nat[0] = pick[fnv1a32(&format!("{seed}|{}|pick", f["id"].as_str().unwrap_or(""))) as usize % pick.len()].clone();
    }
    nat
}

/// (weakness id, the nature id it cancels): cancel-row atoms in reaction-table order that react() CANCELS, one nature
/// atom at a time (validate's axis limits never hide one).
fn weak(nat: &[String]) -> Vec<(String, String)> {
    let skip = strs(&b()["skip_weak"]);
    let mut cand: Vec<String> = vec![];
    for r in arr(&sk()["reactions"]) {
        if r[2].as_str() == Some("cancel") {
            for a in [r[0].as_str().unwrap_or(""), r[1].as_str().unwrap_or("")] {
                if !cand.iter().any(|x| x == a) && !nat.iter().any(|x| x == a) && !skip.iter().any(|x| x == a) {
                    cand.push(a.to_string());
                }
            }
        }
    }
    let max = b()["max_weak"].as_u64().unwrap_or(3) as usize;
    cand.into_iter().filter_map(|w| nat.iter().find(|n| skillatoms::react(&json!([w]), &json!([n]))["result"] == "cancel").map(|n| (w.clone(), n.clone())))
        .take(max).collect()
}

fn comp(name: &str, atoms: Vec<String>, rank: i64) -> Value {
    let k = skillatoms::compose(&json!(atoms), rank, 0, &json!([]));
    json!({"name": name, "atoms": k["atoms"], "id": k["id"], "line": k["line"]})
}

/// A seeded monster stat card: family x role x tier in this lens (None: unknown family / role / tier). The AI names and
/// narrates the specimen; code holds tier, traits, weak / resist, health, cap, size, hunt tier.
pub fn monster(fam: &str, role: &str, tier: &str, lens: &str, seed: i64) -> Option<Value> {
    let (f, ro, ti) = (family(fam)?, b()["roles"].get(role)?, b()["tiers"].get(tier)?);
    let (ln, g, p) = resolve(lens);
    let nat = nature(f, seed);
    let natc: Vec<String> = nat.iter().filter_map(|n| one(n)).collect();
    let rank = ti["rank"].as_i64().unwrap_or(0);
    let m: Vec<String> = if rank >= b()["mod_rank"].as_i64().unwrap_or(2) { vec![ro["mod"].as_str().unwrap_or("").into()] } else { vec![] };
    let el: Vec<String> = natc.iter().filter_map(|a| a.strip_prefix("element:")).map(String::from).collect();
    let ra = strs(&ro["atoms"]);
    let nt = ti["traits"].as_i64().unwrap_or(1);
    let mut traits = vec![comp("attack", [ra.clone(), el.iter().take(1).cloned().collect(), m.clone()].concat(), rank)];
    if nt >= 2 {
        traits.push(comp("ward", [vec!["ward".to_string()], nat.clone(), vec!["self".into(), "passive".into()]].concat(), rank));
    }
    if nt >= 3 {
        traits.push(comp("signature", [ra[..2.min(ra.len())].to_vec(), nat.clone(), vec!["area".into(), "ranged".into()], m.clone()].concat(), rank));
    }
    let all: Vec<String> = natc.iter().cloned().chain(traits.iter().flat_map(|x| strs(&x["atoms"]))).collect();
    let pw = skillatoms::power(&all);
    let ppow = p["power"].as_str().unwrap_or("mundane").to_string();
    let sc = &sk()["scale"]["tiers"][&ppow];
    let wk = weak(&nat);
    let named = ti["named"] == json!(true) || ro["named"] == json!(true);
    let native = pidx(&pw) <= pidx(&ppow);
    let h = fnv1a32(&format!("{seed}|{fam}|{role}|{tier}|{ln}"));
    let fam_name = name_of(f, &ln, &g);
    let hunt = ti["hunt"].as_str().unwrap_or("minor");
    let mut notes = vec![];
    if named { notes.push(t("named")); }
    if !native { notes.push(fill(&t("native_no"), &[("power", pw.clone()), ("ceiling", ppow.clone())])); }
    Some(json!({"id": format!("mon:{fam}-{role}-{tier}-{h:08x}"), "family": fam, "role": role, "tier": tier, "lens": ln,
        "group": g, "name": fill(&t("name"), &[("family", fam_name.clone()), ("role", ro["name"].as_str().unwrap_or("").into())]),
        "family_name": fam_name, "nature": natc, "traits": traits,
        "weak": wk.iter().map(|x| &x.0).collect::<Vec<_>>(), "cancels": wk.iter().map(|x| &x.1).collect::<Vec<_>>(), "resist": el,
        "health": (ti["health"].as_i64().unwrap_or(1) * ro["hp_pct"].as_i64().unwrap_or(100) / 100).max(1),
        "cap": ti["cap"], "rank": rank,
        "size": {"power": ppow, "unit": sc["unit"], "reach": sc["factor"].as_i64().unwrap_or(1) * ti["reach"].as_i64().unwrap_or(1)},
        "power": pw, "native": native, "named": named,
        "hunt": {"tier": hunt, "floor": crate::power::rewards::floors(hunt, "fair")}, "notes": notes}))
}

/// Every family as it reads in this lens; native = its nature fits under the lens's power ceiling.
/// A dungeon room's free-text foe -> {family, role, tier} for monster(), or None when no family word hits (the foe
/// stays story text). Family = the first family (data order) whose id or words appear; role = the first role id
/// named (A-Z), else swarm for a swarm family, else brute; tier = boss for the lair's boss, else standard. Twin: python.
pub fn room_foe(text: &str, boss: bool) -> Option<Value> {
    let k = key(text);
    let ws: Vec<&str> = k.split('-').collect();
    let f = b()["families"].as_array()?.iter().find(|f| {
        ws.contains(&f["id"].as_str().unwrap_or("\u{0}")) || f["words"].as_array().into_iter().flatten().any(|w| ws.contains(&w.as_str().unwrap_or("\u{0}")))
    })?;
    let id = f["id"].as_str().unwrap_or("");
    let mut roles: Vec<&String> = b()["roles"].as_object().map(|o| o.keys().collect()).unwrap_or_default();
    roles.sort();
    let role = roles.into_iter().find(|r| ws.contains(&r.as_str())).cloned().unwrap_or_else(|| (if id == "swarm" { "swarm" } else { "brute" }).to_string());
    Some(json!({"family": id, "role": role, "tier": if boss { "boss" } else { "standard" }}))
}

pub fn families_for(lens: &str) -> Vec<Value> {
    let (ln, g, p) = resolve(lens);
    let top = pidx(p["power"].as_str().unwrap_or("mundane"));
    arr(&b()["families"]).iter().map(|f| {
        let natc: Vec<String> = strs(&f["nature"]).iter().filter_map(|n| one(n)).collect();
        json!({"id": f["id"], "name": name_of(f, &ln, &g), "native": pidx(&skillatoms::power(&natc)) <= top})
    }).collect()
}

fn keys(tpl: &Value, w: &str) -> Vec<String> {
    let max = cx()["max_keys"].as_u64().unwrap_or(6) as usize;
    strs(tpl).iter().map(|k| toks(&k.replace("{w}", w)).join(" ")).take(max).collect()
}

/// The family's codex entry for codex::add (kind beast): its nature, one section per weakness, one per resist; every
/// section stays locked until a hero KNOWLEDGE row holds one of its keys (CODEX-02). One id per family + lens.
pub fn codex_entry(card: &Value) -> Value {
    let fid = card["family"].as_str().unwrap_or("");
    let f = family(fid).cloned().unwrap_or(json!({}));
    let s = |k: &str| card[k].as_str().unwrap_or("").to_string();
    let max_k = cx()["max_keys"].as_u64().unwrap_or(6) as usize;
    let mut secs = vec![json!({"text": fill(&t("nature"), &[("name", s("family_name")), ("family", f["name"].as_str().unwrap_or("").to_lowercase()),
        ("line", skillatoms::kind_line(&strs(&card["nature"])))]), "keys": strs(&f["words"]).into_iter().take(max_k).collect::<Vec<_>>()})];
    for (w, n) in strs(&card["weak"]).iter().zip(strs(&card["cancels"])) {
        secs.push(json!({"text": fill(&t("weak"), &[("w", w.clone()), ("n", n)]), "keys": keys(&b()["weak_keys"], w)}));
    }
    for w in strs(&card["resist"]) {
        secs.push(json!({"text": fill(&t("resist"), &[("w", w.clone())]), "keys": keys(&b()["resist_keys"], &w)}));
    }
    secs.truncate(cx()["max_sections"].as_u64().unwrap_or(8) as usize);
    let ln = s("lens");
    json!({"id": format!("codex:{fid}-{}", if ln.is_empty() { "any" } else { &ln }), "kind": "beast", "title": s("family_name"), "sections": secs})
}

/// The weaknesses the hero KNOWS: a hero-visible row (codex::hero_rows) that names the family (its words or this
/// lens's family name) AND holds a weak key for the atom (codex::unlock: known beats rumour, earliest turn).
pub fn weakness_hint(card: &Value, rows: &[Row]) -> Vec<Value> {
    let mut fw = family(card["family"].as_str().unwrap_or("")).map_or(vec![], |f| strs(&f["words"]));
    fw.extend(toks(card["family_name"].as_str().unwrap_or("")));
    let about: Vec<Row> = rows.iter().filter(|r| r.words.iter().any(|w| fw.contains(w))).cloned().collect();
    strs(&card["weak"]).iter().zip(strs(&card["cancels"])).filter_map(|(w, n)| {
        let (st, turn) = codex::unlock(&keys(&b()["weak_keys"], w), &about)?;
        Some(json!({"atom": w, "status": st, "turn": turn, "text": fill(&t("weak"), &[("w", w.clone()), ("n", n)])}))
    }).collect()
}

fn known(root: &Path) -> Vec<Row> {
    let p = root.join("KNOWLEDGE.md");
    if !crate::core::store::is_file(&p) {
        return vec![];
    }
    codex::hero_rows(&crate::core::store::read_to_string(&p).unwrap_or_default().replace("\r\n", "\n"))
}


/// One monster's CODE FACTS text: what code holds + only the weaknesses the hero knows.
pub fn facts_line(card: &Value, rows: &[Row]) -> String {
    let hs = weakness_hint(card, rows);
    let left = arr(&card["weak"]).len() - hs.len();
    let weak = if hs.is_empty() { t("fact_none") } else {
        let list = hs.iter().map(|h| format!("{}{}", h["atom"].as_str().unwrap_or(""), if h["status"] == "rumour" { " (rumour)" } else { "" }))
            .collect::<Vec<_>>().join(", ");
        fill(&t("fact_weak"), &[("list", list)]) + &if left > 0 { fill(&t("fact_left"), &[("n", left.to_string())]) } else { String::new() }
    };
    let s = |k: &str| card[k].as_str().unwrap_or("").to_string();
    fill(&t("fact"), &[("name", s("name")), ("family", s("family")), ("role", s("role")), ("tier", s("tier")),
        ("cap", card["cap"].to_string()), ("health", card["health"].to_string()),
        ("hunt", card["hunt"]["tier"].as_str().unwrap_or("").into()), ("weak", weak)])
}

/// THE FACTS-LINE FUNCTION (another agent registers it): the monsters present -> one CODE FACTS line ("" = none).
pub fn facts_lines(root: &Path, cards: &[Value]) -> String {
    let cs: Vec<&Value> = cards.iter().filter(|c| family(c["family"].as_str().unwrap_or("")).is_some()).collect();
    if cs.is_empty() {
        return String::new();
    }
    let rows = known(root);
    t("fact_head") + &cs.iter().map(|c| facts_line(c, &rows)).collect::<Vec<_>>().join(" | ")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn call(f: &str, a: &Value) -> Value {
        let s = |k: &str| a[k].as_str().unwrap_or("").to_string();
        let mon = || monster(&s("family"), &s("role"), &s("tier"), &s("lens"), a["seed"].as_i64().unwrap_or(0));
        match f {
            "room_foe" => room_foe(&s("text"), a["boss"] == json!(true)).unwrap_or(Value::Null),
            "class_for" => class_for(&s("lens"), &s("archetype")).unwrap_or(Value::Null),
            "names" => json!(classes_for(&s("lens")).iter().map(|c| c["name"].clone()).collect::<Vec<_>>()),
            "trial" => json!(trial_classes(&s("lens"), &s("test")).iter().map(|c| c["id"].clone()).collect::<Vec<_>>()),
            "monster" => mon().unwrap_or(Value::Null),
            "families" => json!(families_for(&s("lens"))),
            "codex" => codex_entry(&mon().unwrap()),
            "hint" => {
                let m = mon().unwrap();
                let rows = codex::hero_rows(&s("knowledge"));
                json!({"hint": weakness_hint(&m, &rows), "fact": facts_line(&m, &rows)})
            }
            _ => panic!("{f}"),
        }
    }

    #[test]
    fn catalog_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/catalog_vectors.json")).unwrap();
        let cases = arr(&v["cases"]);
        assert!(cases.len() >= 15);
        for c in cases {
            assert_eq!(call(c["fn"].as_str().unwrap(), &c["args"]), c["want"], "{}", c["name"]);
        }
    }

    #[test]
    fn catalog_rules() {
        assert_eq!(arr(&c()["archetypes"]).len(), 60);
        // every family (and every elemental pick) has a systematic counter; every counter really cancels
        for f in arr(&b()["families"]) {
            for s in 0..12 {
                let m = monster(f["id"].as_str().unwrap(), "brute", "elite", "fantasy", s).unwrap();
                assert!(!arr(&m["weak"]).is_empty(), "{}", f["id"]);
                for (w, n) in strs(&m["weak"]).iter().zip(strs(&m["cancels"])) {
                    assert_eq!(skillatoms::react(&json!([w]), &json!([n]))["result"], "cancel");
                }
            }
        }
        assert_eq!(class_for("wuxia", "mystic").unwrap()["name"], "Cultivator");
        assert_eq!(class_for("cyberpunk", "mystic").unwrap()["name"], "Netrunner");
        assert_eq!(class_for("my own odd world", "mystic").unwrap()["name"], "Mystic");
        assert_eq!(trial_classes("wuxia", "nothing matches").len(), 60);
        // nothing shown before the hero learns it
        let m = monster("undead", "brute", "boss", "fantasy", 7).unwrap();
        assert!(weakness_hint(&m, &[]).is_empty());
        assert!(facts_line(&m, &[]).ends_with("weaknesses unknown"));
        assert!(facts_lines(Path::new("."), &[]).is_empty());
    }
}
