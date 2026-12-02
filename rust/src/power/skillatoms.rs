//! skillatoms.rs — the KIND layer under skillfx (docs/features/combinatorial-skills.md). Twin of
//! python/rpgtui/power/skillatoms.py; both read python/rpgtui/data/skillatoms.json and are pinned by skillatoms_vectors.json.
//!
//! AI-FIRST: the AI invents a skill freely, THEN tags it with a few free words. Code maps each word to the closest atom
//! (exact id, a listed word, a stem, each word of a phrase) or keeps it as `wild:<word>`; it never refuses a skill and
//! never rewrites its effect. Atoms say what a skill IS; the skillfx rank envelope still says how BIG. Integer + FNV only.
#![allow(dead_code)] // suggest / success / role_map: later phases (bestiary, classes, genesis attribute map)

use crate::ui::hud::fnv1a32;
use serde_json::{json, Value};
use std::collections::{BTreeSet, HashMap};
use std::sync::OnceLock;

pub(crate) fn d() -> &'static Value {
    static C: OnceLock<Value> = OnceLock::new();
    C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/skillatoms.json")).expect("skillatoms.json"))
}
fn strs(v: &Value) -> Vec<String> {
    v.as_array().into_iter().flatten().filter_map(|x| x.as_str()).map(String::from).collect()
}
fn ci(k: &str) -> i64 {
    d()[k].as_i64().unwrap_or(0)
}
fn axes() -> Vec<String> {
    strs(&d()["axes"])
}
fn atoms_of(ax: &str) -> &'static Vec<Value> {
    static E: Vec<Value> = Vec::new();
    d()["atoms"][ax].as_array().unwrap_or(&E)
}
fn txt(k: &str) -> String {
    d()["text"][k].as_str().unwrap_or("").to_string()
}

/// python "-".join(re.sub(r"[^a-z0-9]+", " ", s.lower()).split())
pub fn key(s: &str) -> String {
    s.to_lowercase().split(|c: char| !(c.is_ascii_lowercase() || c.is_ascii_digit())).filter(|w| !w.is_empty())
        .collect::<Vec<_>>().join("-")
}

/// 'axis:id' -> atom row.
fn atom(a: &str) -> Option<&'static Value> {
    let (ax, id) = a.split_once(':')?;
    atoms_of(ax).iter().find(|x| x["id"] == id)
}

/// term -> 'axis:id': every id first (axis order), then every listed word (first wins).
fn index() -> &'static HashMap<String, String> {
    static I: OnceLock<HashMap<String, String>> = OnceLock::new();
    I.get_or_init(|| {
        let mut out = HashMap::new();
        for ax in axes() {
            for a in atoms_of(&ax) {
                let id = a["id"].as_str().unwrap_or("");
                out.entry(id.to_string()).or_insert(format!("{ax}:{id}"));
            }
        }
        for ax in axes() {
            for a in atoms_of(&ax) {
                let id = a["id"].as_str().unwrap_or("");
                for w in strs(&a["words"]) {
                    out.entry(key(&w)).or_insert(format!("{ax}:{id}"));
                }
            }
        }
        out
    })
}

fn look(k: &str) -> Option<String> {
    let mut vs = vec![k.to_string()];
    for st in d()["stems"].as_array().into_iter().flatten() {
        let (s, r) = (st[0].as_str().unwrap_or(""), st[1].as_str().unwrap_or(""));
        if k.ends_with(s) && k.len() as i64 - s.len() as i64 >= ci("min_stem") {
            vs.push(format!("{}{r}", &k[..k.len() - s.len()]));
        }
    }
    vs.iter().find_map(|v| index().get(v).cloned())
}

/// A free AI tag -> (canonical atoms, wild key or "").
fn map_word(word: &str) -> (Vec<String>, String) {
    let wl = ci("wild_len") as usize;
    let mut raw = word.trim().to_lowercase();
    if let Some((pre, rest)) = raw.clone().split_once(':') {
        if pre == "wild" {
            let k: String = key(rest).chars().take(wl).collect();
            return if k.is_empty() { (vec![], String::new()) } else { (vec![format!("wild:{k}")], String::new()) };
        }
        if axes().iter().any(|a| a == pre) {
            let c = format!("{pre}:{}", key(rest));
            if atom(&c).is_some() {
                return (vec![c], String::new());
            }
            raw = rest.to_string();
        }
    }
    let k = key(&raw);
    if k.is_empty() {
        return (vec![], String::new());
    }
    if let Some(h) = look(&k) {
        return (vec![h], String::new());
    }
    let hits: Vec<String> = k.split('-').filter_map(look).collect();
    if !hits.is_empty() {
        return (hits, String::new());
    }
    let k: String = k.chars().take(wl).collect();
    (vec![format!("wild:{k}")], k)
}

fn ax_of(a: &str) -> &str {
    a.split_once(':').map_or(a, |x| x.0)
}

/// The AI's tags (list of words or one comma string) -> {atoms, notes}; over an axis limit the extra is dropped.
pub fn validate(atoms: &Value) -> Value {
    let items: Vec<Value> = match atoms {
        Value::String(s) => s.split(',').map(|x| json!(x)).collect(),
        Value::Array(a) => a.clone(),
        _ => vec![],
    };
    let (mut out, mut notes, mut n): (Vec<String>, Vec<String>, HashMap<String, i64>) = (vec![], vec![], HashMap::new());
    for w in items.iter().take(ci("max_input") as usize) {
        let Some(w) = w.as_str() else { continue };
        let (got, wild) = map_word(w);
        if !wild.is_empty() {
            let shown: String = w.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(40).collect();
            notes.push(txt("wild").replace("{word}", &shown).replace("{key}", &wild));
        }
        for a in got {
            if out.contains(&a) {
                continue;
            }
            let ax = ax_of(&a).to_string();
            let lim = d()["limits"][ax.as_str()].as_i64().unwrap_or(0);
            if *n.get(&ax).unwrap_or(&0) >= lim {
                notes.push(txt("dropped").replace("{atom}", &a).replace("{axis}", &ax).replace("{max}", &lim.to_string()));
                continue;
            }
            *n.entry(ax).or_insert(0) += 1;
            out.push(a);
        }
    }
    json!({"atoms": out, "notes": notes})
}

pub fn kind_key(atoms: &[String]) -> String {
    atoms.iter().cloned().collect::<BTreeSet<_>>().into_iter().collect::<Vec<_>>().join("+")
}

/// Seeded FNV-1a of the sorted atoms: 16 hex, the same in every save and both apps.
pub fn kind_id(atoms: &[String]) -> String {
    let (k, s) = (kind_key(atoms), d()["id_seed"].as_str().unwrap_or(""));
    if k.is_empty() { String::new() } else { format!("{:08x}{:08x}", fnv1a32(&format!("{s}|{k}")), fnv1a32(&format!("{k}|{s}"))) }
}

fn powers() -> Vec<String> {
    strs(&d()["powers"])
}
fn pidx(p: &str) -> usize {
    powers().iter().position(|x| x == p).unwrap_or(0)
}

/// A kind's power tier = its highest atom's (wild: mundane). Reported, never enforced.
pub fn power(atoms: &[String]) -> String {
    let i = atoms.iter().filter_map(|a| atom(a)).map(|a| pidx(a["power"].as_str().unwrap_or(""))).max().unwrap_or(0);
    powers()[i].clone()
}

/// The genre's power ceiling (lens words -> the highest tier; none -> ceiling_default). Steers suggest() only.
fn hits(genre: &str) -> Vec<usize> {
    let c = &d()["ceilings"];
    key(genre).split('-').filter_map(|t| c[t].as_str()).map(pidx).collect()
}

pub fn ceiling(genre: &str) -> String {
    match hits(genre).iter().max() {
        Some(&i) => powers()[i].clone(),
        None => d()["ceiling_default"].as_str().unwrap_or("").to_string(),
    }
}

/// GENRE SCALE {tier, factor, unit, keys}: no ceiling word = factor 1 (old saves); step = a later ladder (0 today).
pub fn scale_for(genre: &str, step: i64) -> Value {
    let sc = &d()["scale"];
    let st = step.clamp(0, sc["max_step"].as_i64().unwrap_or(0)) as u32;
    let lm = sc["ladder_mult"].as_i64().unwrap_or(1).pow(st);
    match hits(genre).iter().max() {
        None => json!({"tier": "", "factor": lm, "unit": "", "keys": sc["keys"]}),
        Some(&i) => {
            let t = powers()[i].clone();
            let row = &sc["tiers"][t.as_str()];
            json!({"tier": t, "factor": row["factor"].as_i64().unwrap_or(1) * lm, "unit": row["unit"], "keys": sc["keys"]})
        }
    }
}

/// A skillfx envelope with the scale's keys multiplied (harm / heal / roll never).
pub fn scaled(env: &Value, scale: &Value) -> Value {
    let (f, keys) = (scale["factor"].as_i64().unwrap_or(1), strs(&scale["keys"]));
    let mut out = env.clone();
    if let Some(o) = out.as_object_mut() {
        for (k, v) in o.iter_mut() {
            if let (true, Some(n)) = (keys.contains(k), v.as_i64()) {
                *v = json!(n * f);
            }
        }
    }
    out
}

fn sorted_axis(atoms: &[String], ax: &str) -> Vec<String> {
    atoms.iter().filter(|a| ax_of(a) == ax).cloned().collect::<BTreeSet<_>>().into_iter().collect()
}

/// 'harm · frost · lance · foe · ranged · +chained' (+ ' [tier]' above mundane).
pub fn kind_line(atoms: &[String]) -> String {
    let mut parts = vec![];
    for ax in ["verb", "element", "form", "target", "delivery", "body", "mod", "wild"] {
        for a in sorted_axis(atoms, ax) {
            let i = a.split_once(':').map_or("", |x| x.1);
            parts.push(match ax { "mod" => format!("+{i}"), "wild" => format!("~{i}"), _ => i.to_string() });
        }
    }
    let pw = power(atoms);
    let tail = if !parts.is_empty() && pidx(&pw) != 0 { format!(" [{pw}]") } else { String::new() };
    parts.join(" · ") + &tail
}

/// Attribute roles that drive SUCCESS (never size): verb, element, body, form order, max 2.
pub fn roles(atoms: &[String]) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    for ax in ["verb", "element", "body", "form"] {
        for a in sorted_axis(atoms, ax) {
            let r = atom(&a).and_then(|x| x["role"].as_str()).unwrap_or("").to_string();
            if !r.is_empty() && !out.contains(&r) && out.len() < 2 {
                out.push(r);
            }
        }
    }
    out
}

/// primary + half the secondary, capped at the best single + 1.
pub fn capability(p: i64, s: i64) -> i64 {
    (p + s.max(0) / 2).min(p.max(s) + 1)
}

/// capability() from the hero's attribute values per role.
pub fn success(atoms: &[String], attrs: &Value) -> i64 {
    let r = roles(atoms);
    let g = |k: &str| attrs[k].as_i64().unwrap_or(0);
    match r.len() {
        0 => 0,
        1 => capability(g(&r[0]), 0),
        _ => capability(g(&r[0]), g(&r[1])),
    }
}

/// World attribute words -> {role: word} (a role with no word borrows a mapped fallback role's word).
pub fn role_map(words: &Value) -> Value {
    let ws: Vec<String> = strs(words).into_iter().filter(|w| !key(w).is_empty()).collect();
    if ws.is_empty() {
        return json!({});
    }
    let roles_ = strs(&d()["roles"]);
    let mut out: HashMap<String, String> = HashMap::new();
    for r in &roles_ {
        let rw = strs(&d()["role_words"][r.as_str()]);
        if let Some(w) = ws.iter().find(|w| rw.contains(&key(w))) {
            out.insert(r.clone(), w.clone());
        }
    }
    for _ in &roles_ {
        for r in &roles_ {
            if !out.contains_key(r) {
                if let Some(w) = strs(&d()["role_fallback"][r.as_str()]).iter().find_map(|f| out.get(f).cloned()) {
                    out.insert(r.clone(), w);
                }
            }
        }
    }
    let mut o = serde_json::Map::new();
    for r in &roles_ {
        o.insert(r.clone(), json!(out.get(r).cloned().unwrap_or_else(|| ws[0].clone())));
    }
    Value::Object(o)
}

fn cost(a: &str, aff: &[String]) -> i64 {
    let c = if ax_of(a) == "wild" { ci("wild_cost") } else { atom(a).and_then(|x| x["cost"].as_i64()).unwrap_or(1) };
    let id = a.split_once(':').map_or("", |x| x.1);
    (c - if aff.iter().any(|x| x == a || x == id) { 1 } else { 0 }).max(1)
}

/// Tags -> the kind + budget (budget[rank + min(flaws, 2)], every atom >= 1, over budget drops the costliest mod).
pub fn compose(atoms: &Value, rank: i64, flaws: i64, affinity: &Value) -> Value {
    let v = validate(atoms);
    let mut at = strs(&v["atoms"]);
    let mut notes = strs(&v["notes"]);
    let aff: Vec<String> = affinity.as_array().into_iter().flatten().filter_map(|x| x.as_str()).map(|x| x.trim().to_lowercase()).collect();
    let bl = d()["budget"].as_array().cloned().unwrap_or_default();
    let i = (rank + flaws.max(0).min(ci("max_flaw_steps"))).clamp(0, bl.len() as i64 - 1);
    let bud = bl[i as usize].as_i64().unwrap_or(1);
    let total = |at: &[String]| at.iter().map(|a| cost(a, &aff)).sum::<i64>().max(1);
    let mut spend = total(&at);
    while spend > bud {
        let mut drop: Option<(String, i64)> = None;
        for a in at.iter().filter(|a| ax_of(a) == "mod") {
            let c = cost(a, &aff);
            if drop.as_ref().map_or(true, |(_, b)| c >= *b) {
                drop = Some((a.clone(), c));
            }
        }
        let Some((dr, _)) = drop else {
            notes.push(txt("still_over").replace("{spend}", &spend.to_string()).replace("{budget}", &bud.to_string()));
            break;
        };
        at.retain(|a| *a != dr);
        notes.push(txt("over").replace("{atom}", &dr).replace("{spend}", &spend.to_string()).replace("{budget}", &bud.to_string()));
        spend = total(&at);
    }
    let nm = at.iter().filter(|a| ax_of(a) == "mod").count() as i64;
    json!({"atoms": at, "kind_key": kind_key(&at), "id": kind_id(&at), "line": kind_line(&at), "budget": bud, "spend": spend,
           "steps": ((bud - spend).max(0) / 2).min(i), "fatigue": nm * ci("mod_fatigue"), "roles": roles(&at),
           "power": power(&at), "notes": notes})
}

/// n seeded kinds for a genre, under its power ceiling, its `lean` atoms on even hashes. Code-side only.
pub fn suggest(genre: &str, seed: i64, n: i64) -> Value {
    let g = key(genre);
    let top = pidx(&ceiling(genre));
    let lean: BTreeSet<String> = g.split('-').flat_map(|t| strs(&d()["lean"][t])).collect();
    let ok = |a: &&Value| pidx(a["power"].as_str().unwrap_or("")) <= top;
    let mut out = vec![];
    for k in 0..n.max(0) {
        let mut at: Vec<String> = vec![];
        for ax in strs(&d()["core"]) {
            let pool: Vec<String> = atoms_of(&ax).iter().filter(ok).filter_map(|a| a["id"].as_str()).map(String::from).collect();
            let lp: Vec<String> = pool.iter().filter(|x| lean.contains(*x)).cloned().collect();
            let h = fnv1a32(&format!("{seed}|{g}|{k}|{ax}"));
            let src = if !lp.is_empty() && h % 2 == 0 { &lp } else { &pool };
            at.push(format!("{ax}:{}", src[(h >> 1) as usize % src.len()]));
        }
        let h = fnv1a32(&format!("{seed}|{g}|{k}|mod"));
        if h % 3 == 0 {
            let mods: Vec<&Value> = atoms_of("mod").iter().filter(ok).collect();
            at.push(format!("mod:{}", mods[(h >> 2) as usize % mods.len()]["id"].as_str().unwrap_or("")));
        }
        out.push(json!({"atoms": at, "kind_key": kind_key(&at), "id": kind_id(&at), "line": kind_line(&at)}));
    }
    Value::Array(out)
}

/// Extra fatigue per use per mod atom (skillfx adjudicate charges it from the ## Kinds row).
pub fn mod_fatigue() -> i64 {
    ci("mod_fatigue")
}

/// Tags / canonical atoms / a kind_key ('a+b') -> the atom ids (wild words never react).
fn ids(atoms: &Value) -> BTreeSet<String> {
    let v = match atoms {
        Value::String(s) => validate(&json!(s.replace('+', ","))),
        x => validate(x),
    };
    strs(&v["atoms"]).iter().filter(|a| ax_of(a) != "wild").map(|a| a.split_once(':').map_or("", |x| x.1).to_string()).collect()
}

/// Two skills' atoms -> the code-owned reaction (phase 2): the first `reactions` row whose two ids sit one in each
/// skill (unordered). {result cancel|merge|amplify|none, step (react_step), pair "x+y", into (merge only)}.
pub fn react(a_atoms: &Value, b_atoms: &Value) -> Value {
    let (a, b) = (ids(a_atoms), ids(b_atoms));
    for row in d()["reactions"].as_array().into_iter().flatten() {
        let (x, y, r) = (row[0].as_str().unwrap_or(""), row[1].as_str().unwrap_or(""), row[2].as_str().unwrap_or(""));
        if a.contains(x) && b.contains(y) || a.contains(y) && b.contains(x) {
            let (res, into) = r.split_once(':').unwrap_or((r, ""));
            return json!({"result": res, "step": d()["react_step"][res].as_i64().unwrap_or(0), "pair": format!("{x}+{y}"), "into": into});
        }
    }
    json!({"result": "none", "step": 0, "pair": "", "into": ""})
}

#[cfg(test)]
mod tests {
    use super::*;

    fn call(f: &str, a: &Value) -> Value {
        let at = |k: &str| strs(&validate(&a[k])["atoms"]);
        match f {
            "validate" => validate(&a["atoms"]),
            "compose" => compose(&a["atoms"], a["rank"].as_i64().unwrap(), a["flaws"].as_i64().unwrap_or(0), &a["affinity"]),
            "suggest" => suggest(a["genre"].as_str().unwrap(), a["seed"].as_i64().unwrap(), a["n"].as_i64().unwrap_or(8)),
            "success" => json!(success(&at("atoms"), &a["attrs"])),
            "power" => json!({"power": power(&at("atoms")), "ceiling": ceiling(a["genre"].as_str().unwrap())}),
            "role_map" => role_map(&a["words"]),
            "scale" => {
                let sc = scale_for(a["genre"].as_str().unwrap(), a["step"].as_i64().unwrap_or(0));
                json!({"env": scaled(&a["env"], &sc), "scale": sc})
            }
            "react" => react(&a["a"], &a["b"]),
            "capability" => json!(capability(a["primary"].as_i64().unwrap(), a["secondary"].as_i64().unwrap_or(0))),
            x => panic!("unknown fn {x}"),
        }
    }

    #[test]
    fn skillatoms_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/skillatoms_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert!(cases.len() >= 20);
        for c in cases {
            assert_eq!(call(c["fn"].as_str().unwrap(), &c["args"]), c["want"], "{}", c["name"]);
        }
    }

    #[test]
    fn skillatoms_rules() {
        let ids: Vec<String> = axes().iter().flat_map(|ax| atoms_of(ax).iter().map(|a| a["id"].as_str().unwrap().to_string())).collect();
        assert_eq!(ids.len(), ids.iter().collect::<BTreeSet<_>>().len(), "ids unique across axes");
        assert_eq!(kind_id(&["verb:harm".into(), "element:fire".into()]), kind_id(&["element:fire".into(), "verb:harm".into()]));
        assert_eq!(compose(&json!([]), 3, 0, &Value::Null)["spend"], json!(1));
        assert_eq!(ceiling("legal drama"), "mundane");
        assert_eq!(react(&json!("element:water+verb:harm"), &json!(["fire"]))["into"], json!("steam"));
        assert!(suggest("legal drama", 3, 20).as_array().unwrap().iter().all(|x| power(&strs(&x["atoms"])) == "mundane"));
    }
}
