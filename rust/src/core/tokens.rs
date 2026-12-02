//! Token meter (docs/features/consequence-dial.md): per-turn tokens in / out (+ cost when a list price is known; local
//! and other providers show tokens only) and the campaign total, read from ~/.rpgtui/metrics.log (the `campaign`,
//! `tokens_in`, `tokens_out` fields of metrics::finish; `prompt_tokens` stands in for input on old Ollama lines).
//! Shown by /status, never the HUD. Prices: python/rpgtui/data/prices.json. Twin: python rpgtui/core/tokens.py.
#![allow(dead_code)] // the orchestrator wires /status in main.rs
use serde_json::Value;
use std::sync::OnceLock;

fn prices() -> &'static Value {
    static P: OnceLock<Value> = OnceLock::new();
    P.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/prices.json")).expect("prices.json"))
}

/// USD per 1M tokens (in, out) for a provider + model id: the longest listed prefix wins; None = unknown.
pub fn price(provider: &str, model: &str) -> Option<(f64, f64)> {
    let table = prices().get(provider)?.as_object()?;
    let best = table.keys().filter(|k| *k != "_doc" && model.starts_with(k.as_str())).max_by_key(|k| k.len())?;
    Some((table[best][0].as_f64()?, table[best][1].as_f64()?))
}

fn n(v: &Value) -> Option<u64> {
    v.as_u64()
}

/// (in, out, cost) of one metrics line; None where unknown. Cost needs a price and the input count.
pub fn turn_tokens(rec: &Value) -> (Option<u64>, Option<u64>, Option<f64>) {
    let tin = n(&rec["tokens_in"]).or_else(|| n(&rec["prompt_tokens"]));
    let tout = n(&rec["tokens_out"]);
    let p = price(rec["provider"].as_str().unwrap_or(""), rec["model"].as_str().unwrap_or(""));
    let cost = match (p, tin) {
        (Some((pi, po)), Some(i)) => Some((i as f64 * pi + tout.unwrap_or(0) as f64 * po) / 1e6),
        _ => None,
    };
    (tin, tout, cost)
}

fn int(x: Option<u64>) -> String {
    let Some(x) = x else { return "?".into() };
    let s = x.to_string();
    let mut out = String::new();
    for (i, c) in s.chars().enumerate() {
        if i > 0 && (s.len() - i) % 3 == 0 { out.push(','); }
        out.push(c);
    }
    out
}

fn usd(x: f64) -> String {
    if x > 0.0 && x < 0.01 { "<$0.01".into() } else { format!("~${x:.2}") }
}

/// The /status token block for campaign `slug` from metrics.log lines (bad lines skipped).
pub fn summarize(lines: &[&str], slug: &str) -> Vec<String> {
    let recs: Vec<Value> = lines.iter().filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .filter(|r| r.is_object() && !slug.is_empty() && r["campaign"].as_str() == Some(slug)).collect();
    if recs.is_empty() {
        return vec!["Tokens: no turns logged for this campaign yet.".into()];
    }
    let rows: Vec<_> = recs.iter().map(turn_tokens).collect();
    let (tin, tout, cost) = rows[rows.len() - 1];
    let mut last = format!("Tokens, last turn: {} in / {} out", int(tin), int(tout));
    if let Some(c) = cost { last += &format!(" ({})", usd(c)); }
    let ins: Vec<u64> = rows.iter().filter_map(|r| r.0).collect();
    let outs: Vec<u64> = rows.iter().filter_map(|r| r.1).collect();
    let costs: Vec<f64> = rows.iter().filter_map(|r| r.2).collect();
    let sum = |v: &[u64]| if v.is_empty() { None } else { Some(v.iter().sum()) };
    let plural = |k: usize| if k != 1 { "s" } else { "" };
    let mut total = format!("Tokens, campaign: {} in / {} out over {} turn{}", int(sum(&ins)), int(sum(&outs)), rows.len(), plural(rows.len()));
    if !costs.is_empty() {
        total += &format!(" ({}{})", usd(costs.iter().sum()), if costs.len() < rows.len() { ", priced turns only" } else { "" });
    }
    let blind = rows.iter().filter(|r| r.0.is_none() && r.1.is_none()).count();
    let mut out = vec![last, total];
    if blind > 0 {
        out.push(format!("({blind} turn{} without token counts from the provider)", plural(blind)));
    }
    out
}

/// /status: the token block for this campaign, read from ~/.rpgtui/metrics.log.
/// ponytail: reads the whole log per /status; index it if the log ever grows to many MB.
pub fn status_lines(slug: &str) -> Vec<String> {
    let text = crate::core::config::user_home().and_then(|h| std::fs::read(h.join(".rpgtui").join("metrics.log")).ok())
        .map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    summarize(&text.lines().collect::<Vec<_>>(), slug)
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/tokens_vectors.json");

    #[test]
    fn tokens_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["price"].as_array().unwrap() {
            let want = c[2].as_array().map(|a| (a[0].as_f64().unwrap(), a[1].as_f64().unwrap()));
            assert_eq!(price(c[0].as_str().unwrap(), c[1].as_str().unwrap()), want, "{c}");
        }
        for c in v["summarize"].as_array().unwrap() {
            let lines: Vec<&str> = c["lines"].as_array().unwrap().iter().map(|l| l.as_str().unwrap()).collect();
            let want: Vec<String> = c["want"].as_array().unwrap().iter().map(|l| l.as_str().unwrap().to_string()).collect();
            assert_eq!(summarize(&lines, c["slug"].as_str().unwrap()), want, "{}", c["name"]);
        }
    }

    #[test]
    fn tokens_metrics_line() {
        crate::core::metrics::begin();
        crate::core::metrics::campaign("vale");
        crate::core::metrics::usage(Some(100), Some(20));
        crate::core::metrics::usage(Some(50), None);
        let line = crate::core::metrics::finish("anthropic", "claude-opus-5-5", false, true, 0, "", 0.0, "tools");
        let r: Value = serde_json::from_str(&line).unwrap();
        assert_eq!((r["campaign"].as_str(), r["tokens_in"].as_u64(), r["tokens_out"].as_u64()), (Some("vale"), Some(150), Some(20)));
        assert_eq!(summarize(&[line.as_str()], "vale")[0], "Tokens, last turn: 150 in / 20 out (<$0.01)");
    }
}
