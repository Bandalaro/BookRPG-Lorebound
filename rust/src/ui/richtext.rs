//! GM reply renderer — Rust twin of python/rpgtui/ui/gmtext.py (same spec, same test vectors).
//! Markdown the GM writes -> styled, word-wrapped ratatui lines; raw markup never shows.
//!  blocks: # heading (accent bold; h1/h2 + ━ rule), > quote (▌ italic muted), - * + bullets
//!          (•), 1. numbered, --- rule, ``` code (muted), dice line -> 🎲 badge (total + outcome
//!          only), blank lines collapse to one gap, single newlines kept.
//!  inline: **b** __b__ *i* _i_ <u>u</u> ~~s~~ `code` \-escapes; openers need a non-space after,
//!          closers a non-space before; an unclosed opener styles to the end of its block (so a
//!          half-streamed "**bol" is already bold).
//!  highlight: "dialogue" / “dialogue” -> theme.dialogue; ALL-CAPS SFX (3+ letters) ending in !
//!          or inside emphasis -> bold accent.
use crate::ui::theme::Theme;
use ratatui::prelude::*;

pub const RULE_W: usize = 40;

// ------------------------------------------------------------------ inline
#[derive(Clone, Default, Debug, PartialEq)]
pub struct Seg {
    pub text: String,
    pub b: bool,
    pub i: bool,
    pub u: bool,
    pub s: bool,
    pub code: bool,
}

pub fn inline(src: &str) -> Vec<Seg> {
    let c: Vec<char> = src.chars().collect();
    let n = c.len();
    let (mut b, mut it, mut u, mut s) = (false, false, false, false);
    let (mut ob, mut oi): (&str, &str) = ("", ""); // which marker opened bold / italic
    let mut out = Vec::new();
    let mut buf = String::new();
    let starts = |i: usize, m: &str| m.chars().enumerate().all(|(k, mc)| c.get(i + k).map_or(false, |x| x.eq_ignore_ascii_case(&mc)));
    let mut i = 0;
    macro_rules! flush {
        () => {
            if !buf.is_empty() {
                out.push(Seg { text: std::mem::take(&mut buf), b, i: it, u, s, code: false });
            }
        };
    }
    while i < n {
        let ch = c[i];
        if ch == '\\' && i + 1 < n && "*_`~<\\[]#>-".contains(c[i + 1]) {
            buf.push(c[i + 1]);
            i += 2;
            continue;
        }
        if ch == '`' {
            if let Some(j) = (i + 1..n).find(|&j| c[j] == '`') {
                flush!();
                out.push(Seg { text: c[i + 1..j].iter().collect(), code: true, ..Default::default() });
                i = j + 1;
                continue;
            }
        }
        if starts(i, "<u>") {
            flush!();
            u = true;
            i += 3;
            continue;
        }
        if starts(i, "</u>") {
            flush!();
            u = false;
            i += 4;
            continue;
        }
        let mark = ["**", "__", "~~", "*", "_"].into_iter().find(|m| starts(i, m));
        if let Some(m) = mark {
            let len = m.len();
            let prev = if i > 0 { c[i - 1] } else { ' ' };
            let nxt = c.get(i + len).copied().unwrap_or(' ');
            let mid_word = m.starts_with('_') && prev.is_alphanumeric() && nxt.is_alphanumeric();
            if !mid_word {
                let (on, opener) = match m { "**" | "__" => (b, ob), "~~" => (s, "~~"), _ => (it, oi) };
                if on && opener == m && !prev.is_whitespace() {
                    flush!();
                    match m { "**" | "__" => b = false, "~~" => s = false, _ => it = false }
                    i += len;
                    continue;
                }
                if !on && !nxt.is_whitespace() {
                    flush!();
                    match m { "**" | "__" => { b = true; ob = m } "~~" => s = true, _ => { it = true; oi = m } }
                    i += len;
                    continue;
                }
            }
        }
        buf.push(ch);
        i += 1;
    }
    flush!();
    out
}

// ------------------------------------------------------------------ dice
const OUTCOMES: [&str; 13] = ["critical success", "critical failure", "strong hit", "weak hit", "partial success",
    "mixed success", "success", "partial", "mixed", "failure", "fail", "miss", "hit"];

fn word_at(h: &[char], i: usize, w: &[char]) -> bool {
    i + w.len() <= h.len() && h[i..i + w.len()] == *w
        && (i == 0 || !h[i - 1].is_alphanumeric())
        && h.get(i + w.len()).map_or(true, |c| !c.is_alphanumeric())
}
fn find_word(h: &[char], w: &str) -> bool {
    let w: Vec<char> = w.chars().collect();
    (0..h.len()).any(|i| word_at(h, i, &w))
}
/// \b\d*d\d+\b
fn has_formula(h: &[char]) -> bool {
    (0..h.len()).any(|i| {
        if h[i] != 'd' || !h.get(i + 1).map_or(false, |c| c.is_ascii_digit()) { return false; }
        let mut s = i;
        while s > 0 && h[s - 1].is_ascii_digit() { s -= 1; }
        let mut e = i + 1;
        while e < h.len() && h[e].is_ascii_digit() { e += 1; }
        (s == 0 || !h[s - 1].is_alphanumeric()) && h.get(e).map_or(true, |c| !c.is_alphanumeric())
    })
}

/// "*Referee: harm capped at 0.*" -> "harm capped at 0." (shown as a small badge, like the dice), else None.
/// Twin: python gmtext.referee.
pub fn referee(line: &str) -> Option<String> {
    let s = line.trim().trim_matches(['*', '_']).trim();
    if !s.to_lowercase().starts_with("referee:") { return None; }
    let r = s.get(8..).unwrap_or("").trim();
    if r.is_empty() { None } else { Some(r.to_string()) }
}

/// (total, OUTCOME) for a roll line, else None. Never returns the formula/modifiers.
pub fn dice(line: &str) -> Option<(String, String)> {
    let low: Vec<char> = line.to_lowercase().chars().collect();
    let lead: String = {
        let t = line.trim_start();
        let t = t.strip_prefix('[').or_else(|| t.strip_prefix('(')).unwrap_or(t).trim_start();
        let t = t.strip_prefix('🎲').map(str::trim_start).unwrap_or(t);
        t.to_lowercase()
    };
    let lead_c: Vec<char> = lead.chars().collect();
    let lead_kw = ["rolls", "roll", "dice", "check"].iter().any(|k| word_at(&lead_c, 0, &k.chars().collect::<Vec<_>>()));
    let framed_emoji = { let t = line.trim_start(); let t = t.strip_prefix('[').or_else(|| t.strip_prefix('(')).unwrap_or(t).trim_start(); t.starts_with('🎲') };
    let formula = has_formula(&low);
    let ls = line.to_lowercase(); // test 1c: the DICE math line a model copied (python gmtext twin)
    let math = ls.contains("2d6") && ls.contains("capability") && ls.contains("situational") && ls.contains("total");
    if !(lead_kw || framed_emoji || math || (formula && (line.contains('=') || line.contains('→')))) {
        return None;
    }
    let outcome = OUTCOMES.iter().find(|o| find_word(&low, o)).map(|o| o.to_uppercase()).unwrap_or_default();
    let framed = { let t = line.trim_start(); t.starts_with('[') || t.starts_with('(') || t.starts_with('🎲') };
    if outcome.is_empty() && !framed && !formula {
        return None; // "Roll call: 3 soldiers" is prose, not a roll
    }
    // number after a marker (=, →, ->, :, roll, rolled, total), else last standalone number not followed by 'd'
    let c: Vec<char> = line.chars().collect();
    let mut found: Option<String> = None;
    let markers = ["rolled", "roll", "total", "->", "=", "→", ":"];
    let mut i = 0;
    while i < c.len() {
        if let Some(m) = markers.iter().find(|m| { let mc: Vec<char> = m.chars().collect(); i + mc.len() <= low.len() && low[i..i + mc.len()] == *mc }) {
            let mut j = i + m.chars().count();
            while j < c.len() && (c[j].is_whitespace() || c[j] == '*') { j += 1; }
            let st = j;
            while j < c.len() && c[j].is_ascii_digit() { j += 1; }
            if j > st { found = Some(c[st..j].iter().collect()); }
            i += m.chars().count();
            continue;
        }
        i += 1;
    }
    if found.is_none() {
        let mut k = 0;
        while k < c.len() {
            if c[k].is_ascii_digit() && (k == 0 || !c[k - 1].is_alphanumeric()) {
                let st = k;
                while k < c.len() && c[k].is_ascii_digit() { k += 1; }
                if c.get(k).map_or(true, |x| !x.is_alphanumeric()) { found = Some(c[st..k].iter().collect()); }
                continue;
            }
            k += 1;
        }
    }
    found.map(|n| (n, outcome))
}

// ------------------------------------------------------------------ styling
fn style(seg: &Seg, t: &Theme, fg: Option<Color>) -> Style {
    if seg.code {
        return Style::default().fg(t.muted).bg(t.panel_hi);
    }
    let mut st = Style::default().fg(fg.unwrap_or(t.text));
    if seg.b { st = st.add_modifier(Modifier::BOLD); }
    if seg.i { st = st.add_modifier(Modifier::ITALIC); }
    if seg.u { st = st.add_modifier(Modifier::UNDERLINED); }
    if seg.s { st = st.add_modifier(Modifier::CROSSED_OUT); }
    st
}

/// SFX run starting at i: [A-Z][A-Z'-]{2,} then (!+ | ?! | …)? — returns end index.
fn sfx_at(c: &[char], i: usize) -> Option<usize> {
    if !c[i].is_ascii_uppercase() || (i > 0 && c[i - 1].is_alphanumeric()) { return None; }
    let mut e = i + 1;
    while e < c.len() && (c[e].is_ascii_uppercase() || c[e] == '\'' || c[e] == '-') { e += 1; }
    if e - i < 3 { return None; }
    if c.get(e) == Some(&'!') { while c.get(e) == Some(&'!') { e += 1; } }
    else if c.get(e) == Some(&'?') && c.get(e + 1) == Some(&'!') { e += 2; }
    else if c.get(e) == Some(&'…') { e += 1; }
    Some(e)
}

/// Segments -> styled spans, with dialogue colouring (quote state carries across segments) and SFX.
fn emit(segs: &[Seg], t: &Theme, quote: &mut bool, base: Option<Color>, out: &mut Vec<Span<'static>>) {
    for seg in segs {
        if seg.code {
            out.push(Span::styled(seg.text.clone(), style(seg, t, None)));
            continue;
        }
        let c: Vec<char> = seg.text.chars().collect();
        let mut run = String::new();
        let push_run = |run: &mut String, out: &mut Vec<Span<'static>>, q: bool| {
            if !run.is_empty() {
                out.push(Span::styled(std::mem::take(run), style(seg, t, if q { Some(t.dialogue) } else { base })));
            }
        };
        let mut i = 0;
        while i < c.len() {
            if let Some(e) = sfx_at(&c, i) {
                if c[e - 1] == '!' || seg.b || seg.i {
                    push_run(&mut run, out, *quote);
                    let mut st = Style::default().fg(t.accent).add_modifier(Modifier::BOLD);
                    if seg.u { st = st.add_modifier(Modifier::UNDERLINED); }
                    out.push(Span::styled(c[i..e].iter().collect::<String>(), st));
                    i = e;
                    continue;
                }
            }
            let ch = c[i];
            if (ch == '“' || ch == '"') && !*quote {
                push_run(&mut run, out, false);
                *quote = true;
                run.push(ch);
            } else if (ch == '”' || ch == '"') && *quote {
                run.push(ch);
                push_run(&mut run, out, true);
                *quote = false;
            } else {
                run.push(ch);
            }
            i += 1;
        }
        push_run(&mut run, out, *quote);
    }
}

// ------------------------------------------------------------------ wrapping
/// Word-wrap styled spans to `width`; continuation lines start with `indent` spaces.
fn wrap(spans: Vec<Span<'static>>, prefix: Vec<Span<'static>>, width: usize, out: &mut Vec<Line<'static>>) {
    let width = width.max(10);
    let indent = prefix.iter().map(|s| s.width()).sum::<usize>();
    let mut line: Vec<Span<'static>> = prefix;
    let mut w = indent;
    // split every span into words + spaces, keeping style
    let mut pieces: Vec<Span<'static>> = Vec::new();
    for sp in spans {
        let mut cur = String::new();
        for ch in sp.content.chars() {
            if ch == ' ' {
                if !cur.is_empty() { pieces.push(Span::styled(std::mem::take(&mut cur), sp.style)); }
                pieces.push(Span::styled(" ", sp.style));
            } else {
                cur.push(ch);
            }
        }
        if !cur.is_empty() { pieces.push(Span::styled(cur, sp.style)); }
    }
    // glue adjacent non-space pieces into words so a style change mid-word doesn't break it
    let mut k = 0;
    while k < pieces.len() {
        let mut j = k;
        let mut ww = 0;
        while j < pieces.len() && pieces[j].content != " " { ww += pieces[j].width(); j += 1; }
        if j == k {
            // a space
            if w > indent && w < width { line.push(pieces[k].clone()); w += 1; }
            k += 1;
            continue;
        }
        if w + ww > width && w > indent {
            while line.last().map_or(false, |s| s.content == " ") { line.pop(); }
            out.push(Line::from(std::mem::take(&mut line)));
            line.push(Span::raw(" ".repeat(indent)));
            w = indent;
        }
        for p in &pieces[k..j] { line.push(p.clone()); }
        w += ww;
        k = j;
    }
    while line.last().map_or(false, |s| s.content == " ") { line.pop(); }
    out.push(Line::from(line));
}

// ------------------------------------------------------------------ blocks
/// The engine's commit receipt ("committed T0004; updated STATE, WORLD…") is bookkeeping, never shown (some
/// models print it anyway). Twin: python gmtext.RECEIPT  ^\W*committed\s+T\d+  (case-insensitive).
pub fn is_receipt(line: &str) -> bool {
    // twin of python gmtext.RECEIPT:
    //   ^\W*(committed\s+T\d+ | turn\s+T?\d+\s+(locked|committed|saved)\b | T\d{3,}\]?\s*[—–-])
    let s = line.trim_start_matches(|c: char| !(c.is_alphanumeric() || c == '_')).to_lowercase();
    let digits = |x: &str| x.chars().take_while(|c| c.is_ascii_digit()).count();
    if let Some(rest) = s.strip_prefix("panel") { // full: comic "Panel 5:" headings (python: panel+digits)
        let r = rest.trim_start();
        let n = digits(r);
        if r.len() < rest.len() && n > 0 && !r[n..].starts_with(|c: char| c.is_alphanumeric() || c == '_') {
            return true;
        }
    }
    if let Some(rest) = s.strip_prefix("committed") {
        let r = rest.trim_start();
        return r.len() < rest.len() && r.starts_with('t') && digits(&r[1..]) > 0;
    }
    if let Some(rest) = s.strip_prefix("turn") {
        let r = rest.trim_start();
        if r.len() == rest.len() { return false; }
        let r = r.strip_prefix('t').unwrap_or(r);
        let n = digits(r);
        if n == 0 { return false; }
        let after = &r[n..];
        let w = after.trim_start();
        if w.len() == after.len() { return false; }
        return ["locked", "committed", "saved"].iter().any(|k| w.strip_prefix(k).is_some_and(|t| !t.starts_with(|c: char| c.is_alphanumeric() || c == '_')));
    }
    if let Some(rest) = s.strip_prefix('t') {
        let n = digits(rest);
        if n < 3 { return false; }
        let after = rest[n..].strip_prefix(']').unwrap_or(&rest[n..]).trim_start();
        return after.starts_with(['—', '–', '-']);
    }
    false
}

/// GM process talk is never story (pack-start leak, test 2026-12-02 B2): a phase name ("Phase P5 —", "P6 re-init"),
/// "Next step:", a campaign file name ("I'll write the fresh STATE.md"), a sheet op ("sk:cloudstep-sword (owned)").
/// Twin: python gmtext.PROCESS (same words, same boundaries).
pub fn is_process(line: &str) -> bool {
    fn is_w(c: char) -> bool { c.is_alphanumeric() || c == '_' }
    fn is_id(c: char) -> bool { is_w(c) || matches!(c, '@' | '\'' | '-' | '\u{2011}') }
    fn is_dash(c: char) -> bool { matches!(c, '-' | '\u{2011}' | '\u{2013}' | '\u{2014}') }
    let raw = line.trim_start_matches(|c: char| !is_w(c));
    let l: Vec<char> = raw.chars().map(|c| c.to_ascii_lowercase()).collect();
    let at = |i: usize, w: &str| w.chars().enumerate().all(|(k, c)| l.get(i + k) == Some(&c));
    let bnd = |i: usize| l.get(i).map_or(true, |&c| !is_w(c));
    let ws = |mut i: usize| {
        while i < l.len() && l[i].is_whitespace() { i += 1; }
        i
    };
    // "p5" at i -> the index after its digits
    let pn = |i: usize| -> Option<usize> {
        if l.get(i) != Some(&'p') { return None; }
        let mut j = i + 1;
        while j < l.len() && l[j].is_ascii_digit() { j += 1; }
        (j > i + 1).then_some(j)
    };
    // phase\s+p\d+\b   |   p\d+\s+re[-‑–—]?init\b   |   next\s+step\s*:   (all at the line's start)
    if at(0, "phase") {
        let i = ws(5);
        if i > 5 && pn(i).is_some_and(|j| bnd(j)) { return true; }
    }
    if let Some(j) = pn(0) {
        let i = ws(j);
        if i > j && at(i, "re") {
            let k = if l.get(i + 2).is_some_and(|&c| is_dash(c)) { i + 3 } else { i + 2 };
            if at(k, "init") && bnd(k + 4) { return true; }
        }
    }
    if at(0, "next") {
        let i = ws(4);
        if i > 4 && at(i, "step") && l.get(ws(i + 4)) == Some(&':') { return true; }
    }
    // \b(STATE|...|COMMANDS)\.md\b
    const FILES: &[&str] = &["state", "knowledge", "relationships", "threads", "character", "former_hero", "world", "npcs",
        "gm_secret", "campaign", "pack", "turns", "journal", "dice", "index", "start-here", "commands"];
    for i in 0..l.len() {
        if at(i, ".md") && bnd(i + 3) {
            let head: String = l[..i].iter().collect();
            if FILES.iter().any(|f| head.ends_with(f) && head[..head.len() - f.len()].chars().last().map_or(true, |c| !is_w(c))) {
                return true;
            }
        }
    }
    // \b(sk|ab|sp|npc|item):[\w@‑'-]+\s*\((owned|available|locked)\b
    for i in 0..l.len() {
        if i > 0 && is_w(l[i - 1]) { continue; }
        let Some(j) = ["sk:", "ab:", "sp:", "npc:", "item:"].iter().find_map(|p| at(i, p).then_some(i + p.len())) else { continue };
        let mut k = j;
        while k < l.len() && is_id(l[k]) { k += 1; }
        if k == j { continue; }
        let m = ws(k);
        if l.get(m) != Some(&'(') { continue; }
        if ["owned", "available", "locked"].iter().any(|w| at(m + 1, w) && bnd(m + 1 + w.len())) { return true; }
    }
    false
}

pub fn render(md: &str, width: usize, t: &Theme) -> Vec<Line<'static>> {
    let mut out: Vec<Line<'static>> = Vec::new();
    let mut fence = false;
    let mut blank = false;
    for raw in md.replace("\r\n", "\n").split('\n') {
        let line = raw.trim_end();
        if line.trim_start().starts_with("```") {
            fence = !fence;
            continue;
        }
        if fence {
            out.push(Line::styled(format!("  {line}"), Style::default().fg(t.muted)));
            continue;
        }
        if is_receipt(line) || is_process(line) {
            continue;
        }
        if line.trim().is_empty() {
            if !blank && !out.is_empty() { out.push(Line::raw("")); }
            blank = true;
            continue;
        }
        blank = false;
        let mut quote = false;
        let trimmed = line.trim_start();
        let lead_ws = &line[..line.len() - trimmed.len()];
        // heading
        let hashes = trimmed.chars().take_while(|&c| c == '#').count();
        if (1..=6).contains(&hashes) && trimmed[hashes..].starts_with(' ') {
            let body = trimmed[hashes..].trim().trim_matches('#').trim();
            let mut spans = Vec::new();
            for seg in inline(body) {
                let mut st = Style::default().fg(t.accent).add_modifier(Modifier::BOLD);
                if seg.i { st = st.add_modifier(Modifier::ITALIC); }
                if seg.u { st = st.add_modifier(Modifier::UNDERLINED); }
                spans.push(Span::styled(if hashes == 1 { seg.text.to_uppercase() } else { seg.text }, st));
            }
            wrap(spans, vec![], width, &mut out);
            if hashes <= 2 { out.push(Line::styled("━".repeat(RULE_W.min(width.max(1))), Style::default().fg(t.accent_dim))); }
            continue;
        }
        // rule: 3+ of the same - * _ (spaces allowed)
        let rc: Vec<char> = trimmed.chars().filter(|c| !c.is_whitespace()).collect();
        if rc.len() >= 3 && "-*_".contains(rc[0]) && rc.iter().all(|&c| c == rc[0]) {
            out.push(Line::styled("─".repeat(RULE_W.min(width.max(1))), Style::default().fg(t.frame)));
            continue;
        }
        if let Some(rf) = referee(line) { // test 1b: the referee's note is a small badge, not a story line
            let sp = vec![Span::styled(" REFEREE ", Style::default().fg(t.bg).bg(t.accent_dim).add_modifier(Modifier::BOLD)),
                          Span::styled(format!(" {rf} "), Style::default().fg(t.muted).bg(t.panel_hi))];
            out.push(Line::from(sp)); // one short line, as the dice badge
            continue;
        }
        if let Some((total, outcome)) = dice(line) {
            let mut sp = vec![Span::styled(" 🎲 ", Style::default().fg(t.bg).bg(t.accent)),
                Span::styled(format!(" {total} "), Style::default().fg(t.accent).bg(t.panel_hi).add_modifier(Modifier::BOLD))];
            if !outcome.is_empty() {
                sp.push(Span::styled(format!(" {outcome} "), Style::default().fg(t.text).bg(t.panel_hi).add_modifier(Modifier::BOLD)));
            }
            out.push(Line::from(sp));
            continue;
        }
        if let Some(body) = trimmed.strip_prefix('>') {
            let mut segs = inline(body.trim_start());
            for s in segs.iter_mut() { s.i = true; }
            let mut spans = Vec::new();
            emit(&segs, t, &mut quote, Some(t.muted), &mut spans);
            wrap(spans, vec![Span::styled("▌ ", Style::default().fg(t.accent_dim))], width, &mut out);
            continue;
        }
        let bullet = ["- ", "* ", "+ "].iter().find(|b| trimmed.starts_with(*b));
        if let Some(b) = bullet {
            let mut spans = Vec::new();
            emit(&inline(&trimmed[b.len()..]), t, &mut quote, None, &mut spans);
            wrap(spans, vec![Span::styled(format!("{lead_ws}• "), Style::default().fg(t.accent))], width, &mut out);
            continue;
        }
        let digits = trimmed.chars().take_while(|c| c.is_ascii_digit()).count();
        if digits > 0 && (trimmed[digits..].starts_with(". ") || trimmed[digits..].starts_with(") ")) {
            let mut spans = Vec::new();
            emit(&inline(&trimmed[digits + 2..]), t, &mut quote, None, &mut spans);
            wrap(spans, vec![Span::styled(format!("{lead_ws}{}. ", &trimmed[..digits]), Style::default().fg(t.accent))], width, &mut out);
            continue;
        }
        let mut spans = Vec::new();
        let mut body = line.to_string();
        if let Some((name, sep, rest)) = speaker(line) {
            // speaker chip: colour block + bold name in the cast tag colour (stage 4)
            let c = crate::ui::hud::name_colour(&name);
            spans.push(Span::styled("██", Style::default().fg(c))); // wrap() drops leading spaces: a solid block reads the same
            spans.push(Span::styled(format!(" {name}"), Style::default().fg(c).add_modifier(Modifier::BOLD)));
            spans.push(Span::styled(format!("{} ", sep.trim_end()), Style::default().fg(t.muted)));
            body = rest;
        }
        emit(&inline(&body), t, &mut quote, None, &mut spans);
        wrap(spans, vec![], width, &mut out);
    }
    while out.last().map_or(false, |l| l.width() == 0) { out.pop(); }
    out
}

/// (name, separator, rest) when the line is dialogue from a named speaker: `**Name**[:] “…”`,
/// `Name: “…”`, `NAME — “…”` (Name = 1–3 capitalised words, ≤ 24 chars; the rest must open with
/// a quote, so `**Status:** wounded` stays plain). Twin of python gmtext.speaker.
pub fn speaker(line: &str) -> Option<(String, String, String)> {
    let l = line.trim();
    let word = |w: &str| { let mut c = w.chars(); c.next().map_or(false, |f| f.is_ascii_uppercase()) && c.all(|c| c.is_alphanumeric() || "_'’.-".contains(c)) };
    let caps = |w: &str| { let mut c = w.chars(); w.chars().count() >= 2 && c.next().map_or(false, |f| f.is_ascii_uppercase()) && c.all(|c| c.is_ascii_uppercase() || "'’.-".contains(c)) };
    let name_ok = |n: &str, f: &dyn Fn(&str) -> bool| { let ws: Vec<&str> = n.split(' ').collect(); (1..=3).contains(&ws.len()) && ws.iter().all(|w| f(w)) && n.chars().count() <= 24 };
    let quoted = |r: &str| r.trim_start_matches(|c: char| c == '*' || c == '_' || c.is_whitespace()).starts_with(['“', '"', '‘', '\'', '«']);
    let ws_len = |s: &str| s.len() - s.trim_start().len();
    let mut cands: Vec<(String, String, String)> = vec![];
    // **Name:?**(:?\s*)rest
    if let Some(r) = l.strip_prefix("**") {
        if let Some(j) = r.find("**") {
            let n = r[..j].strip_suffix(':').unwrap_or(&r[..j]);
            let after = &r[j + 2..];
            let c = after.strip_prefix(':').map_or(0, |_| 1);
            let k = c + ws_len(&after[c..]);
            if name_ok(n, &word) { cands.push((n.into(), after[..k].into(), after[k..].into())); }
        }
    }
    // Name(:\s*)rest
    if let Some(i) = l.find(':') {
        let k = i + 1 + ws_len(&l[i + 1..]);
        if name_ok(&l[..i], &word) { cands.push((l[..i].into(), l[i..k].into(), l[k..].into())); }
    }
    // NAME(\s+[—–]\s*)rest
    if let Some(i) = l.find(['—', '–']) {
        let n = l[..i].trim_end();
        if n.len() < i {
            let d = i + l[i..].chars().next().unwrap().len_utf8();
            let k = d + ws_len(&l[d..]);
            if name_ok(n, &caps) { cands.push((n.into(), l[n.len()..k].into(), l[k..].into())); }
        }
    }
    cands.into_iter().find(|(_, _, r)| quoted(r))
}

/// Strip whole `{{fx:…}}` markers and a half-streamed trailing `{{…` (shown live).
pub fn strip_fx(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut rest = s;
    while let Some(i) = rest.find("{{") {
        out.push_str(&rest[..i]);
        match rest[i..].find("}}") {
            Some(j) if rest[i..i + j].starts_with("{{fx:") => rest = &rest[i + j + 2..],
            Some(_) => { out.push_str("{{"); rest = &rest[i + 2..]; }
            None => { if rest[i..].contains('\n') { out.push_str(&rest[i..]); } return out; }
        }
    }
    out.push_str(rest);
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    fn plain(lines: &[Line]) -> String {
        lines.iter().map(|l| l.spans.iter().map(|s| s.content.as_ref()).collect::<String>()).collect::<Vec<_>>().join("\n")
    }
    fn span<'a>(lines: &'a [Line], text: &str) -> Option<&'a Span<'a>> {
        lines.iter().flat_map(|l| l.spans.iter()).find(|s| s.content == text)
    }
    fn th() -> Theme { Theme::new((0xc8, 0x28, 0x32)) }

    #[test]
    fn receipt_hidden() {   // python gmtext.demo has the same case
        let l = render("Ticks.\n\ncommitted T0004; updated STATE, WORLD; save_revision 4\n*committed T0001*\nHe committed to it.\n\
            (Turn 0002 locked. World state advancing.)\n[T0002] — Ren confronts the footman.\nTurn 3 begins at dusk.", 80, &th());
        assert_eq!(plain(&l), "Ticks.\n\nHe committed to it.\nTurn 3 begins at dusk.");
    }

    #[test]
    fn process_talk_hidden() {   // python gmtext.demo has the same case
        assert!(is_process("Phase P5 — Pack Start (hero synthesis & lock)") && is_process("**Next step:** P6 re-init."));
        assert!(is_process("I'll write the fresh STATE.md now.") && is_process("  • sk:cloudstep-sword (owned) – your signature."));
        assert!(is_process("  • ab:qi-sense@2 (available – prereqs met) – deepen."));
        assert!(!is_process("The phase of the moon is full.") && !is_process("Ren bows to the magistrate."));
        assert!(!is_process("He reads the STATES.mdx scroll.") && !is_process("Sk: a knight sits."));
        let l = render("Phase P5 — Pack Start (hero synthesis & lock)\n**Next step:** P6 re-init.\nI'll write the fresh STATE.md now.\n\
            \x20 • sk:cloudstep-sword (owned) – your signature.\n\x20 • ab:qi-sense@2 (available – prereqs met) – deepen.\n\
            Ren bows to the magistrate.\nThe phase of the moon is full.", 200, &th());
        assert_eq!(plain(&l), "Ren bows to the magistrate.\nThe phase of the moon is full.");
    }

    #[test]
    fn inline_markup_never_raw() {
        let t = th();
        let l = render("The rain **hammers** the roof and *she* <u>swears</u> an oath.", 200, &t);
        let p = plain(&l);
        assert!(!p.contains('*') && !p.contains("<u>"), "{p}");
        assert!(span(&l, "hammers").unwrap().style.add_modifier.contains(Modifier::BOLD));
        assert!(span(&l, "she").unwrap().style.add_modifier.contains(Modifier::ITALIC));
        assert!(span(&l, "swears").unwrap().style.add_modifier.contains(Modifier::UNDERLINED));
        // streaming: half-written bold already bold
        let l = render("He draws his **blad", 200, &t);
        assert_eq!(plain(&l), "He draws his blad");
        assert!(span(&l, "blad").unwrap().style.add_modifier.contains(Modifier::BOLD));
        assert_eq!(plain(&render("5 * 3 = 15 and file_name", 200, &t)), "5 * 3 = 15 and file_name");
    }

    #[test]
    fn dialogue_sfx_blocks() {
        let t = th();
        let l = render("“Run!” she shouts. BOOM! The wall caves in. *CRACK*", 200, &t);
        assert_eq!(span(&l, "“Run!”").unwrap().style.fg, Some(t.dialogue));
        assert_eq!(span(&l, "BOOM!").unwrap().style.fg, Some(t.accent));
        assert_eq!(span(&l, "CRACK").unwrap().style.fg, Some(t.accent));
        assert_ne!(span(&l, "The").map(|s| s.style.fg), Some(Some(t.accent)));
        let p = plain(&render("## The Sunken Archive\n- a lantern\n1. first\n> an old voice\n---\nend", 200, &t));
        assert!(p.contains(&format!("The Sunken Archive\n{}", "━".repeat(RULE_W))), "{p}");
        assert!(p.contains("• a lantern") && p.contains("1. first") && p.contains("▌ an old voice") && p.contains(&"─".repeat(RULE_W)));
        assert_eq!(plain(&render("a\n\n\n\nb\nc", 200, &t)), "a\n\nb\nc");
    }

    #[test]
    fn dice_result_only() {
        assert_eq!(dice("[roll 9 — success]"), Some(("9".into(), "SUCCESS".into())));
        assert_eq!(dice("Roll: 2d6+1 = 9 → partial success"), Some(("9".into(), "PARTIAL SUCCESS".into())));
        assert_eq!(dice("She smiles."), None);
        assert_eq!(dice("He has 2 swords."), None);
        assert_eq!(dice("Roll call: 3 soldiers stand."), None);
        assert_eq!(dice("Check the door twice."), None);
        let p = plain(&render("[roll 2d6+1 = 11 — critical success]", 200, &th()));
        assert!(!p.contains("2d6") && p.contains("11") && p.contains("CRITICAL SUCCESS"), "{p}");
        // test 1c: the DICE math line a model copied shows as the badge only
        let p = plain(&render("@protagonist: sneak — 2d6 4+1, capability 6, situational +1, total 12 vs T11, margin +1, full success.", 200, &th()));
        assert!(!p.contains("capability") && p.contains("12") && p.contains("SUCCESS"), "{p}");
        let p = plain(&render("[roll 10 — partial success] @protagonist: haggle — 2d6 1+5, capability 3, situational +1, total 10 vs npc:fat-bao 11 (2d6 3+2, capability 4, situational +2), margin -1, partial success.", 200, &th()));
        assert!(!p.contains("capability") && p.contains(" 10 ") && p.contains("PARTIAL SUCCESS"), "{p}");
        // the referee's note: a badge, not an italic story line (python gmtext twin)
        assert_eq!((referee("*Referee: harm capped at 0.*").as_deref(), referee("The referee: nods.")), (Some("harm capped at 0."), None));
        assert_eq!(plain(&render("*Referee: fatigue +1.*", 200, &th())).trim_end(), " REFEREE  fatigue +1.");
    }

    #[test]
    fn wraps_with_style_and_indent() {
        let t = th();
        let l = render("- alpha **beta** gamma delta epsilon zeta eta theta", 20, &t);
        assert!(l.len() > 1 && l.iter().all(|x| x.width() <= 20), "{:?}", plain(&l));
        assert!(plain(&l).lines().nth(1).unwrap().starts_with("  "));
        assert!(span(&l, "beta").unwrap().style.add_modifier.contains(Modifier::BOLD));
    }

    #[test]
    fn speaker_chips() {
        let s = speaker("**Hale:** “You were at the docks.”").unwrap();
        assert_eq!((s.0.as_str(), s.2.as_str()), ("Hale", "“You were at the docks.”"));
        assert_eq!(speaker("Doyle: \"Lots of people were.\"").unwrap().0, "Doyle");
        assert_eq!(speaker("HALE — “Smoke.”").unwrap(), ("HALE".into(), " — ".into(), "“Smoke.”".into()));
        assert!(speaker("**Status:** wounded").is_none() && speaker("Note: the door is locked.").is_none());
        assert_eq!(crate::ui::hud::name_colour("Hale"), crate::ui::hud::name_colour("HALE —"));
        let lines = render("Hale: “Smoke.”", 60, &th());
        let p = plain(&lines);
        assert!(p.starts_with("██ Hale: “Smoke.”"), "{p:?}");
        assert_eq!((lines[0].spans[0].content.as_ref(), lines[0].spans[0].style.fg), ("██", Some(crate::ui::hud::name_colour("Hale"))));
    }

    #[test]
    fn fx_markers_hidden_live() {
        assert_eq!(strip_fx("Boom {{fx:fire/burst}} done"), "Boom  done");
        assert_eq!(strip_fx("The end.\n{{fx:fi"), "The end.\n");
    }
}
