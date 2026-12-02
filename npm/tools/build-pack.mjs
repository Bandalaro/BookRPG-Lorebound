// Build-time only (never shipped): skills/* markdown -> section fragments -> sealed src/skill.blob.
//   node tools/build-pack.mjs          build the npx pack (skills/ -> src/skill.blob)
//   node tools/build-pack.mjs --list   print section ids + stage coverage
//   node tools/build-pack.mjs --app --src ../python/rpgtui/skill --json <out.json> [--list]
//        the Python/Rust apps' pack: their own rule variant, APP_STAGES + APP_REDUCED, written
//        UNSEALED; each app's make_skillpack.py seals it with that app's own key.
import { readFileSync, writeFileSync, readdirSync, statSync, existsSync } from 'node:fs';
import { join, relative, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { seal, shipKey } from '../src/securepack.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const arg = (name) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : null; };
const APP = process.argv.includes('--app');
const SKILLS = arg('--src') || join(HERE, '../../skills');
const ROOTS = ['rpg-engine', 'rpg-audit', 'rpg-migrate', 'rpg-patchwork', 'rpg-sync'];

// ---- app variant (python/rpgtui/skill): its turn loop lives in SKILL.md "- **Stage N" lines.
const W = 'rpg-engine/references/world-and-characters#';
const SF = 'rpg-engine/references/state-files#';
const IN = 'rpg-engine/references/integrity#';
const rx = (s) => new RegExp('^' + s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
const any = (prefix, alts) => new RegExp('^' + prefix.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(' + alts + ')');
export const APP_STAGES = {
  begin: [any('rpg-engine/SKILL#', 'intro|the-hard-rules|phases|turn-protocol|authority-ladder|output-discipline')],
  setup: [rx('rpg-engine/SKILL#new-campaign'), any(W, 'intro|part-a|depth|minimum|genre-presets|gazetteer|part-b|hero-profile|personality|starting-stat|npc-'), rx(SF), rx('rpg-engine/references/commands#')],
  resume: [rx('rpg-engine/SKILL#resume'), rx(IN + '4-'), rx(SF + 'intro'), rx(SF + 'start-here')],
  s0: [rx('rpg-engine/SKILL#stage-0'), any(IN, '1-|2-|5-|7-')],
  s1: [rx('rpg-engine/SKILL#stage-1'), any(W, 'part-c|c0|c5')],
  s2: [rx('rpg-engine/SKILL#stage-2'), rx('rpg-engine/references/recall-rag#')],
  s3: [rx('rpg-engine/SKILL#stage-3'), any(W, 'c1|c2|c4'), rx(IN + '8-')],
  s4: [rx('rpg-engine/SKILL#stage-4'), rx('rpg-engine/references/resolution#'), rx(IN + '6-')],
  s5: [rx('rpg-engine/SKILL#stage-5'), any(W, 'part-d|d[0-5]'), rx(IN + '9-')],
  s6: [rx('rpg-engine/SKILL#stage-6'), rx(W + 'c3')],
  s7: [rx('rpg-engine/SKILL#stage-7'), any(SF, 'threads|resolved|story-fronts|director')],
  s8: [rx('rpg-engine/SKILL#stage-8'), any(SF, 'journal|chronicle|book-'), rx('rpg-engine/references/async-save#')],
  s9: [rx('rpg-engine/SKILL#stage-9'), any(IN, '3-|3b'), any(SF, 'turns-nnnn|envelope|resolution-x|committed|close|state-md|dice-md')],
};
// Custom / local endpoints (anything that could be a logger) get this instead: the save-critical
// stages in full, the craft-heavy ones cut to their one-line SKILL.md stage rule.
const THIN = ['s1', 's2', 's3', 's5', 's6', 's7'];
export const APP_REDUCED = Object.fromEntries(Object.entries(APP_STAGES).map(([k, v]) => [k, THIN.includes(k) ? [rx(`rpg-engine/SKILL#stage-${k.slice(1)}`)] : v]));

// Which sections each stage call returns (regexes over section ids). Everything else is
// reachable one-by-one through lorebound_topic.
export const STAGES = {
  begin: [/^rpg-engine\/SKILL#(intro|the-hard-rules|phases|sub-agent-map|lorebound-lite-systems|authority-ladder|output-discipline)/, /^rpg-engine\/references\/gm-execution#/],
  setup: [/^rpg-engine\/SKILL#new-campaign/, /^rpg-engine\/references\/world-genesis#/, /^rpg-engine\/references\/genre-fidelity#/, /^rpg-engine\/references\/genre-lenses\/README#/, /^rpg-engine\/references\/world-and-characters#/],
  resume: [/^rpg-engine\/SKILL#resume/, /^rpg-engine\/references\/integrity#4-/, /^rpg-engine\/references\/genre-fidelity#/],
  s0: [/^rpg-engine\/references\/turn-loop#(intro|turn-protocol|stage-0)/, /^rpg-engine\/references\/integrity#(1-|2-)/],
  s1: [/^rpg-engine\/references\/turn-loop#stage-1/, /^rpg-engine\/references\/living-world#(c0|c5|c6|pace)/],
  s2: [/^rpg-engine\/references\/turn-loop#stage-2/, /^rpg-engine\/references\/recall-rag#/],
  s3: [/^rpg-engine\/references\/turn-loop#stage-3/, /^rpg-engine\/references\/personalities#/, /^rpg-engine\/references\/living-world#(c1|c2-|c2a)/],
  s4: [/^rpg-engine\/references\/turn-loop#stage-4/, /^rpg-engine\/references\/resolution#/],
  s5: [/^rpg-engine\/references\/turn-loop#stage-5/, /^rpg-engine\/references\/prose-craft#/, /^rpg-engine\/references\/integrity#9/],
  s6: [/^rpg-engine\/references\/turn-loop#stage-6/, /^rpg-engine\/references\/living-world#(c2b|c2c|c2d|c2e|c3|c4|[0-9]-|family)/, /^rpg-engine\/references\/parallel-scenes#/],
  s7: [/^rpg-engine\/references\/turn-loop#stage-7/, /^rpg-engine\/references\/timelines#/],
  s8: [/^rpg-engine\/references\/turn-loop#stage-8/, /^rpg-engine\/references\/async-save#/],
  s9: [/^rpg-engine\/references\/turn-loop#stage-9/, /^rpg-engine\/references\/integrity#(3-|3b)/],
};

const slug = (s) => s.toLowerCase().replace(/[`*_§]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60);

const DEV = new Set(['acceptance-tests.md', 'fixtures', 'engine', 'orchestrator', 'test']);   // QA material, never in a pack
function walk(dir) {
  return readdirSync(dir).flatMap((n) => { if (DEV.has(n)) return []; const p = join(dir, n); return statSync(p).isDirectory() ? walk(p) : p.endsWith('.md') ? [p] : []; });
}

// Rewrite things that only make sense with the raw files on disk.
function rewrite(t) {
  return t
    .replace(/`(?:node\s+)?"?[^`\n]*?engine\/cli\.mjs"?\s+([a-z]+)[^`\n]*`/g, '`lorebound_engine` (tool: $1)')
    .replace(/\[`?(?:\.\/)?engine\/cli\.mjs`?\]\([^)]*\)/g, '`lorebound_engine`')
    .replace(/\[([^\]]+)\]\((?:\.\.?\/)*(?:references\/)?([\w\-\/]+?)\.md(?:#[^)]*)?\)/g, '$1 [topic `$2`]');
}

export function buildSections() {
  const sections = {};
  for (const root of ROOTS.filter((r) => existsSync(join(SKILLS, r)))) {
    for (const f of walk(join(SKILLS, root))) {
      const base = `${root}/${relative(join(SKILLS, root), f).replace(/\\/g, '/').replace(/\.md$/, '')}`;
      const lines = readFileSync(f, 'utf8').replace(/^---\n[\s\S]*?\n---\n/, '').split('\n');
      const isTurn = base.endsWith('references/turn-loop') || (APP && base === 'rpg-engine/SKILL');
      let cur = { id: `${base}#intro`, title: `${base} (intro)`, lines: [] };
      const out = [cur];
      for (const ln of lines) {
        const h = ln.match(/^#{2,3}\s+(.+)/);
        const st = isTurn && ln.match(/^- \*\*Stage (\d)/);
        if (h || st) {
          const title = h ? h[1].trim() : `Stage ${st[1]}`;
          let id = `${base}#${h ? slug(title) : `stage-${st[1]}`}`;
          while (out.some((s) => s.id === id)) id += '-x';
          cur = { id, title, lines: [] }; out.push(cur);
        }
        cur.lines.push(ln);
      }
      for (const s of out) {
        const text = rewrite(s.lines.join('\n')).trim();
        if (!text) continue;
        const tag = 'lb-' + createHash('sha256').update(s.id).digest('hex').slice(0, 6);
        sections[s.id] = { title: s.title, tag, text: `[${tag}]\n${text}` };
      }
    }
  }
  return sections;
}

export function stageMap(sections, map = APP ? APP_STAGES : STAGES) {
  const ids = Object.keys(sections);
  return Object.fromEntries(Object.entries(map).map(([k, res]) => [k, ids.filter((id) => res.some((r) => r.test(id)))]));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const sections = buildSections();
  const stages = stageMap(sections);
  if (process.argv.includes('--list')) {
    for (const [k, v] of Object.entries(stages)) console.log(k.padEnd(7), v.length, Math.round(v.reduce((n, id) => n + sections[id].text.length, 0) / 1024) + 'KB', v.map((x) => x.split('#')[1]).join(' '));
    const covered = new Set(Object.values(stages).flat());
    console.log('topics only:', Object.keys(sections).filter((id) => !covered.has(id)).length, 'of', Object.keys(sections).length);
  } else if (APP) {
    const out = arg('--json');
    if (!out) throw new Error('--app needs --json <out.json>');
    const reduced = stageMap(sections, APP_REDUCED);
    writeFileSync(out, JSON.stringify({ v: 2, sections, stages, reduced }));
    console.log('app pack:', Object.keys(sections).length, 'sections ->', out, '(unsealed; seal it with the app key)');
  } else {
    const pack = Buffer.from(JSON.stringify({ v: 1, sections, stages }));
    writeFileSync(join(HERE, '../src/skill.blob'), seal(pack, shipKey()));
    console.log('sealed', Object.keys(sections).length, 'sections,', Math.round(pack.length / 1024), 'KB -> src/skill.blob');
  }
}
