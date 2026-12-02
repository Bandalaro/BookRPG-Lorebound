// agent.mjs — the model-call boundary for the Tier-2 Node orchestrator.
//
// One subagent call = one fresh Claude context. Raw fetch to the Messages API, zero deps
// (keeps the engine zero-install, consistent with otel.mjs). The transport is INJECTABLE:
// tests pass a stub so the orchestration logic (fan-out, firewall, commit barrier) is
// verifiable offline with no network and no API key — the Phase-2 "stub the model call" ethos.
//
// CODE-01: prompts/returns here are DEV/OOC. The spine decides what reaches the player.
const ENDPOINT = 'https://api.anthropic.com/v1/messages';
const API_VERSION = '2023-06-01';
const DEFAULT_MODEL = 'claude-opus-5-5';           // claude-api skill default; verifiers may pass a cheaper one
const RETRYABLE = new Set([429, 500, 529]);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Default transport: raw POST /v1/messages with retry on 429/5xx (the SDK does this; raw must).
// Opus 5.5 surface: no temperature/top_p/budget_tokens/forced tool_choice; thinking omitted = adaptive (disabled is a 400).
async function defaultTransport(body, { retries = 3 } = {}) {
  const key = process.env.ANTHROPIC_API_KEY;
  if (!key) throw new Error('agent: ANTHROPIC_API_KEY unset (or inject opts.transport for offline use)');
  let attempt = 0;
  for (;;) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 120_000);
    let res;
    try {
      res = await fetch(ENDPOINT, {
        method: 'POST', signal: ctrl.signal,
        headers: { 'x-api-key': key, 'anthropic-version': API_VERSION, 'content-type': 'application/json' },
        body: JSON.stringify(body),
      });
    } finally { clearTimeout(timer); }
    if (res.ok) return res.json();
    if (RETRYABLE.has(res.status) && attempt < retries) {
      const wait = Number(res.headers.get('retry-after')) * 1000 || 500 * 2 ** attempt;
      attempt++; await sleep(wait); continue;
    }
    throw new Error(`agent: Messages API ${res.status} ${await res.text().catch(() => '')}`);
  }
}

// callAgent — one subagent turn. Returns { text, toolUses, stopReason, usage, refusal }.
// `refusal` is true when stop_reason === "refusal" (safety classifier declined) — the caller
// must branch on it before reading text (claude-api skill: check stop_reason first).
export async function callAgent({ system, user, model = DEFAULT_MODEL, maxTokens = 1024, tools, transport, otelTurn, role = 'agent' } = {}) {
  const body = { model, max_tokens: maxTokens, messages: [{ role: 'user', content: user }] };
  if (system) body.system = system;
  if (tools) body.tools = tools;
  const send = transport || defaultTransport;
  const run = async () => {
    const json = await send(body);
    const content = Array.isArray(json.content) ? json.content : [];
    return {
      refusal: json.stop_reason === 'refusal',
      stopReason: json.stop_reason,
      text: content.filter((b) => b.type === 'text').map((b) => b.text).join(''),
      toolUses: content.filter((b) => b.type === 'tool_use'),
      usage: json.usage || {},
    };
  };
  const r = otelTurn ? await otelTurn.tool(`agent:${role}`, run) : await run();
  // feed token usage to the trace so cost-per-turn is measured (Phase-1 gen_ai.usage.*)
  if (otelTurn && r.usage) otelTurn.usage({ inputTokens: r.usage.input_tokens, outputTokens: r.usage.output_tokens });
  return r;
}
