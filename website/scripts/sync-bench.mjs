// Copies the benchmark numbers the site shows from bench/results/latest-<profile>.json, so the landing
// page never drifts from the measured results. Run after a benchmark: `npm run sync-data`.
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const results = join(here, "..", "..", "bench", "results");
const out = join(here, "..", "src", "data", "bench.json");

const pick = (c) => ({
  accuracy: c.accuracy,
  costPerCorrect: c.cost_per_correct_usd,
  totalCost: c.shadow_cost_usd_total,
  p50: c.latency_ms.p50,
  p95: c.latency_ms.p95,
  riskCompliance: c.risk_compliance,
  escalationRate: c.escalation_rate,
  callsPerRequest: c.llm_calls_per_request,
  tierMix: c.tier_mix,
});

const profiles = {};
for (const profile of ["local", "cloud"]) {
  const file = join(results, `latest-${profile}.json`);
  if (!existsSync(file)) continue;
  const r = JSON.parse(readFileSync(file, "utf8"));
  const configs = Object.fromEntries(Object.entries(r.configs).map(([k, v]) => [k, pick(v)]));
  const nonRag = {};
  for (const [name, recs] of Object.entries(r.records)) {
    const rs = recs.filter((x) => x.slice !== "rag" && x.slice !== "risk");
    nonRag[name] = {
      accuracy: rs.filter((x) => x.correct).length / rs.length,
      totalCost: rs.reduce((s, x) => s + (x.shadow_cost_usd || 0), 0),
    };
  }
  profiles[profile] = {
    created: r.meta.created,
    items: r.meta.items,
    slices: r.meta.slices,
    tierModels: Object.fromEntries(Object.entries(r.meta.tier_models).map(([t, m]) => [t, m[0] ?? null])),
    liveCalls: r.meta.cache?.live_calls ?? null,
    configs,
    oracle: { accuracy: r.oracle.accuracy, costPerCorrect: r.oracle.cost_per_correct_usd },
    nonRag,
  };
}
writeFileSync(out, JSON.stringify(profiles, null, 2) + "\n");
console.log(`wrote ${out} (${Object.keys(profiles).join(", ")})`);
