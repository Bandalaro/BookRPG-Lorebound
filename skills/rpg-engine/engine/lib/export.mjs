// Story export: a campaign's turn log -> one self-contained HTML book.
// Spec: docs/features/story-export.md. Twin of python/rpgtui/pack/export.py and rust/src/pack/export.rs;
// all three must emit byte-identical HTML (no timestamps, no locale).
import { existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { basename, dirname, join } from 'node:path';

const SKIP = new Set(['envelope', 'resolution', 'committed deltas', 'close']);
const SILENT = new Set(['scene']);
const DASHES = ' \t—–-:';

const PX = '<svg class="px" viewBox="0 0 11 7" width="33" height="21" shape-rendering="crispEdges" fill="currentColor" aria-hidden="true"><rect x="5" y="0" width="1" height="1"/><rect x="4" y="1" width="3" height="1"/><rect x="0" y="2" width="1" height="1"/><rect x="3" y="2" width="5" height="1"/><rect x="10" y="2" width="1" height="1"/><rect x="0" y="3" width="11" height="1"/><rect x="0" y="4" width="1" height="1"/><rect x="3" y="4" width="5" height="1"/><rect x="10" y="4" width="1" height="1"/><rect x="4" y="5" width="3" height="1"/><rect x="5" y="6" width="1" height="1"/></svg>';

const CSS = `:root{--desk:#3a2a1d;--bg:#f6eedb;--ink:#2b2118;--mute:#7a6a55;--acc:#8a3b12;--say:#1f4e79;--rule:#cdb98f}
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
@media (max-width:760px){.paged body{padding:0 0 4rem}.spread{padding:1.75rem 1.4rem;border-radius:0;box-shadow:none;background:var(--bg)}.paged main{columns:1;column-gap:2.8rem}}}`;

const JS = `(function(){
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
})();`;

export const esc = (s) => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

// Bold/italic/code/<u> + dialogue spans. Toggle tags on a stack; close leftovers.
export function inline(s) {
  let out = '';
  const stack = [];
  const toggle = (tag) => {
    const k = stack.indexOf(tag);
    if (k >= 0) { stack.splice(k, 1); out += `</${tag}>`; } else { stack.push(tag); out += `<${tag}>`; }
  };
  let i = 0;
  while (i < s.length) {
    if (s.startsWith('<u>', i)) { out += '<u>'; i += 3; continue; }
    if (s.startsWith('</u>', i)) { out += '</u>'; i += 4; continue; }
    if (s.startsWith('**', i)) { toggle('strong'); i += 2; continue; }
    const c = String.fromCodePoint(s.codePointAt(i));
    const say = stack.includes('say');
    if (c === '*') toggle('em');
    else if (c === '`') toggle('code');
    else if ((c === '“' || c === '"') && !say) { stack.push('say'); out += '<span class="say">' + c; }
    else if ((c === '”' || c === '"') && say) { stack.splice(stack.indexOf('say'), 1); out += c + '</span>'; }
    else out += esc(c);
    i += c.length;
  }
  for (const tag of stack.reverse()) out += tag === 'say' ? '</span>' : `</${tag}>`;
  return out;
}

const lstrip = (t, chars) => { let i = 0; while (i < t.length && chars.includes(t[i])) i++; return t.slice(i); };

// 'T0160 — Title' -> 'Title' (word 'T' + digits) / 'CAMPAIGN — X' -> 'X'.
export function stripLead(t, word) {
  if (word === 'T') {
    if (t.length > 1 && t[0] === 'T' && /[0-9]/.test(t[1])) t = lstrip(t.slice(1), '0123456789');
    else return t;
  } else if (t.startsWith(word)) t = t.slice(word.length);
  return lstrip(t, DASHES);
}

const read = (p) => readFileSync(p, 'utf8').replace(/^﻿+/, '').replaceAll('\r\n', '\n');
const h1 = (text) => { const l = text.split('\n').find((x) => x.startsWith('# ')); return l ? l.slice(2).trim() : ''; };
const pad = (n) => String(n).padStart(4, '0');

// One turn file -> '<article>…' or '' when it holds no prose.
export function renderTurn(text, n) {
  const title = stripLead(h1(text), 'T') || `Turn ${n}`;
  let you = '', para = [], kind = '', skip = false, prose = false;
  const out = [];
  const flush = () => {
    if (!para.length) return;
    prose = true;
    if (kind === 'p') out.push('<p>' + inline(para.join(' ')) + '</p>');
    else if (kind === 'q') out.push('<blockquote><p>' + inline(para.join(' ')) + '</p></blockquote>');
    else out.push('<ul>' + para.map((x) => '<li>' + inline(x) + '</li>').join('') + '</ul>');
    para = [];
  };
  for (const line of text.split('\n')) {
    const t = line.trim();
    if (t.startsWith('|')) {
      const cells = t.split('|').map((c) => c.trim());
      if (!you && cells.length > 2 && cells[1] === 'player_input') you = cells[2].replace(/^["“”]+|["“”]+$/g, '').trim();
      flush(); continue;
    }
    if (t.startsWith('## ') || t === '##') {
      flush();
      const name = t.slice(2).trim();
      skip = SKIP.has(name.toLowerCase());
      if (!skip && !SILENT.has(name.toLowerCase())) out.push('<h4>' + inline(name) + '</h4>');
      continue;
    }
    if (skip) continue;
    if (t.startsWith('#')) {
      flush();
      if (!t.startsWith('# ') && t !== '#') out.push('<h5>' + inline(lstrip(t, '#').trim()) + '</h5>');
      continue;
    }
    if (!t) { flush(); continue; }
    if (t === '---' || t === '***' || t === '___') { flush(); out.push('<hr>'); continue; }
    let k, body;
    if (t.startsWith('>')) { k = 'q'; body = t.slice(1).trim(); }
    else if (t.startsWith('- ') || t.startsWith('* ')) { k = 'l'; body = t.slice(2).trim(); }
    else { k = 'p'; body = t; }
    if (para.length && k !== kind) flush();
    kind = k;
    para.push(body);
  }
  flush();
  if (!prose) return '';
  let head = `<article id="t${pad(n)}">\n<h3><span class="tn">T${pad(n)}</span>${esc(title)}</h3>\n`;
  if (you) head += `<p class="you">› ${esc(you)}</p>\n`;
  return head + out.join('\n') + '\n</article>\n';
}

const turnNo = (name) => { const m = /^T?([0-9]+)\.md$/.exec(name); return m ? Number(m[1]) : null; };   // older saves: TNNNN.md

// [[book, turn, path]] sorted; archived book-NN/ folders first, loose turns = last book + 1.
function turns(game) {
  const root = join(game, 'TURNS');
  let ents;
  try { ents = readdirSync(root, { withFileTypes: true }); } catch { return []; }
  const found = [], loose = [];
  for (const e of ents) {
    const p = join(root, e.name);
    const bm = /^book-([0-9]+)$/.exec(e.name);
    if (e.isDirectory() && bm) {
      for (const f of readdirSync(p)) { const n = turnNo(f); if (n != null) found.push([Number(bm[1]), n, join(p, f)]); }
    } else { const n = turnNo(e.name); if (n != null) loose.push([n, p]); }
  }
  const last = Math.max(0, ...found.map((x) => x[0])) + 1;
  for (const [n, p] of loose) found.push([last, n, p]);
  const nm = (x) => x[2].slice(x[2].replace(/\\/g, '/').lastIndexOf('/') + 1);
  found.sort((a, b) => a[0] - b[0] || a[1] - b[1] || (nm(a) < nm(b) ? -1 : nm(a) > nm(b) ? 1 : 0)); // NNNN.md beats TNNNN.md
  const seen = new Set();
  return found.filter((x) => !seen.has(x[1]) && seen.add(x[1]));
}

// educational-genre.md: LEARNING.md (the classroom skills report) as [TOC <li>, <section>], drawn like a turn;
// ['', ''] when the campaign has none, so every other book stays byte-identical.
export function learning(game) {
  const f = join(game, 'LEARNING.md');
  let art = existsSync(f) && statSync(f).isFile() ? renderTurn(read(f), 0) : '';
  if (!art) return ['', ''];
  art = art.replace('<article id="t0000">\n<h3><span class="tn">T0000</span>', '<article>\n<h3>');
  return ['<li><a href="#learning">Learning Log</a> <span>skills report</span></li>',
    `<section class="book" id="learning">\n${PX}<h2>Learning Log</h2>\n${art}</section>\n`];
}

export function render(game) {
  const camp = join(game, 'CAMPAIGN.md');
  const name = (existsSync(camp) && statSync(camp).isFile() ? stripLead(h1(read(camp)), 'CAMPAIGN') : '') || basename(game);
  const books = new Map();
  for (const [b, n, f] of turns(game)) {
    const html = renderTurn(read(f), n);
    if (html) { if (!books.has(b)) books.set(b, []); books.get(b).push([n, html]); }
  }
  const nav = [];
  let body = '', total = 0;
  for (const b of [...books.keys()].sort((x, y) => x - y)) {
    const sc = books.get(b);
    total += sc.length;
    const rng = `T${sc[0][0]}–T${sc[sc.length - 1][0]}`;
    nav.push(`<li><a href="#book-${b}">Book ${b}</a> <span>${rng} · ${sc.length} scenes</span></li>`);
    body += `<section class="book" id="book-${b}">\n${PX}<h2>Book ${b}</h2>\n<p class="range">${rng}</p>\n` + sc.map((x) => x[1]).join('') + '</section>\n';
  }
  const learn = learning(game);
  if (learn[0]) nav.push(learn[0]);
  return '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
    + '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
    + `<title>${esc(name)}</title>\n<style>\n${CSS}\n</style>\n</head>\n<body>\n<main>\n`
    + `${PX}<h1>${esc(name)}</h1>\n<p class="sub">${books.size} books · ${total} scenes</p>\n`
    + '<nav><ol>\n' + nav.join('\n') + '\n</ol></nav>\n' + body + learn[1] + '</main>\n<script>\n' + JS + '\n</script>\n</body>\n</html>\n';
}

// Write <games root>/exports/<slug>.html and return its path.
export function exportStory(game) {
  const out = join(dirname(game), 'exports', `${basename(game)}.html`);
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, render(game));
  return out;
}
