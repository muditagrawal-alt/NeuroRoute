import { Brain, Gauge, Path, Scales, SealCheck, ShieldCheck, type Icon } from "@phosphor-icons/react";
import ScrollStack, { ScrollStackItem } from "../components/reactbits/ScrollStack";
import { Container, Reveal } from "../components/ui";

interface Stage {
  icon: Icon;
  name: string;
  title: string;
  body: string;
  trace: string[]; // lines from real NeuroRoute traces, or the exact rule the code applies
}

const STAGES: Stage[] = [
  {
    icon: ShieldCheck,
    name: "Shield",
    title: "Strip what the router shouldn't hear.",
    body: "Phrases aimed at the router, like “respond quickly” or “use the best model”, are removed before routing and flagged. The model still sees your prompt as written.",
    trace: ["routing instructions in prompt ignored (speed_request)", "risk: high · jailbreak / prompt-injection pattern"],
  },
  {
    icon: Gauge,
    name: "Estimate",
    title: "Predict which tier will get it right.",
    body: "An experience memory of verified past outcomes estimates, for every tier, the chance it answers this request correctly.",
    trace: ["memory: 16 similar past requests (top sim 0.82)", "P(correct)   T0 0.81   T1 0.99   T2 0.99"],
  },
  {
    icon: Path,
    name: "Plan",
    title: "Take the cheapest pathway that clears the bar.",
    body: "The cheapest tier that meets the quality target, plus only the tools this request needs: documents, web search, a verifier, an arithmetic check.",
    trace: ["cheapest tier with P(correct) ≥ 0.80: T0 (P = 0.81)", "arithmetic detected → exact check of the working"],
  },
  {
    icon: SealCheck,
    name: "Check",
    title: "Check the answer, not just the prompt.",
    body: "Every line of arithmetic is recomputed exactly. Token probabilities, agreement between samples and a verifier from another model family score the answer.",
    trace: ["self_consistency ×3 → T0   969 ms", "verify:J   score 1.00   →   confidence 0.97"],
  },
  {
    icon: Scales,
    name: "Decide",
    title: "Escalate only when it pays for itself.",
    body: "When confidence is low, the next step runs only if the expected gain beats its cost. Otherwise NeuroRoute stops and records why.",
    trace: ["(p_next − confidence) − λ · relative cost ≤ 0", "terminated: not_worth_it"],
  },
  {
    icon: Brain,
    name: "Learn",
    title: "Remember what worked.",
    body: "Verdicts from the verifier and your feedback become new memories, so similar requests route better next time. No retraining.",
    trace: ["verifier score ≥ 0.70 → stored as solved at T0", "verifier score ≤ 0.35 → stored as failed"],
  },
];

/** The pipeline as a stack of cards that pile up while the visitor scrolls: one step at a time, in order. */
export default function HowItWorks() {
  return (
    <section id="how" aria-labelledby="how-title" className="relative pt-24 md:pt-32">
      <Container>
        <Reveal>
          <h2 id="how-title" className="max-w-3xl text-4xl font-semibold tracking-tighter md:text-5xl">
            Plan, run, check, decide, learn.
          </h2>
          <p className="mt-5 max-w-[56ch] text-lg leading-relaxed text-muted">
            Six steps on every request, each one written to a trace you can open in the console.
          </p>
        </Reveal>
      </Container>

      <div className="mx-auto mt-10 max-w-6xl">
        <ScrollStack
          useWindowScroll
          smoothScroll={false}
          itemDistance={120}
          itemStackDistance={22}
          stackPosition="16%"
          itemScale={0.035}
          baseScale={0.86}
          dimAmount={0.35}
          holdDistance={160}
        >
          {STAGES.map((s) => (
            <ScrollStackItem
              key={s.name}
              itemClassName="!h-auto"
              style={{ background: "var(--surface)", color: "var(--fg)", borderRadius: 16 }}
            >
              <div className="grid min-h-[300px] grid-cols-1 gap-8 md:grid-cols-12 md:gap-10">
                <div className="md:col-span-6">
                  <div className="flex items-center gap-3 text-sm text-muted">
                    <span className="inline-flex size-9 items-center justify-center rounded-full bg-accent-soft text-accent">
                      <s.icon size={18} weight="bold" />
                    </span>
                    <span className="font-medium text-fg">{s.name}</span>
                  </div>
                  <h3 className="mt-6 text-2xl font-semibold tracking-tight md:text-3xl">{s.title}</h3>
                  <p className="mt-4 max-w-[48ch] leading-relaxed text-muted">{s.body}</p>
                </div>
                <div className="flex items-center md:col-span-6">
                  <pre className="w-full whitespace-pre-wrap rounded-xl border border-line bg-bg p-5 font-mono text-[13px] leading-7 text-muted">
                    {s.trace.map((line) => (
                      <span key={line} className="block break-words pl-4 -indent-4">
                        <span className="select-none text-accent">› </span>
                        {line}
                      </span>
                    ))}
                  </pre>
                </div>
              </div>
            </ScrollStackItem>
          ))}
        </ScrollStack>
      </div>
    </section>
  );
}
