import { Check, CircleHalf, X } from "@phosphor-icons/react";
import { motion, useReducedMotion } from "motion/react";
import { Container, Reveal } from "../components/ui";

type Mark = "yes" | "no" | "partial";

const COLUMNS = ["NeuroRoute", "Commercial routers", "Gateways", "Signal routers"];
const EXAMPLES = ["", "OpenRouter Auto, Azure Model Router", "LiteLLM, Portkey", "vLLM Semantic Router"];

const ROWS: { label: string; marks: Mark[]; note?: string }[] = [
  { label: "Plans tools, verification and budget per request", marks: ["yes", "no", "no", "partial"] },
  { label: "Checks the answer after it is generated", marks: ["yes", "no", "no", "partial"] },
  { label: "Escalates only when it is worth the cost", marks: ["yes", "no", "no", "no"] },
  { label: "Learns from outcomes without retraining", marks: ["yes", "no", "no", "no"] },
  { label: "Ignores routing instructions in prompts", marks: ["yes", "no", "no", "partial"] },
  { label: "Runs fully offline, no markup", marks: ["yes", "no", "yes", "yes"] },
  { label: "Hundreds of models out of the box", marks: ["partial", "yes", "yes", "yes"], note: "any OpenAI-compatible endpoint via YAML" },
  { label: "Token-by-token streaming", marks: ["partial", "yes", "yes", "yes"], note: "streams the answer once it passes the check" },
];

const ICON: Record<Mark, { el: typeof Check; cls: string; label: string }> = {
  yes: { el: Check, cls: "text-accent", label: "yes" },
  no: { el: X, cls: "text-muted/60", label: "no" },
  partial: { el: CircleHalf, cls: "text-muted", label: "partly" },
};

/** Where NeuroRoute is ahead, and the two rows where it isn't. */
export default function Compare() {
  const reduce = useReducedMotion();
  return (
    <section id="compare" aria-labelledby="compare-title" className="relative py-24 md:py-36">
      <Container>
        <Reveal>
          <h2 id="compare-title" className="max-w-3xl text-4xl font-semibold tracking-tighter md:text-5xl">
            What it does that routers and gateways don&rsquo;t.
          </h2>
          <p className="mt-5 max-w-[60ch] text-lg leading-relaxed text-muted">
            Based on each product&rsquo;s public documentation, November 2026. The last two rows are where others are
            ahead.
          </p>
        </Reveal>

        <div className="mt-12 overflow-x-auto">
          <table className="w-full min-w-[720px] table-fixed border-separate border-spacing-0 text-left">
            <colgroup>
              <col className="w-[34%]" />
              {COLUMNS.map((c) => (
                <col key={c} className="w-[16.5%]" />
              ))}
            </colgroup>
            <thead>
              <tr>
                <th scope="col" className="sticky left-0 z-[1] bg-bg pb-4 text-sm font-normal text-muted">
                  <span className="sr-only">Capability</span>
                </th>
                {COLUMNS.map((c, i) => (
                  <th key={c} scope="col" className={`pb-4 pr-4 align-bottom ${i === 0 ? "pl-3 text-accent" : ""}`}>
                    <span className="block text-sm font-semibold">{c}</span>
                    {EXAMPLES[i] && <span className="mt-1 block text-xs font-normal text-muted">{EXAMPLES[i]}</span>}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ROWS.map((r, i) => (
                <motion.tr
                  key={r.label}
                  initial={reduce ? false : { opacity: 0, y: 14 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.1 }}
                  transition={{ duration: 0.45, delay: i * 0.05 }}
                >
                  <th scope="row" className="sticky left-0 z-[1] border-t border-line bg-bg py-4 pr-6 text-sm font-normal text-fg">
                    {r.label}
                    {r.note && <span className="mt-1 block text-xs text-muted">NeuroRoute: {r.note}</span>}
                  </th>
                  {r.marks.map((m, j) => {
                    const { el: I, cls, label } = ICON[m];
                    return (
                      <td key={j} className={`border-t border-line py-4 ${j === 0 ? "bg-accent-soft/60" : ""}`}>
                        <span className={`inline-flex ${j === 0 ? "pl-3" : ""}`}>
                          <I size={18} weight="bold" className={cls} aria-label={label} />
                        </span>
                      </td>
                    );
                  })}
                </motion.tr>
              ))}
            </tbody>
          </table>
        </div>
      </Container>
    </section>
  );
}
