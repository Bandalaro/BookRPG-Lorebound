//! GM markdown -> styled runs for the story pane. Inline marks come from the app's own renderer
//! (lorebound_core::ui::richtext::inline, twin of python gmtext.inline); this file only adds the line kinds and the
//! dialogue colour, and drops the GM's {{fx:..}} markers (a half-streamed one too). Twin: gui/python/lorebound_gui/story.py
//! (same runs for the same text).
use lorebound_core::ui::richtext::inline;

/// (text, colour key in skin.json "story", bold, italic, underline)
pub type Run = (String, &'static str, bool, bool, bool);

const OPEN: char = '\u{201c}';
const CLOSE: char = '\u{201d}';
const BOTH: char = '"';

/// The length of the fx marker `tail` starts with ("{{..."), if any: python FX_MARK
/// `\{\{fx:[^}]*\}\}|\{\{[^}\n]*$` = a whole marker, or a half-streamed one that runs to the end (or a final newline).
fn fx_len(tail: &str) -> Option<usize> {
    if let Some(j) = tail.strip_prefix("{{fx:").and_then(|b| b.find('}').filter(|&j| b[j + 1..].starts_with('}'))) {
        return Some(5 + j + 2);
    }
    let body = &tail[2..];
    let j = body.find(['}', '\n']).unwrap_or(body.len());
    matches!(&body[j..], "" | "\n").then_some(2 + j)
}

/// The GM's {{fx:name}} markers dropped (python story.FX_MARK.sub; the TUI strips them with fx::parse_markers).
fn strip_fx(md: &str) -> String {
    let (mut out, mut from, mut i) = (String::with_capacity(md.len()), 0, 0);
    while let Some(k) = md[i..].find("{{") {
        let at = i + k;
        match fx_len(&md[at..]) {
            Some(n) => { out.push_str(&md[from..at]); (from, i) = (at + n, at + n); }
            None => i = at + 1,
        }
    }
    out + &md[from..]
}

pub fn render(md: &str) -> Vec<Run> {
    let mut runs: Vec<Run> = Vec::new();
    let mut quote = false;
    let md = strip_fx(md);
    let lines: Vec<&str> = md.split('\n').collect();
    for (n, line) in lines.iter().enumerate() {
        let t = line.trim();
        let (mut base, mut b0, mut i0, mut lead, mut body) = ("text", false, false, "", line.to_string());
        if t.starts_with("```") {
            body.clear();
        } else if t.starts_with('#') {
            (base, b0, body) = ("heading", true, t.trim_start_matches('#').trim().to_string());
        } else if t.starts_with('>') {
            (base, i0, body) = ("quote", true, t[1..].trim().to_string());
        } else if ["---", "***", "___"].contains(&t) {
            (base, body) = ("quote", "\u{2500}".repeat(24));
        } else if ["- ", "* ", "+ "].iter().any(|p| t.starts_with(p)) {
            (lead, body) = ("\u{2022} ", t[2..].to_string());
        }
        if t.is_empty() {
            quote = false; // a blank line ends any open dialogue
        }
        if !lead.is_empty() {
            runs.push((lead.into(), base, b0, i0, false));
        }
        let segs = if body.is_empty() { vec![] } else { inline(&body) };
        for seg in segs {
            let (b, i, u) = (b0 || seg.b, i0 || seg.i, seg.u);
            let mut piece = String::new();
            for ch in seg.text.chars() {
                if base == "text" && (ch == OPEN || ch == CLOSE || ch == BOTH) {
                    if ch == OPEN || (ch == BOTH && !quote) {
                        if !piece.is_empty() {
                            runs.push((std::mem::take(&mut piece), "text", b, i, u));
                        }
                        piece.push(ch);
                        quote = true;
                    } else {
                        piece.push(ch);
                        runs.push((std::mem::take(&mut piece), "dialogue", b, i, u));
                        quote = false;
                    }
                } else {
                    piece.push(ch);
                }
            }
            if !piece.is_empty() {
                runs.push((piece, if quote && base == "text" { "dialogue" } else { base }, b, i, u));
            }
        }
        if n + 1 < lines.len() {
            runs.push(("\n".into(), "text", false, false, false));
        }
    }
    runs
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn same_runs_as_python_demo() {
        let got = render("## Head\n\n\"Hi,\" she said. **Bold** and *it*.\n> quoted\n- item");
        let flat: String = got.iter().map(|r| r.0.as_str()).collect();
        assert_eq!(flat, "Head\n\n\"Hi,\" she said. Bold and it.\nquoted\n\u{2022} item");
        assert!(got.contains(&("\"Hi,\"".into(), "dialogue", false, false, false)));
        assert!(got.iter().any(|r| r.0 == "Bold" && r.2) && got.iter().any(|r| r.0 == "it" && r.3));
        assert_eq!(got[0], ("Head".into(), "heading", true, false, false));
        let flat: String = render("Fire {{fx:fire/burst}}roars.\nHalf {{fx:ic").iter().map(|r| r.0.as_str()).collect();
        assert_eq!(flat, "Fire roars.\nHalf ");
    }
}
