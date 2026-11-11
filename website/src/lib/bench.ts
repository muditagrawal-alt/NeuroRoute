import data from "../data/bench.json";

export type Profile = "local" | "cloud";

export interface ConfigResult {
  accuracy: number;
  costPerCorrect: number;
  totalCost: number;
  p50: number;
  p95: number;
  riskCompliance: number | null;
  escalationRate: number;
  tierMix: Record<string, number>;
}

interface ProfileResult {
  created: string;
  items: number;
  slices: Record<string, number>;
  tierModels: Record<string, string | null>;
  liveCalls: number | null;
  configs: Record<string, ConfigResult>;
  oracle: { accuracy: number; costPerCorrect: number };
  nonRag: Record<string, { accuracy: number; totalCost: number }>;
}

export const bench = data as unknown as Record<Profile, ProfileResult>;

export const FIXED = ["fixed-T0", "fixed-T1", "fixed-T2", "fixed-max"] as const;
export const OURS = ["nr-eco", "nr-auto", "nr-quality"] as const;

export const LABELS: Record<string, string> = {
  "fixed-T0": "Always small",
  "fixed-T1": "Always medium",
  "fixed-T2": "Always large",
  "fixed-max": "Retrieve + large + verify",
  "nr-eco": "NeuroRoute eco",
  "nr-auto": "NeuroRoute auto",
  "nr-quality": "NeuroRoute quality",
};

/** Relative reduction of `ours` against `base`, as a whole percent (positive = lower). */
export const reduction = (ours: number, base: number) => Math.round(100 * (1 - ours / base));

export function headline(profile: Profile) {
  const c = bench[profile].configs;
  const ours = c["nr-auto"];
  const strongest = c["fixed-max"];
  return {
    ours,
    strongest,
    costCut: reduction(ours.costPerCorrect, strongest.costPerCorrect),
    latencyCut: reduction(ours.p50, strongest.p50),
    quality: c["nr-quality"],
  };
}

export const pct = (v: number, digits = 0) => `${(100 * v).toFixed(digits)}%`;
export const ms = (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(v >= 10_000 ? 0 : 1)} s` : `${Math.round(v)} ms`);
