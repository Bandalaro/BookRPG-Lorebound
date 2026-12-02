// otel.mjs — OpenTelemetry GenAI span emitter for the Tier-2 turn loop → Langfuse.
//
// ISOLATED BY DESIGN: all OTel/semconv churn lives here (plan Risk: "gen_ai semconv is
// Development/unstable"). The rest of the engine never imports an OTel package.
//
// I3 (Tier-0 sacred): this is pure-additive and OFF by default. With the exporter off,
// every wrapper is a transparent pass-through — stage(name, fn) just awaits fn() — so the
// orchestrator (and the by-hand path, which never imports this) behave byte-identically.
//
// ponytail: hand-rolled OTLP/JSON over native fetch, zero dependencies (the whole repo is
// zero-install). Ceiling: ms-precision wall-clock timing, no batching/retry, no span links.
// Upgrade path if those bite: swap the body of flush()/open()/close() for @opentelemetry/sdk-node
// + OTLPTraceExporter — the public API (startTurn/stage/tool/usage/end) stays the same.
import { createHash, randomBytes } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const SCOPE = 'rpg-engine';
const DEFAULT_SKILL_VERSION = process.env.RPG_SKILL_VERSION || 'dev';

// Enabled only when a sink is injected (tests) or RPG_OTEL is truthy AND an endpoint resolves.
function resolveEndpoint() {
  if (process.env.LANGFUSE_HOST) return process.env.LANGFUSE_HOST.replace(/\/$/, '') + '/api/public/otel/v1/traces';
  if (process.env.OTEL_EXPORTER_OTLP_ENDPOINT) return process.env.OTEL_EXPORTER_OTLP_ENDPOINT.replace(/\/$/, '') + '/v1/traces';
  return null;
}
function resolveHeaders() {
  const h = { 'content-type': 'application/json' };
  if (process.env.LANGFUSE_PUBLIC_KEY && process.env.LANGFUSE_SECRET_KEY) {
    h.authorization = 'Basic ' + Buffer.from(`${process.env.LANGFUSE_PUBLIC_KEY}:${process.env.LANGFUSE_SECRET_KEY}`).toString('base64');
  }
  if (process.env.OTEL_EXPORTER_OTLP_HEADERS) {
    for (const pair of process.env.OTEL_EXPORTER_OTLP_HEADERS.split(',')) {
      const i = pair.indexOf('=');
      if (i > 0) h[pair.slice(0, i).trim().toLowerCase()] = pair.slice(i + 1).trim();
    }
  }
  return h;
}

export function isEnabled(opts = {}) {
  if (typeof opts.sink === 'function') return true;
  return !!(process.env.RPG_OTEL && process.env.RPG_OTEL !== '0' && resolveEndpoint());
}

// sha256 of the committed STATE.md bytes — the span attribute that pins a turn to its state.
export function stateCommitHash(gameDir) {
  try { return createHash('sha256').update(readFileSync(join(gameDir, 'STATE.md'))).digest('hex'); }
  catch { return null; }
}

const hex = (n) => randomBytes(n).toString('hex');
const nowNanos = () => String(BigInt(Date.now()) * 1_000_000n);

function attr(key, v) {
  let value;
  if (v == null) value = { stringValue: '' };
  else if (typeof v === 'boolean') value = { boolValue: v };
  else if (typeof v === 'number') value = Number.isInteger(v) ? { intValue: String(v) } : { doubleValue: v };
  else value = { stringValue: String(v) };
  return { key, value };
}

// ---- the turn handle: one trace, one root span, N children --------------------

export function startTurn(turnId, opts = {}) {
  const enabled = isEnabled(opts);
  if (!enabled) return disabledHandle();          // transparent pass-through (I3)

  const skillVersion = opts.skillVersion || DEFAULT_SKILL_VERSION;
  const traceId = hex(16);
  const spans = [];
  const root = {
    traceId, spanId: hex(8), name: 'invoke_agent turn-loop', kind: 1,
    startTimeUnixNano: nowNanos(), endTimeUnixNano: null,
    attributes: [
      attr('gen_ai.operation.name', 'invoke_agent'),
      attr('gen_ai.agent.name', 'turn-loop'),
      attr('conversation.id', String(turnId)),
    ],
    status: undefined,
  };
  spans.push(root);

  const open = (name, kind, attrs) => {
    const s = { traceId, spanId: hex(8), parentSpanId: root.spanId, name, kind, startTimeUnixNano: nowNanos(), endTimeUnixNano: null, attributes: attrs, status: undefined };
    spans.push(s);
    return s;
  };
  const close = (s, err) => { s.endTimeUnixNano = nowNanos(); if (err) { s.status = { code: 2, message: String((err && err.message) || err) }; } };

  async function wrap(name, kind, baseAttrs, fn) {
    const s = open(name, kind, baseAttrs);
    try { const r = await fn(); close(s); return r; }
    catch (e) { close(s, e); throw e; }
  }

  return {
    enabled: true,
    traceId,
    // a nine-stage child span (gen_ai agent sub-operation)
    stage: (name, fn) => wrap(`stage ${name}`, 1, [attr('gen_ai.operation.name', 'invoke_agent'), attr('stage.name', name)], fn),
    // an engine tool call (execute_tool)
    tool: (name, fn) => wrap(`execute_tool ${name}`, 3, [attr('gen_ai.operation.name', 'execute_tool'), attr('gen_ai.tool.name', name)], fn),
    // attach token usage to the root (model call accounting for the whole turn)
    usage: ({ inputTokens, outputTokens } = {}) => {
      if (inputTokens != null) root.attributes.push(attr('gen_ai.usage.input_tokens', inputTokens));
      if (outputTokens != null) root.attributes.push(attr('gen_ai.usage.output_tokens', outputTokens));
    },
    // close the root and export the trace (swallows export errors — never breaks the game)
    end: async ({ stateCommitHash: hash } = {}) => {
      if (hash != null) root.attributes.push(attr('state_commit_hash', hash));
      root.attributes.push(attr('skill_version', skillVersion));
      close(root);
      const payload = toOtlp(spans, skillVersion);
      if (typeof opts.sink === 'function') { await opts.sink(payload); return payload; }
      await exportOtlp(payload);
      return payload;
    },
  };
}

function disabledHandle() {
  return {
    enabled: false,
    traceId: null,
    stage: (_name, fn) => Promise.resolve().then(fn),
    tool: (_name, fn) => Promise.resolve().then(fn),
    usage: () => {},
    end: async () => null,
  };
}

// ---- OTLP/JSON assembly + export ----------------------------------------------

export function toOtlp(spans, skillVersion = DEFAULT_SKILL_VERSION) {
  return {
    resourceSpans: [{
      resource: { attributes: [attr('service.name', SCOPE), attr('service.version', skillVersion)] },
      scopeSpans: [{ scope: { name: SCOPE }, spans }],
    }],
  };
}

async function exportOtlp(payload) {
  const endpoint = resolveEndpoint();
  if (!endpoint) return;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 5000);
  try {
    await fetch(endpoint, { method: 'POST', headers: resolveHeaders(), body: JSON.stringify(payload), signal: ctrl.signal });
  } catch { /* observability must never break play (CODE-01 / degrade) */ }
  finally { clearTimeout(timer); }
}
