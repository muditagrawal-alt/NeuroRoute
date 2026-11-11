import { ArrowRight } from "@phosphor-icons/react";
import { motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { useRef } from "react";
import playgroundDark from "../assets/console-playground-dark.webp";
import playgroundLight from "../assets/console-playground-light.webp";
import BlurText from "../components/reactbits/BlurText";
import Magnet from "../components/reactbits/Magnet";
import Threads from "../components/reactbits/Threads";
import { Button, ThemedImage } from "../components/ui";
import { links } from "../lib/site";
import { useTheme } from "../lib/theme";

const HEADLINE = "Every request gets its own pathway.";

export default function Hero() {
  const { theme } = useTheme();
  const reduce = useReducedMotion();
  const ref = useRef<HTMLElement>(null);
  // The product shot starts tilted back and settles flat as the visitor scrolls into the story.
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end start"] });
  const rotateX = useTransform(scrollYProgress, [0, 0.6], [16, 0]);
  const y = useTransform(scrollYProgress, [0, 1], [0, -80]);
  const scale = useTransform(scrollYProgress, [0, 0.6], [0.94, 1]);

  return (
    <section ref={ref} id="top" className="relative overflow-hidden">
      {/* Threads: many paths through one space, the product's idea in one picture. */}
      <div aria-hidden className="pointer-events-none absolute inset-0">
        <Threads
          color={theme === "dark" ? "#5c6068" : "#a1a1aa"}
          accentColor={theme === "dark" ? "#c3f25c" : "#4d7c0f"}
          amplitude={1.2}
          distance={0.3}
          lineCount={64}
          angle={18}
          speed={0.45}
          brightness={theme === "dark" ? 1.1 : 1.35}
          opacity={theme === "dark" ? 0.9 : 0.75}
          paused={!!reduce}
        />
        <div className="absolute inset-y-0 left-0 w-full bg-gradient-to-r from-bg via-bg/80 to-transparent lg:w-3/5" />
        <div className="absolute inset-x-0 bottom-0 h-48 bg-gradient-to-b from-transparent to-bg" />
      </div>

      <div className="relative mx-auto grid min-h-[100dvh] max-w-7xl grid-cols-1 items-center gap-14 px-4 pb-20 pt-28 sm:px-6 lg:grid-cols-12 lg:gap-10 lg:pt-24">
        <div className="lg:col-span-6">
          <p className="mb-6 font-mono text-xs uppercase tracking-[0.18em] text-muted">
            OpenAI-compatible inference gateway
          </p>
          <h1 className="sr-only">{HEADLINE}</h1>
          <div aria-hidden>
            <BlurText
              text={HEADLINE}
              animateBy="words"
              direction="top"
              delay={90}
              className="text-5xl font-semibold leading-[1.02] tracking-tighter text-fg md:text-6xl"
            />
          </div>
          <motion.p
            initial={reduce ? false : { opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8, delay: 0.55, ease: [0.16, 1, 0.3, 1] }}
            className="mt-6 max-w-[44ch] text-lg leading-relaxed text-muted"
          >
            NeuroRoute plans the model, tools and checks for every request, then verifies the answer before it
            reaches you.
          </motion.p>
          <motion.div
            initial={reduce ? false : { opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.8, delay: 0.7, ease: [0.16, 1, 0.3, 1] }}
            className="mt-9 flex flex-wrap items-center gap-3"
          >
            <Magnet padding={60} magnetStrength={6} disabled={!!reduce}>
              <Button href={links.console}>
                Open the console <ArrowRight size={16} weight="bold" />
              </Button>
            </Magnet>
            <Button href="#results" variant="ghost">
              See the results
            </Button>
          </motion.div>
        </div>

        <motion.div
          className="lg:col-span-6"
          style={reduce ? undefined : { rotateX, y, scale, transformPerspective: 1400, transformOrigin: "50% 0%" }}
          initial={reduce ? false : { opacity: 0, y: 40 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 1, delay: 0.35, ease: [0.16, 1, 0.3, 1] }}
        >
          <div className="overflow-hidden rounded-2xl border border-line bg-surface shadow-[0_40px_120px_-40px_rgb(0_0_0/0.55)]">
            <ThemedImage
              dark={playgroundDark}
              light={playgroundLight}
              width={1600}
              height={583}
              eager
              alt="The NeuroRoute console routing a maths question: memory estimates the small model is 81% likely to be right, so it runs three samples, checks the arithmetic and asks a verifier from another model family before answering."
            />
          </div>
        </motion.div>
      </div>
    </section>
  );
}
