import { ArrowsLeftRight, Check, Cloud, Copy, Laptop, type Icon } from "@phosphor-icons/react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import {
  siDocker,
  siFastapi,
  siGooglegemini,
  siHuggingface,
  siMeta,
  siNvidia,
  siOllama,
  siPostgresql,
  siPython,
  siQwen,
  type SimpleIcon,
} from "simple-icons";
import LogoLoop, { type LogoItem } from "../components/reactbits/LogoLoop";
import { Container, Reveal } from "../components/ui";

const CODE = `from openai import OpenAI

client = OpenAI(base_url="https://your-gateway/v1", api_key="nr_live_...")

r = client.chat.completions.create(
    model="neuroroute/auto",          # or neuroroute/eco, neuroroute/quality
    messages=[{"role": "user", "content": "What is our refund window?"}],
)
print(r.choices[0].message.content)
print(r.model_extra["neuroroute"])    # pathway, confidence, cost, latency`;

const PROFILES: { id: string; icon: Icon; label: string; title: string; body: string; models: string[] }[] = [
  {
    id: "local",
    icon: Laptop,
    label: "Local",
    title: "Everything on a laptop.",
    body: "Ollama models, no API keys, no internet once the models are pulled. Prompts never leave the machine.",
    models: ["qwen3.5 2B", "qwen2.5 7B", "qwen3.5 9B", "gemma4 12B verifier"],
  },
  {
    id: "cloud",
    icon: Cloud,
    label: "Cloud",
    title: "Free tiers, with failover.",
    body: "Groq, Google Gemini and NVIDIA. The quota manager reads rate-limit headers and moves traffic before a 429.",
    models: ["gpt-oss 20B", "qwen3.8 27B", "gpt-oss 120B", "Gemini verifier", "Llama Guard"],
  },
  {
    id: "hybrid",
    icon: ArrowsLeftRight,
    label: "Hybrid",
    title: "Small tiers local, hard ones in the cloud.",
    body: "Cheap requests stay on your hardware; reasoning and verification go to the cloud, with local fallback.",
    models: ["Ollama T0 / T1", "Groq T2 / T3", "Gemini verifier"],
  },
];

const icon = (si: SimpleIcon): LogoItem => ({
  node: (
    <svg viewBox="0 0 24 24" className="size-7 fill-current" role="img" aria-label={si.title}>
      <path d={si.path} />
    </svg>
  ),
  title: si.title,
});

const LOGOS: LogoItem[] = [
  { node: <span className="text-2xl font-semibold tracking-tight">groq</span>, title: "Groq" },
  icon(siGooglegemini),
  icon(siNvidia),
  icon(siOllama),
  icon(siQwen),
  icon(siMeta),
  icon(siHuggingface),
  icon(siDocker),
  icon(siFastapi),
  icon(siPython),
  icon(siPostgresql),
];

function CodeBlock() {
  const [copied, setCopied] = useState(false);
  return (
    <div className="relative overflow-hidden rounded-2xl border border-line bg-surface">
      <div className="flex items-center justify-between border-b border-line px-5 py-3">
        <span className="font-mono text-xs text-muted">app.py</span>
        <button
          type="button"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(CODE);
              setCopied(true);
              setTimeout(() => setCopied(false), 1600);
            } catch {
              /* clipboard blocked: nothing to do */
            }
          }}
          className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs text-muted transition-colors hover:bg-surface-2 hover:text-fg"
        >
          {copied ? <Check size={14} className="text-accent" /> : <Copy size={14} />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="overflow-x-auto p-5 font-mono text-[13px] leading-6 text-muted">
        {CODE.split("\n").map((line, i) => (
          <span
            key={i}
            className={`block ${line.includes("base_url") || line.includes("neuroroute/auto") ? "-mx-5 border-l-2 border-accent bg-accent-soft px-[18px] text-fg" : ""}`}
          >
            {line || " "}
          </span>
        ))}
      </pre>
    </div>
  );
}

/** Adoption: one changed line, three ways to run it. */
export default function RunAnywhere() {
  const [active, setActive] = useState(PROFILES[0].id);
  const reduce = useReducedMotion();
  const p = PROFILES.find((x) => x.id === active)!;

  return (
    <section id="run" aria-labelledby="run-title" className="relative py-24 md:py-36">
      <Container>
        <Reveal>
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-muted">Drop-in</p>
          <h2 id="run-title" className="mt-4 max-w-3xl text-4xl font-semibold tracking-tighter md:text-5xl">
            Change one line. Keep your code.
          </h2>
          <p className="mt-5 max-w-[58ch] text-lg leading-relaxed text-muted">
            It speaks the OpenAI API, tools and JSON mode included. One Docker image serves the API, the console and
            this page.
          </p>
        </Reveal>

        <div className="mt-12 grid grid-cols-1 gap-8 lg:grid-cols-12">
          <Reveal className="lg:col-span-7">
            <CodeBlock />
          </Reveal>

          <Reveal className="lg:col-span-5" delay={0.1}>
            <div className="h-full rounded-2xl border border-line bg-surface-2 p-6">
              <div className="flex gap-1 rounded-full border border-line bg-bg p-1" role="tablist" aria-label="Runtime profile">
                {PROFILES.map((x) => (
                  <button
                    key={x.id}
                    role="tab"
                    aria-selected={active === x.id}
                    onClick={() => setActive(x.id)}
                    className={`relative flex-1 rounded-full px-3 py-2 text-sm transition-colors ${
                      active === x.id ? "text-fg" : "text-muted hover:text-fg"
                    }`}
                  >
                    {active === x.id && (
                      <motion.span
                        layoutId="run-tab"
                        className="absolute inset-0 rounded-full bg-surface shadow-sm"
                        transition={{ type: "spring", stiffness: 420, damping: 34 }}
                      />
                    )}
                    <span className="relative inline-flex items-center gap-2">
                      <x.icon size={16} /> {x.label}
                    </span>
                  </button>
                ))}
              </div>
              <AnimatePresence mode="wait">
                <motion.div
                  key={p.id}
                  initial={reduce ? false : { opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={reduce ? undefined : { opacity: 0, y: -8 }}
                  transition={{ duration: 0.25 }}
                  className="mt-7"
                  role="tabpanel"
                >
                  <h3 className="text-2xl font-semibold tracking-tight">{p.title}</h3>
                  <p className="mt-3 leading-relaxed text-muted">{p.body}</p>
                  <div className="mt-6 flex flex-wrap gap-2">
                    {p.models.map((m) => (
                      <span key={m} className="rounded-full border border-line bg-bg px-3 py-1 font-mono text-xs text-muted">
                        {m}
                      </span>
                    ))}
                  </div>
                </motion.div>
              </AnimatePresence>
            </div>
          </Reveal>
        </div>
      </Container>

      <div className="mt-20 text-muted">
        <LogoLoop
          logos={LOGOS}
          speed={50}
          direction="left"
          logoHeight={28}
          gap={64}
          pauseOnHover
          fadeOut
          fadeOutColor="var(--bg)"
          scaleOnHover
          ariaLabel="Providers and technologies NeuroRoute works with"
        />
      </div>
    </section>
  );
}
