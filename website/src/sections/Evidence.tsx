import { ArrowUpRight } from "@phosphor-icons/react";
import CountUp from "../components/reactbits/CountUp";
import { Container, Reveal } from "../components/ui";

function Source({ href, children }: { href: string; children: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 text-sm text-muted underline-offset-4 transition-colors hover:text-fg hover:underline"
    >
      {children} <ArrowUpRight size={13} />
    </a>
  );
}

/** Independent evidence that model-picking alone isn't enough. Numbers count in as they arrive. */
export default function Evidence() {
  return (
    <section aria-labelledby="evidence-title" className="relative py-24 md:py-32">
      <Container>
        <Reveal>
          <h2 id="evidence-title" className="max-w-3xl text-4xl font-semibold tracking-tighter md:text-5xl">
            Routers pick a model and hope.
          </h2>
          <p className="mt-5 max-w-[60ch] text-lg leading-relaxed text-muted">
            Independent 2026 benchmarks keep finding the same thing: routers rarely beat the best single model, and a
            sentence in the prompt can steer them.
          </p>
        </Reveal>

        <div className="mt-14 grid grid-cols-1 gap-4 lg:grid-cols-5">
          <Reveal className="lg:col-span-3 lg:row-span-2">
            <div className="flex h-full flex-col justify-between rounded-2xl border border-line bg-accent-soft p-8 md:p-10">
              <p className="flex items-baseline gap-4 font-semibold leading-none tracking-tighter text-fg tabular-nums">
                <span className="text-[clamp(5rem,12vw,10rem)]">
                  <CountUp from={0} to={7} direction="down" duration={1.8} />
                </span>
                <span className="text-[clamp(2rem,4vw,3.5rem)] text-muted">of 7</span>
              </p>
              <div className="mt-10">
                <p className="max-w-[40ch] text-xl leading-snug text-fg">
                  commercial routers beat the best mid-priced single model on quality and cost together.
                </p>
                <div className="mt-4">
                  <Source href="https://huggingface.co/blog/PeterKruger/router-benchmark-2026-10">
                    AutoBench Router Benchmark, Oct 2026
                  </Source>
                </div>
              </div>
            </div>
          </Reveal>

          <Reveal className="lg:col-span-2" delay={0.1}>
            <div className="h-full rounded-2xl border border-line bg-surface p-8">
              <p className="text-6xl font-semibold tracking-tighter tabular-nums">
                <CountUp to={24.7} decimals={1} prefix="-" suffix="%" duration={1.4} />
              </p>
              <p className="mt-4 text-base leading-snug text-fg">
                OpenRouter Auto against simply using the best single model.
              </p>
              <div className="mt-3">
                <Source href="https://arxiv.org/html/2601.07206">LLMRouterBench, Jan 2026</Source>
              </div>
            </div>
          </Reveal>

          <Reveal className="lg:col-span-2" delay={0.2}>
            <div className="h-full rounded-2xl border border-line bg-surface-2 p-8">
              <p className="text-6xl font-semibold tracking-tighter tabular-nums">
                <CountUp to={80} suffix="%+" duration={1.4} />
              </p>
              <p className="mt-4 text-base leading-snug text-fg">
                of cost-escalation attacks succeed: a phrase in the prompt pushes routers onto expensive models.
              </p>
              <div className="mt-3">
                <Source href="https://arxiv.org/html/2601.21380v1">RerouteGuard, 2026</Source>
              </div>
            </div>
          </Reveal>
        </div>
      </Container>
    </section>
  );
}
