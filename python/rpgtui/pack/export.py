"""Story export: a campaign's turn log -> one self-contained HTML book.

Spec: docs/features/story-export.md. Twins: rust/src/pack/export.rs and
skills/rpg-engine/engine/lib/export.mjs -- all three must emit byte-identical HTML
(no timestamps, no locale), so change the spec, then all three.

Run `python -m rpgtui.pack.export <game_dir>` to export, or with no args for the self-check.
"""
from __future__ import annotations

from pathlib import Path
from ..core.store import P

SKIP = {"envelope", "resolution", "committed deltas", "close", "rejected requests"}  # bookkeeping sections
SILENT = {"scene"}  # kept, but the generic heading itself is not shown
DASHES = " \t—–-:"

PX = ('<svg class="px" viewBox="0 0 11 7" width="33" height="21" shape-rendering="crispEdges" '
      'fill="currentColor" aria-hidden="true"><rect x="5" y="0" width="1" height="1"/>'
      '<rect x="4" y="1" width="3" height="1"/><rect x="0" y="2" width="1" height="1"/>'
      '<rect x="3" y="2" width="5" height="1"/><rect x="10" y="2" width="1" height="1"/>'
      '<rect x="0" y="3" width="11" height="1"/><rect x="0" y="4" width="1" height="1"/>'
      '<rect x="3" y="4" width="5" height="1"/><rect x="10" y="4" width="1" height="1"/>'
      '<rect x="4" y="5" width="3" height="1"/><rect x="5" y="6" width="1" height="1"/></svg>')

CSS = """:root{--desk:#3a2a1d;--bg:#f6eedb;--ink:#2b2118;--mute:#7a6a55;--acc:#8a3b12;--say:#1f4e79;--rule:#cdb98f}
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
@media (max-width:760px){.paged body{padding:0 0 4rem}.spread{padding:1.75rem 1.4rem;border-radius:0;box-shadow:none;background:var(--bg)}.paged main{columns:1;column-gap:2.8rem}}}"""

# the dice ledger page (fair-dice-ledger.md): added to <style> only when the book has a ledger, so a book without one
# stays byte-identical to the Node skill's export.mjs
LEDGER_CSS = """.dice-ledger{margin-top:5rem;padding-top:4rem;border-top:1px solid var(--rule)}.paged .dice-ledger{break-before:column;margin:0;padding-top:3rem;border:0}
.dice-ledger table{width:100%;border-collapse:collapse;font-size:.75rem;margin:1.25rem 0}.dice-ledger th,.dice-ledger td{border-bottom:1px solid var(--rule);padding:.2rem .35rem;text-align:left;vertical-align:top}
.dice-ledger th{font-variant:small-caps;letter-spacing:.05em;color:var(--mute)}.dice-ledger td code{font-size:.65rem;word-break:break-all}.dice-ledger p+p{text-indent:0}
.verify{font-style:italic;margin:.75rem 0}.verify.ok{color:#2f6b3a}.verify.bad{color:#9b1c1c}"""

JS = """(function(){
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
})();"""


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def inline(s: str) -> str:
    """Bold/italic/code/<u> + dialogue spans. Toggle tags on a stack; close leftovers."""
    out, stack, i, n = [], [], 0, len(s)

    def toggle(tag: str) -> None:
        if tag in stack:
            stack.remove(tag)
            out.append(f"</{tag}>")
        else:
            stack.append(tag)
            out.append(f"<{tag}>")

    while i < n:
        c = s[i]
        if s.startswith("<u>", i):
            out.append("<u>"); i += 3; continue
        if s.startswith("</u>", i):
            out.append("</u>"); i += 4; continue
        if s.startswith("**", i):
            toggle("strong"); i += 2; continue
        if c == "*":
            toggle("em")
        elif c == "`":
            toggle("code")
        elif c in "“\"" and "say" not in stack:
            stack.append("say"); out.append('<span class="say">' + c)
        elif c in "”\"" and "say" in stack:
            stack.remove("say"); out.append(c + "</span>")
        else:
            out.append(esc(c))
        i += 1
    for tag in reversed(stack):
        out.append("</span>" if tag == "say" else f"</{tag}>")
    return "".join(out)


def strip_lead(t: str, word: str) -> str:
    """'T0160 — Title' -> 'Title' (word='T' + digits) / 'CAMPAIGN — X' -> 'X'."""
    if word == "T":
        if len(t) > 1 and t[0] == "T" and t[1] in "0123456789":
            t = t[1:].lstrip("0123456789")
        else:
            return t
    elif t.startswith(word):
        t = t[len(word):]
    return t.lstrip(DASHES)


def read(p: Path) -> str:
    return p.read_bytes().decode("utf-8", "replace").lstrip("﻿").replace("\r\n", "\n")


def h1(text: str) -> str:
    for line in text.split("\n"):
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def render_turn(text: str, n: int) -> str:
    """One turn file -> '<article>…' or '' when it holds no prose."""
    title = strip_lead(h1(text), "T") or f"Turn {n}"
    you, out, para, kind, skip, prose = "", [], [], "", False, False

    def flush() -> None:
        nonlocal para, prose
        if not para:
            return
        prose = True
        if kind == "p":
            out.append("<p>" + inline(" ".join(para)) + "</p>")
        elif kind == "q":
            out.append("<blockquote><p>" + inline(" ".join(para)) + "</p></blockquote>")
        else:
            out.append("<ul>" + "".join("<li>" + inline(x) + "</li>" for x in para) + "</ul>")
        para = []

    for line in text.split("\n"):
        t = line.strip()
        if t.startswith("|"):
            cells = [c.strip() for c in t.split("|")]
            if not you and len(cells) > 2 and cells[1] == "player_input":
                you = cells[2].strip("\"“”").strip()
            flush(); continue
        if t.startswith("## ") or t == "##":
            flush()
            name = t[2:].strip()
            skip = name.lower() in SKIP
            if not skip and name.lower() not in SILENT:
                out.append("<h4>" + inline(name) + "</h4>")
            continue
        if skip:
            continue
        if t.startswith("#"):
            flush()
            if not t.startswith("# ") and t != "#":
                out.append("<h5>" + inline(t.lstrip("#").strip()) + "</h5>")
            continue
        if not t:
            flush(); continue
        if t in ("---", "***", "___"):
            flush(); out.append("<hr>"); continue
        if t.startswith(">"):
            k, body = "q", t[1:].strip()
        elif t.startswith("- ") or t.startswith("* "):
            k, body = "l", t[2:].strip()
        else:
            k, body = "p", t
        if para and k != kind:
            flush()
        kind = k
        para.append(body)
    flush()
    if not prose:
        return ""
    head = f'<article id="t{n:04d}">\n<h3><span class="tn">T{n:04d}</span>{esc(title)}</h3>\n'
    if you:
        head += f'<p class="you">› {esc(you)}</p>\n'
    return head + "\n".join(out) + "\n</article>\n"


def turns(game: Path) -> list[tuple[int, int, Path]]:
    """[(book, turn, path)] sorted; archived book-NN/ folders first, loose turns = last book + 1."""
    root, found, loose = game / "TURNS", [], []
    if not root.is_dir():
        return []
    def num(f: Path) -> int | None:      # 'NNNN.md' or older saves' 'TNNNN.md'
        s = f.stem[1:] if f.stem.startswith("T") else f.stem
        return int(s) if f.suffix == ".md" and s and s.isascii() and s.isdigit() else None

    for p in root.iterdir():
        if p.is_dir() and p.name.startswith("book-") and p.name[5:].isdigit():
            b = int(p.name[5:])
            found += [(b, num(f), f) for f in p.iterdir() if num(f) is not None]
        elif num(p) is not None:
            loose.append(p)
    last = max((b for b, _, _ in found), default=0) + 1
    found += [(last, num(f), f) for f in loose]
    found.sort(key=lambda x: (x[0], x[1], x[2].name))   # name: NNNN.md beats TNNNN.md, same in all three
    seen, out = set(), []
    for b, n, f in found:
        if n not in seen:
            seen.add(n); out.append((b, n, f))
    return out


def last_scene(game: Path, limit: int = 4000) -> str:
    """lpc-everywhere.md bug 6: the latest turn's prose as markdown for the STORY pane on Load (the resume turn
    streams later), '' when the save has no turn with prose. Header tables and bookkeeping sections are dropped;
    a long scene keeps its last `limit` characters (cut at a paragraph)."""
    for _, n, f in reversed(turns(game)):
        text = read(f)
        title, keep, skip, out = strip_lead(h1(text), "T"), True, False, []
        for line in text.split("\n"):
            t = line.strip()
            if t.startswith("|") or t.startswith("# ") or t == "#":
                continue
            if t.startswith("## ") or t == "##":
                name = t[2:].strip()
                skip = name.lower() in SKIP
                keep = name.lower() not in SILENT
                if not skip and keep:
                    out.append(f"**{name}**")
                continue
            if not skip:
                out.append(line.rstrip())
        body = "\n".join(out).strip()
        if body:
            if len(body) > limit:
                cut = body.find("\n\n", len(body) - limit)
                body = "…\n\n" + body[cut + 2 if cut >= 0 else len(body) - limit:]
            return f"*Last time — T{n:04d}{' · ' + title if title else ''}*\n\n{body}"
    return ""


def learning(game: Path) -> tuple[str, str]:
    """educational-genre.md: LEARNING.md (the classroom skills report) as (TOC <li>, <section>), drawn like a turn;
    ("", "") when the campaign has none, so every other book stays byte-identical."""
    f = P(game) / "LEARNING.md"
    art = render_turn(read(f), 0) if f.is_file() else ""
    if not art:
        return "", ""
    art = art.replace('<article id="t0000">\n<h3><span class="tn">T0000</span>', '<article>\n<h3>', 1)
    return ('<li><a href="#learning">Learning Log</a> <span>skills report</span></li>',
            f'<section class="book" id="learning">\n{PX}<h2>Learning Log</h2>\n{art}</section>\n')


def render(game: Path, extra: tuple[str, str] = ("", "")) -> str:
    """extra = (TOC <li>, <section>) added after the books (knows.book_html: the NPC diaries); ("", "") = none.
    The dice ledger page (if the campaign has one) comes last, and only then LEDGER_CSS joins the style. With
    neither, the HTML is byte-identical to the Node skill's export.mjs."""
    from ..games import diceledger
    game = P(game)
    camp = game / "CAMPAIGN.md"
    name = (strip_lead(h1(read(camp)), "CAMPAIGN") if camp.is_file() else "") or game.name
    books: dict[int, list[tuple[int, str]]] = {}
    for b, n, f in turns(game):
        html = render_turn(read(f), n)
        if html:
            books.setdefault(b, []).append((n, html))
    nav, body = [], []
    for b in sorted(books):
        sc = books[b]
        rng = f"T{sc[0][0]}–T{sc[-1][0]}"
        nav.append(f'<li><a href="#book-{b}">Book {b}</a> <span>{rng} · {len(sc)} scenes</span></li>')
        body.append(f'<section class="book" id="book-{b}">\n{PX}<h2>Book {b}</h2>\n'
                    f'<p class="range">{rng}</p>\n' + "".join(h for _, h in sc) + "</section>\n")
    total = sum(len(v) for v in books.values())
    if extra[0]:
        nav.append(extra[0])
    learn = learning(game)
    if learn[0]:
        nav.append(learn[0])
    ledger = diceledger.book_section(game, diceledger.seed_of(game))
    css = CSS + ("\n" + LEDGER_CSS if ledger else "")
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n"
            f"<title>{esc(name)}</title>\n<style>\n{css}\n</style>\n</head>\n<body>\n<main>\n"
            f"{PX}<h1>{esc(name)}</h1>\n<p class=\"sub\">{len(books)} books · {total} scenes</p>\n"
            "<nav><ol>\n" + "\n".join(nav) + "\n</ol></nav>\n" + "".join(body) + extra[1] + learn[1] + ledger
            + "</main>\n<script>\n" + JS + "\n</script>\n</body>\n</html>\n")


def export_story(game: Path, extra: tuple[str, str] = ("", "")) -> Path:
    """Write <games root>/exports/<slug>.html and return its path (extra: see render)."""
    game = P(game)
    out = game.parent / "exports" / f"{game.name}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(render(game, extra).encode("utf-8"))
    return out


def _selftest() -> None:
    assert inline('He said “hi” **now** *ok* & <b>') == \
        'He said <span class="say">“hi”</span> <strong>now</strong> <em>ok</em> &amp; &lt;b&gt;'
    assert inline("**open") == "<strong>open</strong>"
    assert strip_lead("T0160 — The Person", "T") == "The Person"
    assert strip_lead("CAMPAIGN — X", "CAMPAIGN") == "X"
    t = ("# T0007 — Door\n\n| field | value |\n|---|---|\n| player_input | \"come in\" |\n\n## Scene\n"
         "She waits.\nStill.\n\n> note\n\n- a\n- b\n\n## Committed deltas\n| x | y |\nhidden\n")
    a = render_turn(t, 7)
    assert '<span class="tn">T0007</span>Door' in a and "› come in" in a
    assert "<p>She waits. Still.</p>" in a and "<blockquote><p>note</p></blockquote>" in a
    assert "<ul><li>a</li><li>b</li></ul>" in a and "hidden" not in a and "Scene" not in a
    assert render_turn("# T0001\n\n## Envelope\n| player_input | \"x\" |\n", 1) == ""
    # extra (diaries) + the dice ledger page: no extra and no ledger = the plain book (byte-parity with export.mjs)
    import tempfile
    from ..games import diceledger
    with tempfile.TemporaryDirectory() as d:
        g = Path(d) / "camp"
        (g / "TURNS").mkdir(parents=True)
        (g / "TURNS" / "0001.md").write_text("# T0001 — A\n\n## Scene\nHi.\n", encoding="utf-8")
        plain = render(g)
        assert render(g, ("", "")) == plain and "dice-ledger" not in plain and LEDGER_CSS not in plain
        x = render(g, ("<li>D</li>", "<section>S</section>\n"))
        assert "<li>D</li>\n</ol></nav>" in x and x.endswith("<section>S</section>\n</main>\n<script>\n" + JS
                                                                  + "\n</script>\n</body>\n</html>\n")
        (g / "LEARNING.md").write_text("# LEARNING — Test\n\n## Chapter 1 — The Bridge\n- Problem: no boat\n"
                                       "- Creativity: 2 -> 3 (used the rope as a pulley)\n", encoding="utf-8")
        lx = render(g)   # educational-genre.md: the learning log is a page of the book
        assert '<a href="#learning">Learning Log</a>' in lx and '<section class="book" id="learning">' in lx
        assert "<h4>Chapter 1 — The Bridge</h4>" in lx and "<li>Problem: no boat</li>" in lx and "T0000" not in lx
        (g / "LEARNING.md").unlink()
        assert render(g) == plain
        diceledger.start(g, 7)
        y = render(g)
        assert LEDGER_CSS in y and '<section class="dice-ledger">' in y and y.index("dice-ledger\">") < y.index("</main>")
        (g / "TURNS" / "0002.md").write_text("# T0002 — B\n\n| field | value |\n|---|---|\n\n## Scene\nThe door.\n\n"
                                             "## Committed deltas\nhp -1\n", encoding="utf-8")
        assert last_scene(g) == "*Last time — T0002 · B*\n\nThe door.", last_scene(g)
    print("export selftest ok")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        print(export_story(Path(sys.argv[1])))
    else:
        _selftest()
