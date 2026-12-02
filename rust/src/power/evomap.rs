//! evomap.rs — the SKILL EVOLUTION MAP (docs/features/evolution-map.md, power-system.md §8). Twin of python
//! evomap.py; both read data/evomap.json and are pinned by data/evomap_vectors.json.
//! A skill's KIND is a point in skillatoms space, so code predicts what is near it: deepen (rank / realm up), branch
//! (+1 atom), shift (swap one atom in its axis), fuse (skillatoms::react merge / amplify with another OWNED skill),
//! awaken (one power tier up, only under the genre ceiling), mutate (a body atom, with a priced drawback). Predicted
//! nodes are silhouettes ("??? · fire · lance"); the AI names one when the hero reaches it. Deterministic (FNV),
//! bounded (<= show per skill). The ceiling steers suggestions only; an owned skill above it is never rejected.
use crate::ui::hud::fnv1a32;
use crate::power::skillatoms as sa;
use serde_json::{json, Value};
use std::collections::{BTreeSet, HashSet};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static C: OnceLock<Value> = OnceLock::new();
    C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/evomap.json")).expect("evomap.json"))
}
fn a() -> &'static Value {
    static C: OnceLock<Value> = OnceLock::new();
    C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/skillatoms.json")).expect("skillatoms.json"))
}
fn sfr(r: i64) -> i64 {
    static C: OnceLock<Value> = OnceLock::new();
    let p = C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/practice.json")).expect("practice.json"));
    p["sessions_for_rank"][r as usize].as_i64().unwrap_or(0)
}
fn ci(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str()).map(String::from).collect() }
pub(crate) fn tx(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }
fn un(k: &str) -> String { d()["unlock"][k].as_str().unwrap_or("").to_string() }
fn fill(s: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(s.to_string(), |s, (k, x)| s.replace(&format!("{{{k}}}"), x))
}
fn ax(x: &str) -> &str { x.split_once(':').map_or(x, |p| p.0) }
fn id(x: &str) -> &str { x.split_once(':').map_or("", |p| p.1) }
fn powers() -> Vec<String> { strs(&a()["powers"]) }
fn pidx(p: &str) -> usize { powers().iter().position(|x| x == p).unwrap_or(0) }
fn row(x: &str) -> Option<&'static Value> {
    a()["atoms"].get(ax(x))?.as_array()?.iter().find(|r| r["id"].as_str() == Some(id(x)))
}
fn cost(x: &str) -> i64 { row(x).map_or(a()["wild_cost"].as_i64().unwrap_or(2), |r| r["cost"].as_i64().unwrap_or(1)) }
fn pi(x: &str) -> usize { row(x).map_or(0, |r| pidx(r["power"].as_str().unwrap_or(""))) }
fn limit(axis: &str) -> usize { a()["limits"][axis].as_u64().unwrap_or(0) as usize }

/// Adding `x` beside an atom it cancels (skillatoms reactions: fire + frost, harm + heal) is never suggested.
fn cancels(atoms: &[String], x: &str) -> bool {
    let (i, ids): (&str, HashSet<&str>) = (id(x), atoms.iter().map(|y| id(y)).collect());
    a()["reactions"].as_array().into_iter().flatten().any(|r| {
        let (p, q, res) = (r[0].as_str().unwrap_or(""), r[1].as_str().unwrap_or(""), r[2].as_str().unwrap_or(""));
        res == "cancel" && p != q && (p == i && ids.contains(q) || q == i && ids.contains(p))
    })
}

/// The predicted next forms of one skill, best first, <= show. others = (name, atoms) of the hero's OTHER owned skills.
pub fn neighbours(atoms: &[String], rank: i64, realm: i64, genre: &str, seed: i64, others: &[(String, Vec<String>)]) -> Vec<Value> {
    let at: Vec<String> = atoms.iter().filter(|x| !x.is_empty()).cloned().collect::<BTreeSet<_>>().into_iter().collect();
    let (rank, realm) = (rank.max(0), realm.max(0));
    let (key, top, p) = (sa::kind_key(&at), pidx(&sa::ceiling(genre)), pidx(&sa::power(&at)));
    let lean: HashSet<String> = sa::key(genre).split('-').flat_map(|t| strs(&a()["lean"][t])).collect();
    let n_ax = |axis: &str| at.iter().filter(|x| ax(x) == axis).count();
    // branch / shift / mutate stay at the kind's own tier (and under the ceiling); a tier up is awaken's job
    let pool = |axis: &str, cap: usize| -> Vec<String> {
        a()["atoms"][axis].as_array().into_iter().flatten()
            .filter(|r| pidx(r["power"].as_str().unwrap_or("")) <= cap).map(|r| format!("{axis}:{}", r["id"].as_str().unwrap_or(""))).collect()
    };
    let cap = top.min(p);
    let edges = strs(&d()["edges"]);
    let mut cands: Vec<Vec<(i64, u32, Value)>> = vec![vec![]; edges.len()];
    let mut add = |edge: &str, new: Vec<String>, unlock: String, extra: i64, rk: i64, rl: i64, partner: &str, drawback: bool, lean_atom: &str, st: i64| {
        let new: Vec<String> = new.into_iter().collect::<BTreeSet<_>>().into_iter().collect();
        let dd = d()["base"][edge].as_i64().unwrap_or(0) + extra - if !lean_atom.is_empty() && lean.contains(id(lean_atom)) { ci("lean_bonus") } else { 0 };
        let dist = dd.max(1);
        let nk = sa::kind_key(&new);
        let h = fnv1a32(&format!("{seed}|{key}|{edge}|{nk}"));
        let e = edges.iter().position(|x| x == edge).unwrap();
        cands[e].push((dist, h, json!({"edge": edge, "atoms": new, "kind_key": nk, "kind_line": format!("{} · {}", tx("silhouette"), sa::kind_line(&new)),
            "roles": sa::roles(&new), "power": sa::power(&new), "rank": rk, "realm": rl, "step": (rk + st).min(ci("max_step")).max(0),
            "unlock": unlock, "distance": dist, "partner": partner, "drawback": drawback})));
    };
    if at.is_empty() { return vec![]; }
    if rank < ci("max_rank") {
        add("deepen", at.clone(), fill(&un("deepen"), &[("n", (sfr(rank + 1) - sfr(rank)).to_string())]), 0, rank + 1, realm, "", false, "", 0);
    } else {
        add("deepen", at.clone(), un("realm"), 0, rank, realm + 1, "", false, "", 0);
    }
    for axis in strs(&d()["branch_axes"]) {
        if n_ax(&axis) >= limit(&axis) { continue; }
        for x in pool(&axis, cap) {
            if at.contains(&x) || cancels(&at, &x) { continue; }
            let u = if axis == "mod" { fill(&un("branch_mod"), &[("n", (cost(&x) * ci("branch_sessions")).to_string())]) }
                    else if axis == "element" { un("branch_element") } else { un("branch") };
            let mut new = at.clone();
            new.push(x.clone());
            add("branch", new, u, cost(&x), rank, realm, "", false, &x, 0);
        }
    }
    for axis in strs(&d()["shift_axes"]) {
        for old in at.iter().filter(|x| ax(x) == axis) {
            let rest: Vec<String> = at.iter().filter(|x| *x != old).cloned().collect();
            for x in pool(&axis, cap) {
                if at.contains(&x) || cancels(&rest, &x) { continue; }
                let mut new = rest.clone();
                new.push(x.clone());
                add("shift", new, un("shift"), cost(&x), rank, realm, "", false, &x, 0);
            }
        }
    }
    for (name, oa) in others {
        let oa: Vec<String> = oa.iter().filter(|x| !x.is_empty()).cloned().collect::<BTreeSet<_>>().into_iter().collect();
        if oa.is_empty() || oa == at { continue; }
        let r = sa::react(&json!(at), &json!(oa));
        if !matches!(r["result"].as_str(), Some("merge" | "amplify")) { continue; } // only a reaction that pays fuses
        let mut both = at.clone();
        both.extend(oa.iter().cloned());
        let new = strs(&sa::validate(&json!(both))["atoms"]);
        if new.iter().collect::<HashSet<_>>() != at.iter().collect::<HashSet<_>>() {
            add("fuse", new, fill(&un("fuse"), &[("name", name.clone())]), 0, rank, realm, name, false, "", r["step"].as_i64().unwrap_or(0));
        }
    }
    if p + 1 <= top {
        for axis in strs(&d()["awaken_axes"]) {
            let have: Vec<String> = at.iter().filter(|x| ax(x) == axis).cloned().collect();
            for x in pool(&axis, p + 1) {
                if pi(&x) != p + 1 || at.contains(&x) || cancels(&at, &x) { continue; }
                let new = if have.len() < limit(&axis) {
                    let mut n = at.clone();
                    n.push(x.clone());
                    n
                } else { // the axis is full: the lowest-tier atom of it is replaced
                    let low = have.iter().min_by(|m, n| (pi(m), *m).cmp(&(pi(n), *n))).unwrap().clone();
                    let mut n: Vec<String> = at.iter().filter(|y| **y != low).cloned().collect();
                    n.push(x.clone());
                    n
                };
                add("awaken", new, un("awaken"), cost(&x), rank, realm + 1, "", false, &x, 0);
            }
        }
    }
    if n_ax("body") == 0 {
        for x in pool("body", cap) {
            let mut new = at.clone();
            new.push(x.clone());
            add("mutate", new, fill(&un("mutate"), &[("tier", d()["mutate_tier"].as_str().unwrap_or("").to_string())]), cost(&x), rank, realm, "", true, &x, 0);
        }
    }
    let skip: HashSet<String> = others.iter().map(|(_, oa)| sa::kind_key(&oa.iter().cloned().collect::<BTreeSet<_>>().into_iter().collect::<Vec<_>>())).collect();
    let mut picked: Vec<(i64, usize, u32, Value)> = vec![];
    for (e, cs) in cands.iter_mut().enumerate() {
        cs.sort_by_key(|c| (c.0, c.1));
        picked.extend(cs.iter().filter(|c| !skip.contains(c.2["kind_key"].as_str().unwrap_or(""))).take(ci("per_edge") as usize).map(|c| (c.0, e, c.1, c.2.clone())));
    }
    picked.sort_by_key(|c| (c.0, c.1, c.2));
    let (mut out, mut seen) = (vec![], HashSet::new());
    for c in picked {
        if out.len() < ci("show") as usize && seen.insert(c.3["kind_key"].as_str().unwrap_or("").to_string()) { out.push(c.3); }
    }
    out
}

// ---------------------------------------------------------------- the hero's map from the save

type Row = Vec<(String, String)>;
fn g(r: &Row, k: &str) -> String { r.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default() }

fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if !crate::core::store::is_file(&p) { return String::new(); }
    crate::core::store::read_to_string(&p).unwrap_or_default().replace("\r\n", "\n")
}

/// SKILLFX.md -> (## Kinds rows, ## Skills rows) (skillfx's table rule: atoms -> kinds, effect -> skills).
fn fx_tables(root: &Path) -> (Vec<Row>, Vec<Row>) {
    let text = read(root, "SKILLFX.md");
    let lines: Vec<&str> = text.split('\n').collect();
    let (mut kinds, mut skills) = (vec![], vec![]);
    for t in crate::core::records::tables(&text) {
        let has = |c: &str| t.head.iter().any(|h| h == c);
        let dst = if has("atoms") { &mut kinds } else if has("hook") || has("situation") || has("res") { continue } else if has("effect") { &mut skills } else { continue };
        for &i in &t.rows { dst.push(t.head.iter().cloned().zip(crate::core::records::cells(lines[i])).collect()); }
    }
    (kinds, skills)
}
fn num(s: &str) -> i64 { let s = s.trim(); if s.is_empty() { 0 } else { s.parse().unwrap_or(0) } }
fn atoms_cell(s: &str) -> Vec<String> { s.split('+').map(|x| x.trim().to_string()).filter(|x| !x.is_empty()).collect::<BTreeSet<_>>().into_iter().collect() }

/// The hero's owned skills (sheet + practice + SKILLFX ## Kinds), each with its predicted neighbours (`next`), + skills
/// of other actors with a ## Kinds row (witnessed: distant, learnable nodes). Python evomap.map.
pub fn map(root: &Path) -> Value {
    let hero = crate::power::practice::hero_id(root);
    let c = crate::core::records::state_map_text(&read(root, "CAMPAIGN.md"));
    let cg = |k: &str| c.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default();
    let genre = format!("{} {}", cg("genre_lens"), cg("genre")).trim().to_string();
    let seed = crate::games::diceledger::seed_of(root) as i64;
    let (kinds, fx) = fx_tables(root);
    let last = |rows: &[Row], sid: &str| rows.iter().rev().find(|r| g(r, "actor") == hero && g(r, "skill") == sid).cloned().unwrap_or_default();
    let mut used = std::collections::HashMap::new();
    for r in crate::power::practice::ledger_text(&read(root, crate::power::practice::ledger_file())) {
        if r.actor == hero { used.insert(r.skill.clone(), r.sessions); }
    }
    let mut sks: Vec<(String, String, i64)> = crate::power::ladder::skills(root, "").into_iter().map(|s| (s.skill, s.name, s.rank)).collect();
    let mut have: HashSet<String> = sks.iter().map(|s| s.0.clone()).collect();
    for r in fx.iter().chain(kinds.iter()).filter(|r| g(r, "actor") == hero) {
        let sid = g(r, "skill");
        if sid.is_empty() || !have.insert(sid.clone()) { continue; }
        let f = last(&fx, &sid);
        let name = if g(&f, "name").is_empty() { sid.clone() } else { g(&f, "name") };
        sks.push((sid, name, num(&g(&f, "rank"))));
    }
    let rl = crate::power::ascend::realm(root); // ladder-breakthroughs-trials.md: the hero's realm (0 = old saves)
    let mut owned: Vec<Value> = vec![];
    for (sid, name, rank) in sks {
        let (k, f) = (last(&kinds, &sid), last(&fx, &sid));
        let mut at = atoms_cell(&g(&k, "atoms"));
        let placed = at.is_empty();
        if placed { // no tags: placed on the map at the atoms its name lands on (wild: words kept)
            at = strs(&sa::validate(&json!([name]))["atoms"]).into_iter().collect::<BTreeSet<_>>().into_iter().collect();
        }
        let nfl = g(&f, "flaws").split(';').filter(|x| !x.trim().is_empty()).count() as i64;
        let step = (rank + nfl.min(a()["max_flaw_steps"].as_i64().unwrap_or(2))).max(num(&g(&k, "floor"))).min(ci("max_step"));
        owned.push(json!({"skill": sid, "name": name, "rank": rank, "rank_name": crate::power::practice::rank_name(rank), "realm": rl, "step": step,
            "atoms": at, "kind_line": sa::kind_line(&at), "roles": sa::roles(&at), "power": sa::power(&at), "placed": placed,
            "used": used.get(&sid).copied().unwrap_or(0)}));
    }
    let all: Vec<(String, Vec<String>)> = owned.iter().map(|o| (o["name"].as_str().unwrap_or("").to_string(), strs(&o["atoms"]))).collect();
    for (i, o) in owned.iter_mut().enumerate() {
        let others: Vec<(String, Vec<String>)> = all.iter().enumerate().filter(|(j, _)| *j != i).map(|(_, x)| x.clone()).collect();
        let mut next = neighbours(&all[i].1, o["rank"].as_i64().unwrap_or(0), o["realm"].as_i64().unwrap_or(0), &genre, seed, &others);
        let carry = o["step"].as_i64().unwrap_or(0) - o["rank"].as_i64().unwrap_or(0); // flaw steps / reward floor carry over
        for n in next.iter_mut() { n["step"] = json!((n["step"].as_i64().unwrap_or(0) + carry).min(ci("max_step")).max(0)); }
        o["next"] = json!(next);
    }
    let mut seen: Vec<Value> = vec![];
    for r in &kinds {
        let at = atoms_cell(&g(r, "atoms"));
        let actor = g(r, "actor");
        if actor.is_empty() || actor == hero || at.is_empty() { continue; }
        let skill = g(r, "skill");
        let name = fx.iter().find(|x| g(x, "actor") == actor && g(x, "skill") == skill && !g(x, "name").is_empty()).map(|x| g(x, "name")).unwrap_or_else(|| skill.clone());
        let set: HashSet<&String> = at.iter().collect();
        let dist = all.iter().map(|(_, oa)| set.symmetric_difference(&oa.iter().collect()).count()).min().unwrap_or(at.len());
        seen.push(json!({"actor": actor, "skill": skill, "name": name, "atoms": at, "kind_line": sa::kind_line(&at), "roles": sa::roles(&at),
            "power": sa::power(&at), "distance": dist, "actor_name": crate::social::situation::name_of(&actor),
            "unlock": fill(&un("witness"), &[("actor", crate::social::situation::name_of(&actor))])}));
    }
    seen.sort_by(|x, y| (x["distance"].as_i64(), x["actor"].as_str(), x["skill"].as_str()).cmp(&(y["distance"].as_i64(), y["actor"].as_str(), y["skill"].as_str())));
    seen.truncate(ci("witness_show") as usize);
    let mut m = json!({"hero": hero, "genre": genre, "ceiling": sa::ceiling(&genre), "seed": seed, "owned": owned, "witnessed": seen});
    crate::power::learning::decorate(root, &mut m); // learning-items.md hook: studied nodes + the carried grimoire
    m
}

// ---------------------------------------------------------------- the Grimoire tab (text; the views add the styles)

fn r(t: String, s: &str, k: String, o: i64) -> Value { json!({"t": t, "s": s, "k": k, "o": o}) }

/// [{t, s: head|lit|kind|dim|unlock|seen|blank, k: 'o3' / 'o3.1' / 'w0' / '' (not selectable), o: owner or -1}].
pub fn rows(m: &Value) -> Vec<Value> {
    let os = m["owned"].as_array().cloned().unwrap_or_default();
    if os.is_empty() { // learning-items.md: the "in your grimoire" section still shows
        let mut v = vec![r(tx("none"), "kind", String::new(), -1)];
        // skillatoms::suggest: a few seeded kinds native to this world (code-side only, never a prompt)
        let nat = sa::suggest(m["genre"].as_str().unwrap_or(""), 0, d()["native_show"].as_i64().unwrap_or(3));
        let nat: Vec<Value> = nat.as_array().into_iter().flatten()
            .map(|x| r(format!("  ◌ ??? · {}", x["line"].as_str().unwrap_or("")), "dim", String::new(), -1)).collect();
        if !nat.is_empty() {
            v.push(r(tx("native"), "head", String::new(), -1));
            v.extend(nat);
        }
        v.extend(crate::power::learning::grimoire_rows(m));
        return v;
    }
    let paths: usize = os.iter().map(|o| o["next"].as_array().map_or(0, Vec::len)).sum();
    let mut out = vec![r(fill(&tx("head"), &[("owned", os.len().to_string()), ("pl", if os.len() == 1 { "" } else { "s" }.into()), ("paths", paths.to_string())]), "head", String::new(), -1)];
    let s = |v: &Value| v.as_str().unwrap_or("").to_string();
    for (i, o) in os.iter().enumerate() {
        let i_ = i as i64;
        out.push(r(String::new(), "blank", String::new(), -1));
        out.push(r(format!("● {} · {}", s(&o["name"]), s(&o["rank_name"])), "lit", format!("o{i}"), i_));
        let placed = if o["placed"].as_bool() == Some(true) { format!("  ({})", tx("placed")) } else { String::new() };
        out.push(r(format!("  {}{placed}", s(&o["kind_line"])), "kind", String::new(), i_));
        let next = o["next"].as_array().cloned().unwrap_or_default();
        for (j, n) in next.iter().enumerate() {
            let last = j + 1 == next.len();
            out.push(r(format!("  {}─◌ {}", if last { '└' } else { '├' }, s(&n["kind_line"])), "dim", format!("o{i}.{j}"), i_));
            out.push(r(format!("  {}    {} · {}", if last { ' ' } else { '│' }, s(&n["edge"]), s(&n["unlock"])), "unlock", String::new(), i_));
        }
    }
    let ws = m["witnessed"].as_array().cloned().unwrap_or_default();
    if !ws.is_empty() {
        out.push(r(String::new(), "blank", String::new(), -1));
        out.push(r(tx("seen"), "head", String::new(), -1));
        for (k, w) in ws.iter().enumerate() {
            out.push(r(format!("◇ {} ({}) · {}", s(&w["name"]), s(&w["actor_name"]), s(&w["kind_line"])), "seen", format!("w{k}"), -1));
            out.push(r(format!("    {}", s(&w["unlock"])), "unlock", String::new(), -1));
        }
    }
    out.extend(crate::power::learning::grimoire_rows(m)); // learning-items.md
    out
}

/// Row indices whose connector (cols 2-3) is drawn lit: the owner's node down to a focused predicted node.
pub fn path(rs: &[Value], focus: usize) -> HashSet<usize> {
    let Some(f) = rs.get(focus) else { return HashSet::new() };
    if !f["k"].as_str().unwrap_or("").contains('.') { return HashSet::new(); }
    let o = f["o"].as_i64().unwrap_or(-1);
    let Some(top) = rs.iter().position(|x| x["k"].as_str() == Some(&format!("o{o}"))) else { return HashSet::new() };
    (top + 2..=focus).filter(|&i| rs[i]["o"].as_i64() == Some(o) && matches!(rs[i]["s"].as_str(), Some("dim" | "unlock"))).collect()
}

/// The selected node's panel: [(style title|muted|text|accent|bad, text)].
pub fn detail(m: &Value, key: &str) -> Vec<(String, String)> {
    let s = |v: &Value| v.as_str().unwrap_or("").to_string();
    let l = |st: &str, t: String| (st.to_string(), t);
    let env = |step: &Value, realm: &Value| {
        let sc = sa::scale_for(&s(&m["genre"]), realm.as_i64().unwrap_or(0));
        let unit = s(&sc["unit"]);
        format!("envelope step {step} · scale ×{}{}", sc["factor"], if unit.is_empty() { String::new() } else { format!(" · {unit}") })
    };
    let roles = |r: &Value| { let v = strs(r); l("muted", format!("succeeds on {}", if v.is_empty() { "any role (the GM's call)".into() } else { v.join(" + ") })) };
    let none = vec![l("muted", tx("none"))];
    if let Some(w) = key.strip_prefix('w').and_then(|k| k.parse::<usize>().ok()).and_then(|k| m["witnessed"].get(k)) {
        return vec![l("title", s(&w["name"])), l("muted", format!("witnessed · {}", s(&w["actor_name"]))), l("text", s(&w["kind_line"])), roles(&w["roles"]),
            l("muted", format!("power {} · {} atoms from your nearest skill", s(&w["power"]), w["distance"])), l("accent", format!("unlock: {}", s(&w["unlock"])))];
    }
    let Some(rest) = key.strip_prefix('o') else { return none };
    let (o, j) = rest.split_once('.').unwrap_or((rest, ""));
    let Some(sk) = o.parse::<usize>().ok().filter(|_| o.chars().all(|c| c.is_ascii_digit())).and_then(|o| m["owned"].get(o)) else { return none };
    if j.is_empty() {
        let mut out = vec![l("title", s(&sk["name"])), l("muted", format!("{} · {}", s(&sk["rank_name"]), env(&sk["step"], &sk["realm"]))),
            l("text", s(&sk["kind_line"])), roles(&sk["roles"]), l("muted", format!("power {} · genre ceiling {}", s(&sk["power"]), s(&m["ceiling"]))),
            l("muted", format!("{} practice sessions · {} paths ahead", sk["used"], sk["next"].as_array().map_or(0, Vec::len)))];
        if sk["placed"].as_bool() == Some(true) { out.push(l("muted", format!("{} (no tags yet)", tx("placed")))); }
        return out;
    }
    let Some(n) = j.parse::<usize>().ok().filter(|_| j.chars().all(|c| c.is_ascii_digit())).and_then(|j| sk["next"].get(j)) else { return none };
    let mut out = vec![l("title", tx("silhouette")), l("muted", format!("{} of {}", s(&n["edge"]), s(&sk["name"]))), l("text", s(&n["kind_line"])), roles(&n["roles"]),
        l("muted", format!("{} · {}", crate::power::practice::rank_name(n["rank"].as_i64().unwrap_or(0)), env(&n["step"], &n["realm"]))), l("accent", format!("unlock: {}", s(&n["unlock"])))];
    if n["drawback"].as_bool() == Some(true) { out.push(l("bad", "drawback: a priced cost comes with it".into())); }
    out.push(l("muted", "the GM names it when you reach it".into()));
    out
}

/// CODE FACTS seam (the lead wires it): <= n silhouette lines of the hero's most-used skill (practice sessions, then
/// rank; the first on a tie) for the GM to foreshadow. [] = no skills.
#[allow(dead_code)] // unwired seam until the engine registers it
pub fn facts_lines(root: &Path, n: usize) -> Vec<String> {
    let m = map(root);
    let mut best: Option<&Value> = None;
    for o in m["owned"].as_array().into_iter().flatten().filter(|o| o["next"].as_array().is_some_and(|x| !x.is_empty())) {
        let k = |v: &Value| (v["used"].as_i64().unwrap_or(0), v["rank"].as_i64().unwrap_or(0));
        if best.is_none_or(|b| k(o) > k(b)) { best = Some(o); }
    }
    let Some(b) = best else { return vec![] };
    let s = |v: &Value| v.as_str().unwrap_or("").to_string();
    b["next"].as_array().into_iter().flatten().take(n).map(|x| fill(&tx("facts"), &[("name", s(&b["name"])), ("line", s(&x["kind_line"])), ("edge", s(&x["edge"])), ("unlock", s(&x["unlock"]))])).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn call(root: &Path, f: &str, args: &Value) -> Value {
        let at = |k: &str| strs(&args[k]);
        match f {
            "neighbours" => {
                let others: Vec<(String, Vec<String>)> = args["others"].as_array().into_iter().flatten().map(|o| (o["name"].as_str().unwrap_or("").to_string(), strs(&o["atoms"]))).collect();
                json!(neighbours(&at("atoms"), args["rank"].as_i64().unwrap(), args["realm"].as_i64().unwrap_or(0), args["genre"].as_str().unwrap(), args["seed"].as_i64().unwrap(), &others))
            }
            "map" => map(root),
            "rows" => json!(rows(&map(root)).iter().map(|r| r["t"].clone()).collect::<Vec<_>>()),
            "detail" => json!(detail(&map(root), args["key"].as_str().unwrap()).into_iter().map(|(a, b)| vec![a, b]).collect::<Vec<_>>()),
            "facts" => json!(facts_lines(root, args["n"].as_u64().unwrap_or(2) as usize)),
            _ => panic!("{f}"),
        }
    }

    #[test]
    fn evomap_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/evomap_vectors.json")).unwrap();
        for (k, case) in v["cases"].as_array().unwrap().iter().enumerate() {
            let dir = std::env::temp_dir().join(format!("lbevomap-{}-{k}", std::process::id()));
            let _ = std::fs::remove_dir_all(&dir);
            std::fs::create_dir_all(&dir).unwrap();
            if let Some(fx) = v["fixtures"].get(case["fixture"].as_str().unwrap_or("")).and_then(Value::as_object) {
                for (rel, t) in fx { std::fs::write(dir.join(rel), t.as_str().unwrap()).unwrap(); }
            }
            let got = call(&dir, case["fn"].as_str().unwrap(), &case["args"]);
            let _ = std::fs::remove_dir_all(&dir);
            assert_eq!(got, case["want"], "{}", case["name"]);
        }
    }

    #[test]
    fn evomap_rules() {
        let fl: Vec<String> = ["verb:harm", "element:fire", "form:lance", "target:foe", "delivery:ranged"].map(String::from).to_vec();
        let ns = neighbours(&fl, 1, 0, "high fantasy", 7, &[]);
        assert!(!ns.is_empty() && ns.len() <= ci("show") as usize && ns[0]["edge"] == "deepen");
        assert!(ns.iter().all(|n| !(strs(&n["atoms"]).contains(&"element:frost".into()) && strs(&n["atoms"]).contains(&"element:fire".into()))));
        let fu: Vec<Value> = neighbours(&fl, 1, 0, "fantasy", 7, &[("Gale Step".into(), vec!["verb:move".into(), "element:wind".into()])]).into_iter().filter(|n| n["edge"] == "fuse").collect();
        assert!(!fu.is_empty() && fu[0]["step"] == 2, "fire + wind amplify: a fusion one step up");
        assert!(neighbours(&fl, 1, 0, "fantasy", 7, &[("Rime".into(), vec!["element:frost".into()])]).iter().all(|n| n["edge"] != "fuse"));
        assert!(neighbours(&["verb:harm".into(), "element:void".into()], 2, 0, "legal drama", 3, &[]).iter().all(|n| n["edge"] != "awaken"));
        assert!(neighbours(&[], 1, 0, "fantasy", 1, &[]).is_empty());
    }
}
