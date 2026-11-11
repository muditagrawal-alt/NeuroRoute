import { Calculator, Percent, SealCheck, Stack, type Icon } from "@phosphor-icons/react";
import { motion, useInView, useReducedMotion } from "motion/react";
import { useRef, useState } from "react";
import DecryptedText from "../components/reactbits/DecryptedText";
import { Container, Reveal } from "../components/ui";

// A real model answer from the benchmark logs (GSM8K item 11). The last line is wrong: 204 + 160 + 330 = 694.
const WORKING = [
  ["Donuts", "3 dozen × $68", "$204"],
  ["Mini cupcakes", "2 dozen × $80", "$160"],
  ["Mini cheesecakes", "6 dozen × $55", "$330"],
] as const;

const SIGNALS: { icon: Icon; title: string; body: string }[] = [
  { icon: Calculator, title: "Exact arithmetic", body: "Every expression in the working is recomputed. No model call, microseconds." },
  { icon: Percent, title: "Token probabilities", body: "How sure the model was of its final answer. Free on local models." },
  { icon: Stack, title: "Self-consistency", body: "On cheap tiers, three samples have to agree." },
  { icon: SealCheck, title: "Cross-family verifier", body: "A model from a different family grades the answer." },
];

function Working() {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.5 });
  const reduce = useReducedMotion();
  const [fixed, setFixed] = useState(false);
  const showFix = reduce || fixed;

  return (
    <div ref={ref} className="rounded-2xl border border-line bg-surface p-6 md:p-8">
      <p className="text-sm text-muted">
        &ldquo;Toula went to the bakery and bought various types of pastries. She bought 3 dozen donuts which cost $68
        per dozen, 2 dozen mini cupcakes which cost $80 per dozen, and 6 dozen mini cheesecakes for $55 per dozen. How
        much was the total cost?&rdquo;
      </p>
      <div className="mt-6 space-y-3 font-mono text-[15px]">
        {WORKING.map(([item, sum, value], i) => (
          <motion.div
            key={item}
            className="grid grid-cols-[1fr_auto] gap-4 border-b border-line pb-3"
            initial={reduce ? false : { opacity: 0, x: -12 }}
            animate={inView || reduce ? { opacity: 1, x: 0 } : undefined}
            transition={{ duration: 0.5, delay: i * 0.18 }}
          >
            <span className="text-muted">
              {item}: <span className="text-fg">{sum}</span>
            </span>
            <span className="text-fg">{value}</span>
          </motion.div>
        ))}
        <motion.div
          className="grid grid-cols-[1fr_auto] items-baseline gap-4 pt-1"
          initial={reduce ? false : { opacity: 0, x: -12 }}
          animate={inView || reduce ? { opacity: 1, x: 0 } : undefined}
          transition={{ duration: 0.5, delay: 0.6 }}
        >
          <span className="text-fg">Total: $204 + $160 + $330</span>
          <span className="relative inline-flex items-baseline gap-3">
            <span className="relative text-danger">
              $634
              <motion.span
                aria-hidden
                className="absolute inset-x-[-4px] top-1/2 h-[2px] origin-left bg-danger"
                initial={reduce ? false : { scaleX: 0 }}
                animate={inView || reduce ? { scaleX: 1 } : undefined}
                transition={{ duration: 0.45, delay: 1.25, ease: [0.65, 0, 0.35, 1] }}
                onAnimationComplete={() => setFixed(true)}
              />
            </span>
            <span className="min-w-[3.5ch] font-semibold text-accent">
              {showFix ? (
                <DecryptedText text="$694" animateOn="view" characters="0123456789" speed={45} maxIterations={14} />
              ) : (
                <span className="opacity-0">$694</span>
              )}
            </span>
          </span>
        </motion.div>
      </div>
      <motion.p
        className="mt-6 text-sm leading-relaxed text-muted"
        initial={reduce ? false : { opacity: 0 }}
        animate={showFix ? { opacity: 1 } : undefined}
        transition={{ duration: 0.5, delay: 0.5 }}
      >
        <span className="text-fg">204 + 160 + 330 = 694 (not 634).</span> Flagged without a model call, then sent back to
        the same model once with the exact value.
      </motion.p>
    </div>
  );
}

/** Answer checking, shown on a real mistake a model made in our benchmark. */
export default function Checks() {
  return (
    <section aria-labelledby="checks-title" className="relative py-24 md:py-36">
      <Container className="grid grid-cols-1 items-start gap-12 lg:grid-cols-12 lg:gap-16">
        <div className="lg:col-span-5 lg:pt-6">
          <Reveal>
            <h2 id="checks-title" className="text-4xl font-semibold tracking-tighter md:text-5xl">
              It checks the working, not just the answer.
            </h2>
            <p className="mt-5 max-w-[46ch] text-lg leading-relaxed text-muted">
              A real answer a model gave in our benchmark (working condensed, numbers exact). A router that only picks
              models would have returned it.
            </p>
          </Reveal>
          <div className="mt-10 grid grid-cols-1 gap-x-8 gap-y-7 sm:grid-cols-2">
            {SIGNALS.map((s, i) => (
              <Reveal key={s.title} delay={0.08 * i}>
                <div>
                  <s.icon size={20} className="text-accent" />
                  <p className="mt-3 font-medium">{s.title}</p>
                  <p className="mt-1 text-sm leading-relaxed text-muted">{s.body}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
        <Reveal className="lg:col-span-7" delay={0.1}>
          <Working />
        </Reveal>
      </Container>
    </section>
  );
}
