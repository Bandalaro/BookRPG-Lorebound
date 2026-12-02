//! The MERCHANT screen's view model (docs/features/ui-merchant-skilltree-design.md section 2.1, step 3).
//! Read-only aggregation of trade::stock + the haggle rows + the merchant mood + the keeper's card: the screen never
//! invents a price, it shows these numbers and buys / haggles / sells through the /buy /haggle /sell code paths.
//! Twin: python rpgtui/social/shop.py (vectors data/shop_vectors.json).
use crate::social::{crew, merchant, trade};
use serde_json::{json, Value};
use std::path::Path;

/// The 5-step mood meter = merchant_react.json bands.
pub const STEPS: [&str; 5] = ["cold", "cool", "plain", "warm", "devoted"];

/// Merchant ids at the hero's settlement.
pub fn merchants_here(root: &Path) -> Vec<String> {
    let Some(save) = trade::db(root) else { return vec![] };
    let pos = trade::state(root).into_iter().find(|(k, _)| k == "position").map(|(_, v)| v).unwrap_or_default();
    let pid = crate::world::world::find(&save, &crate::world::world::here(&pos));
    if pid.is_empty() { vec![] } else { trade::merchants_at(root, &pid) }
}

/// A band figure (an id or a name, as in STATE present) -> the merchant here it names.
pub fn merchant_of(root: &Path, who: &str) -> Option<String> {
    let k = who.trim().trim_matches(|c| matches!(c, '[' | ']' | '"' | '\'')).to_lowercase();
    let save = trade::db(root)?;
    merchants_here(root).into_iter().find(|mid| {
        mid.to_lowercase() == k || trade::merchant(&save, mid).is_some_and(|m| m.name.to_lowercase() == k)
    })
}

/// -> {id, name, place, faction, persona, mbti, tier, standing, price_pct, band, step, visits, last, coin, coins,
/// wares: [{name, class, grade, qty, max_qty, base, floor, price, haggled, rounds, max_rounds, closed, restock}]} or
/// Null (no such merchant).
pub fn view_model(root: &Path, mid: &str, now: Option<i64>) -> Value {
    let Some(save) = trade::db(root) else { return Value::Null };
    let Some(m) = trade::merchant(&save, mid) else { return Value::Null };
    let mut wares = trade::stock(root, mid, now);
    let day = trade::day(root, now);
    let (v, tier) = trade::standing(root, &m.faction);
    let mo = merchant::mood(&save.con(), mid);
    let card = crew::cards(root).into_iter().find(|(k, _)| k == mid).map(|(_, c)| c).unwrap_or_default();
    let band = merchant::r()["bands"][&tier].as_str().unwrap_or("plain").to_string();
    let band = crate::social::appearance::merchant_band(&band, mid, root).0;
    let hg: Vec<(String, i64, i64, Option<i64>, i64)> = save.con()
        .prepare("SELECT ware, day, rounds, price, closed FROM haggle WHERE merchant=?1")
        .and_then(|mut st| st.query_map([mid], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?)))?.collect())
        .unwrap_or_default();
    let per = trade::d()["restock_qty"].as_i64().unwrap_or(1).max(1);
    let max_rounds = trade::d()["max_rounds"].as_i64().unwrap_or(0);
    for w in wares.iter_mut() {
        let h = hg.iter().find(|h| h.1 == day && w["name"].as_str() == Some(h.0.as_str()));
        let (r, p, c) = h.map_or((0, None, 0), |h| (h.2, h.3, h.4));
        let o = w.as_object_mut().unwrap();
        o.insert("haggled".into(), json!(p));
        o.insert("rounds".into(), json!(r));
        o.insert("max_rounds".into(), json!(max_rounds));
        o.insert("closed".into(), json!(c != 0));
        let restock = if o["qty"].as_i64().unwrap_or(0) < 1 { (1 + per - 1) / per } else { 0 }; // python -(-1 // per)
        o.insert("restock".into(), json!(restock));
    }
    let (key, have) = trade::coins(&trade::state(root));
    let last: Vec<&str> = [mo.last_sit.as_str(), mo.last_ware.as_str()].into_iter().filter(|x| !x.is_empty()).collect();
    json!({"id": mid, "name": m.name, "place": m.place, "faction": m.faction,
           "persona": mo.persona.clone().filter(|p| !p.is_empty()).unwrap_or_else(|| merchant::personality(mid, &m.name, &card, m.rank)),
           "mbti": crew::type_of(&card), "tier": tier, "standing": v, "price_pct": trade::rep_price(10000, v) / 100 - 100,
           "band": band, "step": STEPS.iter().position(|s| *s == band).unwrap_or(2), "visits": mo.n,
           "last": last.join(" ").replace('_', " "),
           "coin": if key.is_empty() { trade::coin_name(&save) } else { key }, "coins": have, "wares": wares})
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    /// python shop.fixture: the trade vectors' world + Dun + 250 coins.
    pub fn fixture(tag: &str) -> std::path::PathBuf {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/trade_vectors.json")).unwrap();
        let dir = std::env::temp_dir().join(format!("lb_shop_{tag}_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (name, text) in v["scenario"]["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), &text.as_str().unwrap().replace("coins=40", "coins=250")).unwrap();
        }
        crate::core::store::write(&dir.join("NPCS.md"), "## npc:dun\n| field | value |\n|---|---|\n| name | Grizzled Dun |\n| type | ISTJ |\n| look | bald, grey beard, apron |\n").unwrap();
        let dun = json!({"id": "npc:dun", "name": "Grizzled Dun", "place": "loc:tankard", "faction": "Fenwick Traders", "shrewdness": 2,
            "wares": [{"name": "lamellar cuirass", "class": "armor", "qty": 2}, {"name": "iron jian", "class": "weapon", "qty": 3},
                      {"name": "masterwork glaive", "class": "weapon", "grade": "masterwork", "qty": 1},
                      {"name": "leather apron", "class": "clothing", "qty": 4}, {"name": "iron helm", "class": "armor", "grade": "fine", "qty": 1},
                      {"name": "whetstone", "class": "tool", "qty": 9}]});
        assert!(trade::add_merchant(&dir, &dun, v["scenario"]["now"].as_i64()).is_empty());
        dir
    }

    #[test]
    fn shop_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/shop_vectors.json")).unwrap();
        let dir = fixture("v");
        let t = Some(1000);
        assert_eq!(json!(merchants_here(&dir)), v["here"]);
        assert_eq!(merchant_of(&dir, "Grizzled Dun").as_deref(), Some("npc:dun"));
        assert_eq!(merchant_of(&dir, "Hilda"), None);
        assert_eq!(view_model(&dir, "npc:dun", t), v["vm"]);
        trade::buy(&dir, "npc:dun", "iron helm", 1, t);
        assert_eq!(view_model(&dir, "npc:dun", t), v["vm_bought"]);
        trade::haggle(&dir, "npc:dun", "iron jian", Some(7), Some(0), t);
        assert_eq!(view_model(&dir, "npc:dun", t), v["vm_haggled"]);
        assert_eq!(view_model(&dir, "npc:nobody", t), v["none"]);
    }
}
