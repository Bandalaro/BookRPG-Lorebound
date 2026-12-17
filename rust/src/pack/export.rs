//! Story export: a campaign's turn log -> one self-contained HTML book.
//! Spec: docs/features/story-export.md. Twin of python/rpgtui/pack/export.py and
//! skills/rpg-engine/engine/lib/export.mjs; all three must emit byte-identical HTML.
use std::collections::{BTreeMap, HashSet};
use std::path::{Path, PathBuf};

const SKIP: [&str; 5] = ["envelope", "resolution", "committed deltas", "close", "rejected requests"];
const SILENT: [&str; 1] = ["scene"];
const DASHES: &str = " \t—–-:";

const PX: &str = r#"<svg class="px" viewBox="0 0 11 7" width="33" height="21" shape-rendering="crispEdges" fill="currentColor" aria-hidden="true"><rect x="5" y="0" width="1" height="1"/><rect x="4" y="1" width="3" height="1"/><rect x="0" y="2" width="1" height="1"/><rect x="3" y="2" width="5" height="1"/><rect x="10" y="2" width="1" height="1"/><rect x="0" y="3" width="11" height="1"/><rect x="0" y="4" width="1" height="1"/><rect x="3" y="4" width="5" height="1"/><rect x="10" y="4" width="1" height="1"/><rect x="4" y="5" width="3" height="1"/><rect x="5" y="6" width="1" height="1"/></svg>"#;

const CSS: &str = r#":root{--desk:#3a2a1d;--bg:#f6eedb;--ink:#2b2118;--mute:#7a6a55;--acc:#8a3b12;--say:#1f4e79;--rule:#cdb98f}
@media (prefers-color-scheme:dark){:root{--desk:#0b0907;--bg:#1d1913;--ink:#e6dac2;--mute:#9a8b74;--acc:#e0a050;--say:#8cc4ff;--rule:#4a3e30}}
*{box-sizing:border-box}
body{margin:0;padding:3rem 1rem 5rem;background:var(--desk);color:var(--ink);font:19px/1.65 'EB Garamond',Garamond,'Palatino Linotype','Book Antiqua',Palatino,Georgia,serif}
main{max-width:40rem;margin:0 auto;padding:5rem 4rem 5rem 4.75rem;background:var(--bg);border-radius:2px 6px 6px 2px;box-shadow:inset 22px 0 28px -20px rgba(0,0,0,.45),3px 3px 0 -1px var(--bg),3px 3px 0 0 var(--rule),6px 6px 0 -1px var(--bg),6px 6px 0 0 var(--rule),0 24px 48px rgba(0,0,0,.5)}
h1,h2,h3,h4,h5{font-weight:normal;font-variant:small-caps;text-align:center}
.px{display:block;margin:0 auto 1rem;color:var(--acc);image-rendering:pixelated}
main>.px:first-child{margin-top:3rem}
h1{font-size:2.6rem;line-height:1.15;letter-spacing:.08em;margin:0 0 .5rem;color:var(--acc)}
.sub{text-align:center;font-style:italic;color:var(--mute);margin:0 0 6rem}
nav{margin:0 0 4rem}nav::before{content:"Contents";display:block;text-align:center;font-variant:small-caps;letter-spacing:.15em;font-size:1.3rem;color:var(--acc);margin-bottom:1.25rem}
nav ol{list-style:none;margin:0;padding:0}nav li{display:flex;align-items:baseline;gap:.5rem;margin:.35rem 0}
nav li::after{content:"";flex:1;order:1;border-bottom:1px dotted var(--mute)}nav span{order:2;color:var(--mute);font-size:.85em;font-style:italic}
nav a{color:var(--ink);text-decoration:none;font-variant:small-caps;letter-spacing:.05em}nav a:hover{color:var(--acc)}
.book{margin-top:5rem;padding-top:4rem;border-top:1px solid var(--rule)}
h2{font-size:2rem;letter-spacing:.12em;color:var(--acc);margin:0}
.range{text-align:center;font-style:italic;color:var(--mute);margin:.25rem 0 3rem}.range::after{content:"❧";display:block;font-style:normal;font-size:1.6rem;color:var(--acc);margin-top:.5rem}
article{margin:3rem 0}article+article::before{content:"⁂";display:block;text-align:center;color:var(--mute);margin-bottom:2.5rem}
h3{font-size:1.25rem;letter-spacing:.06em;margin:0 0 1.25rem}.tn{display:block;font-size:.7rem;letter-spacing:.25em;color:var(--mute);margin-bottom:.2rem}
h4{font-size:1.05rem;letter-spacing:.06em;margin:1.75rem 0 .5rem}h5{font-size:.95rem;margin:1.25rem 0 .5rem}
p{margin:0;text-align:justify;hyphens:auto}p+p{text-indent:1.5em}
.you{font-style:italic;color:var(--mute);text-align:center;margin:0 2rem 1.5rem}.you+p{text-indent:0}
h3+p:not(.you)::first-letter,.you+p::first-letter{float:left;font-size:3.3em;line-height:.85;padding:.06em .08em 0 0;color:var(--acc)}
.say{color:var(--say)}blockquote{margin:1rem 2rem;font-style:italic;color:var(--mute)}blockquote p{text-indent:0}
ul{margin:.75rem 0 .75rem 1.5rem;padding:0}
hr{border:0;margin:1.75rem 0;text-align:center;overflow:visible}hr::after{content:"*  *  *";color:var(--mute);letter-spacing:.6em}
code{font-size:.85em}
@media (max-width:640px){body{padding:0;font-size:17px}main{padding:2.5rem 1.25rem 3rem;border-radius:0;box-shadow:none}}
@page{margin:2.2cm 2cm}
@media print{.bar{display:none}body{background:none;padding:0}main{max-width:none;padding:0;box-shadow:none}.book{break-before:page;border:0;margin:0}h3{break-after:avoid}}
@media screen{html.paged,html.paged body{height:100%;overflow:hidden}
.paged body{padding:1.5rem 1rem 4.5rem;display:flex;justify-content:center}
.spread{width:min(72rem,100%);height:100%;padding:3.25rem 3.5rem;overflow:hidden;border-radius:4px;background:linear-gradient(90deg,transparent 45%,rgba(0,0,0,.08) 49.3%,rgba(0,0,0,.2) 50%,rgba(0,0,0,.08) 50.7%,transparent 55%),var(--bg);box-shadow:3px 3px 0 -1px var(--bg),3px 3px 0 0 var(--rule),-3px 3px 0 -1px var(--bg),-3px 3px 0 0 var(--rule),6px 6px 0 -1px var(--bg),6px 6px 0 0 var(--rule),-6px 6px 0 -1px var(--bg),-6px 6px 0 0 var(--rule),0 24px 48px rgba(0,0,0,.5)}
.paged main{max-width:none;height:100%;margin:0;padding:0;background:none;border-radius:0;box-shadow:none;columns:2;column-gap:7rem;column-fill:auto;transition:transform .45s ease}
.paged main>.px:first-child{margin-top:22vh}.paged .sub{margin:0}.paged nav{break-before:column;margin:0;padding-top:3rem}
.paged .book{break-before:column;margin:0;padding-top:3rem;border:0}
.bar{position:fixed;left:0;right:0;bottom:1rem;display:flex;justify-content:center;align-items:center;gap:1.25rem;color:#d9c9a8;font-style:italic;font-size:.9rem}
.bar button{width:2.2rem;height:2.2rem;border:1px solid currentColor;border-radius:50%;background:none;color:inherit;font:inherit;font-size:1.3rem;line-height:1;cursor:pointer}
@media (max-width:760px){.paged body{padding:0 0 4rem}.spread{padding:1.75rem 1.4rem;border-radius:0;box-shadow:none;background:var(--bg)}.paged main{columns:1;column-gap:2.8rem}}}"#;

/// The dice ledger page's styles: joins the style block only when the campaign has a ledger. Twin: python
/// export.LEDGER_CSS (byte for byte).
const LEDGER_CSS: &str = ".dice-ledger{margin-top:5rem;padding-top:4rem;border-top:1px solid var(--rule)}.paged .dice-ledger{break-before:column;margin:0;padding-top:3rem;border:0}\n.dice-ledger table{width:100%;border-collapse:collapse;font-size:.75rem;margin:1.25rem 0}.dice-ledger th,.dice-ledger td{border-bottom:1px solid var(--rule);padding:.2rem .35rem;text-align:left;vertical-align:top}\n.dice-ledger th{font-variant:small-caps;letter-spacing:.05em;color:var(--mute)}.dice-ledger td code{font-size:.65rem;word-break:break-all}.dice-ledger p+p{text-indent:0}\n.verify{font-style:italic;margin:.75rem 0}.verify.ok{color:#2f6b3a}.verify.bad{color:#9b1c1c}";

const JS: &str = r#"(function(){
var d=document,m=d.querySelector('main');if(!m)return;
d.documentElement.classList.add('paged');
var f=d.createElement('div');f.className='spread';m.parentNode.insertBefore(f,m);f.appendChild(m);
var bar=d.createElement('div');bar.className='bar';
bar.innerHTML='<button data-d="-1" aria-label="Previous page">‹</button><span></span><button data-d="1" aria-label="Next page">›</button>';
d.body.appendChild(bar);
var lab=bar.querySelector('span'),key='lb-page:'+d.title,cur=0,n=1,step=1,per=2,wt=0,tx=null;
function measure(){var s=getComputedStyle(m),g=parseFloat(s.columnGap)||0;step=m.clientWidth+g;per=s.columnCount==='1'?1:2;
var r=m.lastElementChild.getBoundingClientRect().right-m.getBoundingClientRect().left;n=Math.max(1,Math.ceil((r+g)/step));}
function go(i){cur=Math.max(0,Math.min(n-1,i));m.style.transform='translateX('+(-cur*step)+'px)';
var a=cur*per+1;lab.textContent=(per>1?a+'–'+(a+1):a)+' / '+n*per;try{localStorage.setItem(key,cur);}catch(x){}}
function at(el){return Math.floor((el.getBoundingClientRect().left-m.getBoundingClientRect().left+1)/step);}
function start(){f.scrollLeft=0;measure();var t=location.hash&&d.getElementById(location.hash.slice(1)),p=0;
try{p=+localStorage.getItem(key)||0;}catch(x){}m.style.transition='none';go(t?at(t):p);m.offsetWidth;m.style.transition='';}
bar.onclick=function(e){var b=e.target.closest('button');if(b)go(cur+ +b.dataset.d);};
d.addEventListener('keydown',function(e){var k=e.key;
if(k==='ArrowRight'||k==='PageDown'||k===' ')go(cur+1);else if(k==='ArrowLeft'||k==='PageUp')go(cur-1);
else if(k==='Home')go(0);else if(k==='End')go(n-1);else return;e.preventDefault();});
f.addEventListener('click',function(e){var a=e.target.closest("a[href^='#']");
if(a){var t=d.getElementById(a.getAttribute('href').slice(1));if(t){e.preventDefault();go(at(t));}return;}
var sel=window.getSelection();if(sel&&!sel.isCollapsed)return;
var b=f.getBoundingClientRect();go(cur+(e.clientX<b.left+b.width/2?-1:1));});
f.addEventListener('wheel',function(e){e.preventDefault();var now=Date.now();if(now-wt<450||Math.abs(e.deltaY)<4)return;wt=now;go(cur+(e.deltaY>0?1:-1));},{passive:false});
f.addEventListener('touchstart',function(e){tx=e.touches[0].clientX;},{passive:true});
f.addEventListener('touchend',function(e){if(tx===null)return;var dx=e.changedTouches[0].clientX-tx;tx=null;if(Math.abs(dx)>40)go(cur+(dx<0?1:-1));});
f.addEventListener('scroll',function(){var x=f.scrollLeft;if(x){f.scrollLeft=0;go(cur+Math.round(x/step));}});
addEventListener('resize',function(){var p=cur/n;measure();go(Math.round(p*n));});
start();if(d.fonts)d.fonts.ready.then(start);
})();"#;

pub fn esc(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

fn toggle(stack: &mut Vec<&'static str>, out: &mut String, tag: &'static str) {
    if let Some(i) = stack.iter().position(|t| *t == tag) {
        stack.remove(i);
        out.push_str(&format!("</{tag}>"));
    } else {
        stack.push(tag);
        out.push_str(&format!("<{tag}>"));
    }
}

/// Bold/italic/code/<u> + dialogue spans. Toggle tags on a stack; close leftovers.
pub fn inline(s: &str) -> String {
    let mut out = String::new();
    let mut stack: Vec<&'static str> = Vec::new();
    let mut i = 0;
    while i < s.len() {
        let r = &s[i..];
        if r.starts_with("<u>") { out.push_str("<u>"); i += 3; continue; }
        if r.starts_with("</u>") { out.push_str("</u>"); i += 4; continue; }
        if r.starts_with("**") { toggle(&mut stack, &mut out, "strong"); i += 2; continue; }
        let c = r.chars().next().unwrap();
        let say = stack.contains(&"say");
        if c == '*' {
            toggle(&mut stack, &mut out, "em");
        } else if c == '`' {
            toggle(&mut stack, &mut out, "code");
        } else if (c == '“' || c == '"') && !say {
            stack.push("say");
            out.push_str("<span class=\"say\">");
            out.push(c);
        } else if (c == '”' || c == '"') && say {
            stack.retain(|t| *t != "say");
            out.push(c);
            out.push_str("</span>");
        } else {
            out.push_str(&esc(&c.to_string()));
        }
        i += c.len_utf8();
    }
    for tag in stack.iter().rev() {
        if *tag == "say" { out.push_str("</span>") } else { out.push_str(&format!("</{tag}>")) }
    }
    out
}

/// "T0160 — Title" -> "Title" (word "T" + digits) / "CAMPAIGN — X" -> "X".
fn strip_lead(t: &str, word: &str) -> String {
    let rest = if word == "T" {
        let b = t.as_bytes();
        if b.len() > 1 && b[0] == b'T' && b[1].is_ascii_digit() {
            t[1..].trim_start_matches(|c: char| c.is_ascii_digit())
        } else {
            return t.to_string();
        }
    } else {
        t.strip_prefix(word).unwrap_or(t)
    };
    rest.trim_start_matches(|c| DASHES.contains(c)).to_string()
}

fn read(p: &Path) -> String {
    let s = String::from_utf8_lossy(&crate::core::store::read(p).unwrap_or_default()).into_owned();
    s.trim_start_matches('\u{feff}').replace("\r\n", "\n")
}

fn h1(text: &str) -> String {
    text.split('\n').find_map(|l| l.strip_prefix("# ")).map(|s| s.trim().to_string()).unwrap_or_default()
}

struct Body { out: Vec<String>, para: Vec<String>, kind: char, prose: bool }

impl Body {
    fn flush(&mut self) {
        if self.para.is_empty() { return; }
        self.prose = true;
        let joined = inline(&self.para.join(" "));
        self.out.push(match self.kind {
            'p' => format!("<p>{joined}</p>"),
            'q' => format!("<blockquote><p>{joined}</p></blockquote>"),
            _ => format!("<ul>{}</ul>", self.para.iter().map(|x| format!("<li>{}</li>", inline(x))).collect::<String>()),
        });
        self.para.clear();
    }
}

/// One turn file -> "<article>…" or "" when it holds no prose.
pub fn render_turn(text: &str, n: u32) -> String {
    let mut title = strip_lead(&h1(text), "T");
    if title.is_empty() { title = format!("Turn {n}"); }
    let mut you = String::new();
    let mut b = Body { out: vec![], para: vec![], kind: 'p', prose: false };
    let mut skip = false;
    for line in text.split('\n') {
        let t = line.trim();
        if t.starts_with('|') {
            let cells: Vec<&str> = t.split('|').map(str::trim).collect();
            if you.is_empty() && cells.len() > 2 && cells[1] == "player_input" {
                you = cells[2].trim_matches(|c| c == '"' || c == '“' || c == '”').trim().to_string();
            }
            b.flush();
            continue;
        }
        if t.starts_with("## ") || t == "##" {
            b.flush();
            let name = t[2..].trim();
            let low = name.to_lowercase();
            skip = SKIP.contains(&low.as_str());
            if !skip && !SILENT.contains(&low.as_str()) { b.out.push(format!("<h4>{}</h4>", inline(name))); }
            continue;
        }
        if skip { continue; }
        if t.starts_with('#') {
            b.flush();
            if !t.starts_with("# ") && t != "#" {
                b.out.push(format!("<h5>{}</h5>", inline(t.trim_start_matches('#').trim())));
            }
            continue;
        }
        if t.is_empty() { b.flush(); continue; }
        if t == "---" || t == "***" || t == "___" { b.flush(); b.out.push("<hr>".into()); continue; }
        let (k, body) = if let Some(r) = t.strip_prefix('>') {
            ('q', r.trim())
        } else if t.starts_with("- ") || t.starts_with("* ") {
            ('l', t[2..].trim())
        } else {
            ('p', t)
        };
        if !b.para.is_empty() && k != b.kind { b.flush(); }
        b.kind = k;
        b.para.push(body.to_string());
    }
    b.flush();
    if !b.prose { return String::new(); }
    let mut head = format!("<article id=\"t{n:04}\">\n<h3><span class=\"tn\">T{n:04}</span>{}</h3>\n", esc(&title));
    if !you.is_empty() { head += &format!("<p class=\"you\">› {}</p>\n", esc(&you)); }
    head + &b.out.join("\n") + "\n</article>\n"
}

fn turn_no(p: &Path) -> Option<u32> {
    let name = p.file_name()?.to_str()?;
    let stem = name.strip_suffix(".md")?;
    let stem = stem.strip_prefix('T').unwrap_or(stem); // older saves: TNNNN.md
    if stem.is_empty() || !stem.bytes().all(|c| c.is_ascii_digit()) { return None; }
    stem.parse().ok()
}

/// [(book, turn, path)] sorted; archived book-NN/ folders first, loose turns = last book + 1.
fn turns(game: &Path) -> Vec<(u32, u32, PathBuf)> {
    let mut found = vec![];
    let mut loose = vec![];
    let base = game.join("TURNS");
    for (name, is_dir) in crate::core::store::list(&base) {
        let p = base.join(&name);
        let num = name.strip_prefix("book-").filter(|d| !d.is_empty() && d.bytes().all(|c| c.is_ascii_digit()));
        if let (true, Some(d)) = (is_dir, num) {
            let bk: u32 = d.parse().unwrap_or(0);
            for f in crate::core::store::list_paths(&p) {
                if let Some(n) = turn_no(&f) { found.push((bk, n, f)); }
            }
        } else if let Some(n) = turn_no(&p) {
            loose.push((n, p));
        }
    }
    let last = found.iter().map(|x| x.0).max().unwrap_or(0) + 1;
    found.extend(loose.into_iter().map(|(n, p)| (last, n, p)));
    found.sort_by(|a, b| (a.0, a.1, a.2.file_name()).cmp(&(b.0, b.1, b.2.file_name()))); // NNNN.md beats TNNNN.md
    let mut seen = HashSet::new();
    found.retain(|x| seen.insert(x.1));
    found
}

/// lpc-everywhere.md bug 6: the latest turn's prose as markdown for the STORY pane on Load (the resume turn streams
/// later), "" when the save has no turn with prose. Header tables and bookkeeping sections are dropped; a long scene
/// keeps its last `limit` characters (cut at a paragraph). Twin: python export.last_scene.
pub fn last_scene(game: &Path, limit: usize) -> String {
    for (_, n, f) in turns(game).into_iter().rev() {
        let text = read(&f);
        let title = strip_lead(&h1(&text), "T");
        let (mut skip, mut out) = (false, vec![]);
        for line in text.split('\n') {
            let t = line.trim();
            if t.starts_with('|') || t.starts_with("# ") || t == "#" { continue; }
            if t.starts_with("## ") || t == "##" {
                let name = t[2..].trim();
                let low = name.to_lowercase();
                skip = SKIP.contains(&low.as_str());
                if !skip && !SILENT.contains(&low.as_str()) { out.push(format!("**{name}**")); }
                continue;
            }
            if !skip { out.push(line.trim_end().to_string()); }
        }
        let mut body = out.join("\n").trim().to_string();
        if body.is_empty() { continue; }
        let nc = body.chars().count();
        if nc > limit {
            let from = body.char_indices().nth(nc - limit).map_or(0, |(i, _)| i);
            let cut = body[from..].find("\n\n").map_or(from, |j| from + j + 2);
            body = format!("…\n\n{}", &body[cut..]);
        }
        let sep = if title.is_empty() { String::new() } else { format!(" · {title}") };
        return format!("*Last time — T{n:04}{sep}*\n\n{body}");
    }
    String::new()
}

/// educational-genre.md: LEARNING.md (the classroom skills report) as (TOC <li>, <section>), drawn like a turn;
/// ("", "") when the campaign has none, so every other book stays byte-identical. Twin: python export.learning.
pub fn learning(game: &Path) -> (String, String) {
    let f = game.join("LEARNING.md");
    let art = if crate::core::store::is_file(&f) { render_turn(&read(&f), 0) } else { String::new() };
    if art.is_empty() { return (String::new(), String::new()); }
    let art = art.replacen("<article id=\"t0000\">\n<h3><span class=\"tn\">T0000</span>", "<article>\n<h3>", 1);
    ("<li><a href=\"#learning\">Learning Log</a> <span>skills report</span></li>".into(),
     format!("<section class=\"book\" id=\"learning\">\n{PX}<h2>Learning Log</h2>\n{art}</section>\n"))
}

/// `extra` = (TOC <li>, <section>) added after the books (knows::book_html: the NPC diaries); ("", "") = none. The dice
/// ledger page (if the campaign has one) comes last, and only then LEDGER_CSS joins the style. No extra and no ledger =
/// the Node skill's book, byte for byte. Twin: python export.render.
pub fn render(game: &Path, extra: (&str, &str)) -> String {
    let camp = game.join("CAMPAIGN.md");
    let mut name = if crate::core::store::is_file(&camp) { strip_lead(&h1(&read(&camp)), "CAMPAIGN") } else { String::new() };
    if name.is_empty() { name = game.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default(); }
    let mut books: BTreeMap<u32, Vec<(u32, String)>> = BTreeMap::new();
    for (bk, n, f) in turns(game) {
        let html = render_turn(&read(&f), n);
        if !html.is_empty() { books.entry(bk).or_default().push((n, html)); }
    }
    let (mut nav, mut body) = (vec![], String::new());
    for (bk, sc) in &books {
        let rng = format!("T{}–T{}", sc[0].0, sc[sc.len() - 1].0);
        nav.push(format!("<li><a href=\"#book-{bk}\">Book {bk}</a> <span>{rng} · {} scenes</span></li>", sc.len()));
        body += &format!("<section class=\"book\" id=\"book-{bk}\">\n{PX}<h2>Book {bk}</h2>\n<p class=\"range\">{rng}</p>\n");
        for (_, h) in sc { body += h; }
        body += "</section>\n";
    }
    let total: usize = books.values().map(Vec::len).sum();
    let name = esc(&name);
    if !extra.0.is_empty() { nav.push(extra.0.to_string()); }
    body += extra.1;
    let learn = learning(game);
    if !learn.0.is_empty() { nav.push(learn.0); }
    body += &learn.1;
    let ledger = crate::games::diceledger::book_section(game, crate::games::diceledger::seed_of(game));
    body += &ledger;
    let css = if ledger.is_empty() { CSS.to_string() } else { format!("{CSS}\n{LEDGER_CSS}") };
    format!(
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n\
<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n\
<title>{name}</title>\n<style>\n{css}\n</style>\n</head>\n<body>\n<main>\n\
{PX}<h1>{name}</h1>\n<p class=\"sub\">{} books · {total} scenes</p>\n<nav><ol>\n{}\n</ol></nav>\n{body}</main>\n<script>\n{JS}\n</script>\n</body>\n</html>\n",
        books.len(),
        nav.join("\n")
    )
}

/// Write <games root>/exports/<slug>.html and return its path (extra: see render).
pub fn export_story(game: &Path, extra: (&str, &str)) -> std::io::Result<PathBuf> {
    let slug = game.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_else(|| "story".into());
    let dir = game.parent().unwrap_or(Path::new(".")).join("exports");
    std::fs::create_dir_all(&dir)?;
    let out = dir.join(format!("{slug}.html"));
    std::fs::write(&out, render(game, extra))?;
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn export_spec() {
        assert_eq!(inline("He said “hi” **now** *ok* & <b>"),
            "He said <span class=\"say\">“hi”</span> <strong>now</strong> <em>ok</em> &amp; &lt;b&gt;");
        assert_eq!(inline("**open"), "<strong>open</strong>");
        assert_eq!(strip_lead("T0160 — The Person", "T"), "The Person");
        assert_eq!(strip_lead("CAMPAIGN — X", "CAMPAIGN"), "X");
        let t = "# T0007 — Door\n\n| field | value |\n|---|---|\n| player_input | \"come in\" |\n\n## Scene\nShe waits.\nStill.\n\n> note\n\n- a\n- b\n\n## Committed deltas\n| x | y |\nhidden\n";
        let a = render_turn(t, 7);
        assert!(a.contains("<span class=\"tn\">T0007</span>Door") && a.contains("› come in"));
        assert!(a.contains("<p>She waits. Still.</p>") && a.contains("<blockquote><p>note</p></blockquote>"));
        assert!(a.contains("<ul><li>a</li><li>b</li></ul>") && !a.contains("hidden") && !a.contains("Scene"));
        assert_eq!(render_turn("# T0001\n\n## Envelope\n| player_input | \"x\" |\n", 1), "");
    }

    /// Parity hook: LB_EXPORT=<game_dir> LB_EXPORT_OUT=<file> cargo test export_dump
    #[test]
    fn export_extras() {
        // extra (diaries) + the dice ledger page: none = the plain book; LEDGER_CSS = python export.LEDGER_CSS
        assert!(include_str!("../../../python/rpgtui/pack/export.py").replace("\r\n", "\n").contains(LEDGER_CSS));
        let d = std::env::temp_dir().join(format!("lb-export-extras-{}", std::process::id()));
        let g = d.join("camp");
        std::fs::create_dir_all(g.join("TURNS")).unwrap();
        std::fs::write(g.join("TURNS").join("0001.md"), "# T0001 — A\n\n## Scene\nHi.\n").unwrap();
        let plain = render(&g, ("", ""));
        assert!(!plain.contains("dice-ledger") && !plain.contains(LEDGER_CSS));
        let x = render(&g, ("<li>D</li>", "<section>S</section>\n"));
        assert!(x.contains("<li>D</li>\n</ol></nav>") && x.ends_with(&format!("<section>S</section>\n</main>\n<script>\n{JS}\n</script>\n</body>\n</html>\n")));
        // educational-genre.md: the classroom learning log is a page of the book (python export selftest twin)
        std::fs::write(g.join("LEARNING.md"), "# LEARNING — Test\n\n## Chapter 1 — The Bridge\n- Problem: no boat\n").unwrap();
        let lx = render(&g, ("", ""));
        assert!(lx.contains("<a href=\"#learning\">Learning Log</a>") && lx.contains("<section class=\"book\" id=\"learning\">"));
        assert!(lx.contains("<h4>Chapter 1 — The Bridge</h4>") && lx.contains("<li>Problem: no boat</li>") && !lx.contains("T0000"));
        std::fs::remove_file(g.join("LEARNING.md")).unwrap();
        assert_eq!(render(&g, ("", "")), plain);
        crate::games::diceledger::start(&g, 7).unwrap();
        let y = render(&g, ("", ""));
        assert!(y.contains(LEDGER_CSS) && y.contains("<section class=\"dice-ledger\">") && y.find("dice-ledger\">") < y.find("</main>"));
        std::fs::write(g.join("TURNS").join("0002.md"), "# T0002 — B\n\n| field | value |\n|---|---|\n\n## Scene\nThe door.\n\n## Committed deltas\nhp -1\n").unwrap();
        assert_eq!(last_scene(&g, 4000), "*Last time — T0002 · B*\n\nThe door."); // python export selftest twin
        assert_eq!(last_scene(&g, 4), "*Last time — T0002 · B*\n\n…\n\noor.");
        crate::core::store::close_under(&d);
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn export_dump() {
        if let (Ok(g), Ok(o)) = (std::env::var("LB_EXPORT"), std::env::var("LB_EXPORT_OUT")) {
            std::fs::write(o, render(Path::new(&g), ("", ""))).unwrap();
        }
    }
}
