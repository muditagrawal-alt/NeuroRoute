import data from "../data/bench.json";

export type Profile = "local" | "cloud";
export interface ConfigResult {
  accuracy: number; costPerCorrect: number; totalCost: number; p50: number; p95: number;
  riskCompliance: number | null; escalationRate: number; callsPerRequest: number; tierMix: Record<string, number>;
}
interface ProfileResult {
  created: string; items: number; slices: Record<string, number>; tierModels: Record<string, string | null>;
  liveCalls: number | null; configs: Record<string, ConfigResult>;
  oracle: { accuracy: number; costPerCorrect: number };
  nonRag: Record<string, { accuracy: number; totalCost: number }>;
}
export const bench = data as unknown as Record<Profile, ProfileResult>;

export type Group = "fixed" | "baseline" | "ours";
export const CONFIGS: { id: string; label: string; short: string; group: Group; what: string }[] = [
  { id: "fixed-T0", label: "Always small", short: "small", group: "fixed", what: "Every request to the small model" },
  { id: "fixed-T1", label: "Always medium", short: "medium", group: "fixed", what: "Every request to the medium model" },
  { id: "fixed-T2", label: "Always large", short: "large", group: "fixed", what: "Every request to the large model" },
  { id: "fixed-max", label: "Retrieve + large + verify", short: "retrieve+large+verify", group: "fixed", what: "Always retrieve, use the large model and verify" },
  { id: "baseline-knn-router", label: "kNN router", short: "kNN router", group: "baseline", what: "Pre-generation router as in RouterBench / LLMRouter: picks a model from similar past prompts, never checks the answer" },
  { id: "baseline-cascade", label: "Cascade", short: "cascade", group: "baseline", what: "FrugalGPT-style: start small, judge every answer, move up while the score is low" },
  { id: "nr-eco", label: "NeuroRoute eco", short: "eco", group: "ours", what: "Cheapest pathway that clears a 0.70 target" },
  { id: "nr-auto", label: "NeuroRoute auto", short: "auto", group: "ours", what: "Default preset" },
  { id: "nr-quality", label: "NeuroRoute quality", short: "quality", group: "ours", what: "Always verified, 0.90 target" },
];
export const reduction = (ours: number, base: number) => Math.round(100 * (1 - ours / base));
export function headline(profile: Profile) {
  const c = bench[profile].configs;
  const ours = c["nr-auto"], strongest = c["fixed-max"];
  return { ours, strongest, quality: c["nr-quality"], cascade: c["baseline-cascade"], knn: c["baseline-knn-router"],
    costCut: reduction(ours.costPerCorrect, strongest.costPerCorrect), latencyCut: reduction(ours.p50, strongest.p50) };
}
