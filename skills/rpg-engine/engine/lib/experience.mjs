// Conservative genre review. Explicit evidence only; never infer preferences from rating or prose.
import { join } from 'node:path';
import * as md from './md.mjs';
import { parseEnvelope } from './project.mjs';

const ACTIVITIES = new Set(['combat', 'investigation', 'exploration', 'survival', 'relationships', 'politics', 'craft', 'puzzle', 'recovery']);
function activities(value, allowNone = false) {
  if (allowNone && String(value).trim() === 'none') return [];
  const items = String(value || '').split(',').map(s => s.trim().toLowerCase());
  return items.length && items.every(x => ACTIVITIES.has(x)) ? [...new Set(items)] : null;
}

export function experienceReport(gameDir) {
  const text = md.read(join(gameDir, 'CAMPAIGN.md'));
  const entries = md.colonFields(text || '');
  for (const row of md.parseTables(text || '')) {
    const key = md.pick(row, md.KEY), value = md.pick(row, md.VALUE);
    if (key && value != null) entries.push([key.toLowerCase(), value]);
  }
  const primaryEntries = entries.filter(([key]) => key === 'experience_primary');
  const primary = primaryEntries.length === 1 ? activities(primaryEntries[0][1]) : null;
  const insufficient = [];
  if (!primary) insufficient.push('Missing, duplicate, or invalid experience_primary; inspect original player brief. Rating is not a substitute.');
  const turns = md.listTurnFiles(gameDir).filter(t => t.num > 0 && !t.misnamed).sort((a, b) => a.num - b.num).slice(-6);
  const evidence = turns.map(t => {
    const parsed = parseEnvelope(md.read(t.path), t.num);
    return { turn: t.num, offered: activities(parsed.close.experience_offered, true), delivered: activities(parsed.close.experience_delivered, true) };
  });
  const missingTags = evidence.filter(t => t.offered == null || t.delivered == null).map(t => t.turn);
  if (missingTags.length) insufficient.push(`Missing/invalid experience tags at turns ${missingTags.join(', ')}; inspect actual scenes.`);
  const contiguous = turns.length === 6 && turns.every((t, i) => i === 0 || t.num === turns[i - 1].num + 1);
  if (!contiguous) insufficient.push('Fewer than six consecutive committed turns; manual arc review required.');
  const complete = !!primary && contiguous && missingTags.length === 0;
  const absent = complete ? primary.filter(activity => !evidence.some(t => t.offered.includes(activity))) : [];
  return { primary, evidence, insufficient, complete,
    signals: absent.map(activity => ({ signal: 'genre-opportunity-gap', activity,
      action: 'Review brief and scenes: GM omission, intentional recovery, or player-directed detour? Never force an encounter to satisfy a counter.' })),
  };
}
