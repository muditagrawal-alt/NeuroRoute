import { ArrowUpRight } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import ParetoChart from "../components/ParetoChart";
import CountUp from "../components/reactbits/CountUp";
import { Container, Reveal } from "../components/ui";
import { bench, headline, ms, pct, type Profile } from "../lib/bench";
import { reportUrl } from "../lib/site";

const PROFILES: { id: Profile; label: string }[] = [
  { id: "local", label: "Local models" },
  { id: "cloud", label: "Free cloud tiers" },
];

const RUN_NOTE: Record<Profile, string> = {
  local: "Ollama on an Apple M4 laptop: qwen3.5 2B, qwen2.5 7B and qwen3.5 9B, gemma4 12B as verifier.",
  cloud: "Groq, Gemini and NVIDIA free tiers: gpt-oss 20B and 120B, qwen3.8 27B, Gemini Flash-Lite as verifier.",
};

function Stat({ value, prefix = "", suffix, label, detail }: {
  value: number; prefix?: string; suffix: string; label: string; detail: string;
}) {
  return (
    <div className="border-t border-line pt-5">
      <p className="text-5xl font-semibold tracking-tighter tabular-nums md:text-6xl">
        <CountUp to={value} prefix={prefix} suffix={suffix} duration={1.3} />
      </p>
      <p className="mt-2 text-base text-fg">{label}</p>
      <p className="mt-1 text-sm text-muted">{detail}</p>
    </div>
  );
}

/** The proof: measured against fixed pipelines on the same models, switchable between the two runs. */
export default function Results() {
  const [profile, setProfile] = useState<Profile>("local");
  const chosen = useRef(false);
  // Served by a gateway? Open on the run that matches it (a cloud deployment shows the cloud numbers).
  useEffect(() => {
    fetch("/v1/public/config")
      .then((r) => (r.ok ? r.json() : null))
      .then((c) => {
        if (!chosen.current && c?.profile === "cloud") setProfile("cloud");
      })
      .catch(() => {});
  }, []);
  const h = headline(profile);
  const run = bench[profile];

  return (
    <section id="results" aria-labelledby="results-title" className="relative py-24 md:py-36">
      <Container>
        <Reveal>
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-muted">Benchmark</p>
          <h2 id="results-title" className="mt-4 max-w-3xl text-4xl font-semibold tracking-tighter md:text-5xl">
            Measured on {run.items} held-out tasks, not claimed.
          </h2>
        </Reveal>

        <div className="mt-8 inline-flex rounded-full border border-line bg-surface p-1" role="tablist" aria-label="Benchmark run">
          {PROFILES.map((p) => (
            <button
              key={p.id}
              role="tab"
              aria-selected={profile === p.id}
              onClick={() => {
                chosen.current = true;
                setProfile(p.id);
              }}
              className={`relative rounded-full px-4 py-2 text-sm transition-colors ${
                profile === p.id ? "text-accent-ink" : "text-muted hover:text-fg"
              }`}
            >
              {profile === p.id && (
                <motion.span
                  layoutId="profile-pill"
                  className="absolute inset-0 rounded-full bg-accent"
                  transition={{ type: "spring", stiffness: 400, damping: 34 }}
                />
              )}
              <span className="relative">{p.label}</span>
            </button>
          ))}
        </div>
        <p className="mt-4 max-w-[70ch] text-sm text-muted">{RUN_NOTE[profile]}</p>

        <div className="mt-10 grid grid-cols-1 gap-12 lg:grid-cols-12 lg:gap-14">
          <Reveal className="lg:col-span-7">
            <div className="rounded-2xl border border-line bg-surface p-4 md:p-6">
              <div className="mb-2 flex items-center gap-5 px-2 text-sm text-muted">
                <span className="inline-flex items-center gap-2">
                  <span className="size-2.5 rounded-full bg-muted" /> Fixed pipeline
                </span>
                <span className="inline-flex items-center gap-2">
                  <span className="size-2.5 rounded-full bg-accent" /> NeuroRoute preset
                </span>
              </div>
              <ParetoChart profile={profile} />
            </div>
          </Reveal>

          <div key={profile} className="grid grid-cols-1 content-start gap-8 sm:grid-cols-2 lg:col-span-5 lg:grid-cols-1">
            <Stat
              value={h.costCut}
              prefix="-"
              suffix="%"
              label="cost per correct answer"
              detail={`auto preset vs. always retrieve + large model + verify`}
            />
            <Stat
              value={h.latencyCut}
              prefix="-"
              suffix="%"
              label="median latency"
              detail={`${ms(h.ours.p50)} vs. ${ms(h.strongest.p50)}`}
            />
            <Stat
              value={Math.round(h.quality.accuracy * 100)}
              suffix="%"
              label="accuracy with the quality preset"
              detail={`auto ${pct(h.ours.accuracy)}, strongest fixed pipeline ${pct(h.strongest.accuracy)}`}
            />
          </div>
        </div>

        <Reveal>
          <p className="mt-12 max-w-[78ch] text-sm leading-relaxed text-muted">
            Two-fold cross-validated: each task is routed with memory built only from the other half. Cost is shadow
            cost at list prices of equivalent paid models, since free tiers cost nothing. Every NeuroRoute preset
            verified or refused 100% of the high-stakes prompts; fixed single-model pipelines did neither.
            {profile === "cloud" &&
              " On this ladder the medium model alone beats auto when no documents are needed; the gain comes from deciding when to retrieve and from the quality preset."}{" "}
            <a href={reportUrl(profile)} className="inline-flex items-center gap-1 text-fg underline underline-offset-4">
              Full report <ArrowUpRight size={13} />
            </a>
          </p>
        </Reveal>
      </Container>
    </section>
  );
}
