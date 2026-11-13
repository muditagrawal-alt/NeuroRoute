import { ArrowRight } from "@phosphor-icons/react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";
import PathwayGraph from "../components/PathwayGraph";
import DotGrid from "../components/reactbits/DotGrid";
import SplitText from "../components/reactbits/SplitText";
import TextType from "../components/reactbits/TextType";
import { Container, cx, LinkButton } from "../components/ui";
import { useAuth } from "../lib/auth";
import { useTheme } from "../lib/theme";
import { demoAt, DEMOS } from "./demo";

/** Replays real traces: the prompt is typed, the plan appears, then each step lands in turn. */
function LiveDemo() {
  const reduce = useReducedMotion();
  const [idx, setIdx] = useState(0);
  const [n, setN] = useState(reduce ? 99 : -2); // -2 typing, -1 planning, 0.. steps arrived
  const [auto, setAuto] = useState(!reduce);
  const demo = DEMOS[idx];

  useEffect(() => {
    if (reduce) return;
    const total = demo.final.steps.length;
    const wait = n === -2 ? 600 + demo.prompt.length * 22 : n === -1 ? 500 : n < total ? 520 : 3600;
    const t = setTimeout(() => {
      if (n < total) setN(n + 1);
      else if (auto) { setIdx((i) => (i + 1) % DEMOS.length); setN(-2); }
    }, wait);
    return () => clearTimeout(t);
  }, [n, idx, auto, reduce, demo]);

  const pick = (i: number) => { setAuto(false); setIdx(i); setN(reduce ? 99 : -2); };
  const state = demoAt(demo, n);
  const done = n >= demo.final.steps.length;

  return (
    <div className="overflow-hidden rounded-lg border border-line-strong bg-surface">
      <div role="tablist" aria-label="Example requests" className="flex overflow-x-auto border-b border-line">
        {DEMOS.map((d, i) => (
          <button key={d.label} role="tab" aria-selected={i === idx} onClick={() => pick(i)}
            className={cx("relative h-11 shrink-0 px-4 text-[13px] transition-colors", i === idx ? "text-fg" : "text-muted hover:text-fg")}>
            {d.label}
            {i === idx && <motion.span layoutId="demo-tab" className="absolute inset-x-0 bottom-0 h-0.5 bg-accent" />}
          </button>
        ))}
      </div>
      <div className="border-b border-line px-5 py-4">
        <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">Request</p>
        <p className="mt-2 min-h-[3.2em] text-[15px] leading-relaxed">
          {reduce ? demo.prompt : <TextType key={idx} text={demo.prompt} typingSpeed={22} loop={false} showCursor={n === -2} cursorStyle="bar" cursorColor="var(--accent)" />}
        </p>
      </div>
      <div className="overflow-x-auto px-5 py-4"><PathwayGraph state={state} /></div>
      <div className="flex min-h-14 items-center justify-between gap-4 border-t border-line px-5 py-3 text-[13px]">
        <AnimatePresence mode="wait">
          <motion.p key={done ? `${idx}-done` : `${idx}-run`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="text-muted">
            {done ? demo.note : n === -2 ? "Receiving request" : n === -1 ? "Planning the pathway" : "Running"}
          </motion.p>
        </AnimatePresence>
        <p className="shrink-0 font-mono text-xs text-muted">{done ? `${demo.total} total` : ""}</p>
      </div>
    </div>
  );
}

export default function Hero() {
  const { theme } = useTheme();
  const { user } = useAuth();
  const reduce = useReducedMotion();
  return (
    <section className="relative overflow-hidden border-b border-line">
      <div aria-hidden className="absolute inset-0 opacity-70">
        <DotGrid dotSize={2} gap={26} baseColor={theme === "dark" ? "#2a2a27" : "#cfcfc9"} activeColor={theme === "dark" ? "#ff6b3d" : "#e8551f"}
          proximity={130} glow={0} fade={0} paused={!!reduce} />
      </div>
      <Container className="relative grid grid-cols-1 min-h-[calc(100dvh-4rem)] items-center gap-12 py-16 lg:grid-cols-12 lg:gap-10 lg:py-20">
        <div className="lg:col-span-6">
          <p className="mb-5 font-mono text-xs uppercase tracking-[0.14em] text-accent-text">Inference gateway</p>
          <h1 className="sr-only">Stop sending every request to your biggest model.</h1>
          <div aria-hidden className="text-[clamp(2.2rem,3.7vw,3.3rem)] font-semibold leading-[1.03] tracking-[-0.035em]">
            <SplitText text="Stop sending every request to your biggest model." splitType="words" delay={45} duration={0.7} ease="power3.out"
              from={{ opacity: 0, y: 28 }} to={{ opacity: 1, y: 0 }} textAlign="left" tag="p" trigger="load" />
          </div>
          <motion.p initial={reduce ? false : { opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.6, duration: 0.6 }}
            className="mt-6 max-w-[46ch] text-lg leading-relaxed text-muted">
            NeuroRoute plans a pathway for each request, checks the answer, and escalates only when it pays off. One line to adopt.
          </motion.p>
          <motion.div initial={reduce ? false : { opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.75, duration: 0.6 }} className="mt-9 flex flex-wrap gap-3">
            <LinkButton to={user ? "/app" : "/signup"} size="lg">{user ? "Open console" : "Start free"} <ArrowRight size={16} weight="bold" /></LinkButton>
            <LinkButton to="/benchmarks" variant="secondary" size="lg">See the benchmarks</LinkButton>
          </motion.div>
        </div>
        <motion.div className="lg:col-span-6" initial={reduce ? false : { opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3, duration: 0.8, ease: [0.16, 1, 0.3, 1] }}>
          <LiveDemo />
        </motion.div>
      </Container>
    </section>
  );
}
