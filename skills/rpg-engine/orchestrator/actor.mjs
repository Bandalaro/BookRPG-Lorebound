// actor.mjs — Phase 4: Actor voice fan-out, firewall by construction.
//
// Each present NPC is voiced in its OWN subagent, loaded with ONLY the knowledge that NPC
// owns. The isolation is structural, not a prose rule: api.recall(actorId) runs the engine's
// default-deny who-knows-what filter, so an actor-known row owned by npc:b is physically
// absent from npc:a's packet, and gm-secret is always dropped (integrity.md §9b / A25).
// The spine merges the voices and commits serially; actors only read.
import * as api from '../engine/api.mjs';

const ALLOWED = ['player-visible', 'character-known', 'actor-known']; // actor-known kept ONLY for its owner
// Only the class-filtered tiers are firewall-safe per actor. `supporting` is a raw lexical grep over
// the save files and `relationships` is the global edge list — both can surface another NPC's owned
// rows verbatim, bypassing the who-knows-what filter. An isolated actor sees only these.
const SAFE_TIERS = new Set(['focus', 'returning', 'known']);

// The scoped packet one NPC is allowed to see. This IS the firewall — no NPC-B secret can enter
// NPC-A's context: classFilter(actorId=A) drops every actor-known row A doesn't own (gm-secret is
// always dropped), and the non-class-filtered tiers are stripped so no raw file line leaks through.
export function actorContext(gameDir, npcId) {
  const packet = api.recall(gameDir, { actorId: npcId, allowed: ALLOWED });
  return { ...packet, tiers: packet.tiers.filter((t) => SAFE_TIERS.has(t.tier)) };
}

// Voice every present NPC concurrently (Promise.all = real fan-out; wall-clock = slowest NPC,
// not the sum). Returns { npc, context, line, refusal } per NPC — `context` is returned so the
// spine (and the firewall test) can see exactly what each subagent was allowed to know.
export async function actorFanout({ gameDir, present = [], scene = '', npcCard, model, callAgent, otelTurn }) {
  if (typeof callAgent !== 'function') throw new Error('actorFanout: callAgent required (inject the model boundary)');
  return Promise.all(present.map(async (npcId) => {
    const context = actorContext(gameDir, npcId);
    const card = typeof npcCard === 'function' ? npcCard(npcId) : '';
    const r = await callAgent({
      role: `actor-${npcId}`,
      model,
      system: `You voice ONLY ${npcId}. Speak and act strictly from the knowledge given below — never from anything ${npcId} has no row for (integrity.md §9b). ${card}`.trim(),
      user: `YOUR KNOWLEDGE (the only facts ${npcId} may use):\n${JSON.stringify(context.tiers, null, 2)}\n\nSCENE:\n${scene}`,
      otelTurn,
    });
    return { npc: npcId, context, line: r.text, refusal: r.refusal };
  }));
}
