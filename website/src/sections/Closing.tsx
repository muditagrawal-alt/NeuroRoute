import { ArrowRight, ArrowUpRight, GithubLogo } from "@phosphor-icons/react";
import { motion, useReducedMotion } from "motion/react";
import Magnet from "../components/reactbits/Magnet";
import { Button, Container, Logo } from "../components/ui";
import { links, reportUrl } from "../lib/site";

const LINES = ["Plan the pipeline.", "Check the answer.", "Stop when it's enough."];

/** The promise in three lines, revealed one at a time, then the one thing to do next. */
export function Closing() {
  const reduce = useReducedMotion();
  return (
    <section aria-labelledby="closing-title" className="relative overflow-hidden py-32 md:py-48">
      <div
        aria-hidden
        className="pointer-events-none absolute left-1/2 top-1/2 size-[56rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent/[0.07] blur-[140px]"
      />
      <Container className="relative text-center">
        <h2 id="closing-title" className="text-[clamp(2.6rem,7vw,6rem)] font-semibold leading-[1.02] tracking-tighter">
          {LINES.map((line, i) => (
            <motion.span
              key={line}
              className={`block ${i === LINES.length - 1 ? "text-accent" : ""}`}
              initial={reduce ? false : { opacity: 0, y: 40, filter: "blur(10px)" }}
              whileInView={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              viewport={{ once: true, amount: 0.6 }}
              transition={{ duration: 0.9, delay: i * 0.18, ease: [0.16, 1, 0.3, 1] }}
            >
              {line}
            </motion.span>
          ))}
        </h2>
        <motion.div
          className="mt-12 flex flex-wrap items-center justify-center gap-3"
          initial={reduce ? false : { opacity: 0, y: 16 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.7, delay: 0.6 }}
        >
          <Magnet padding={60} magnetStrength={6} disabled={!!reduce}>
            <Button href={links.console}>
              Open the console <ArrowRight size={16} weight="bold" />
            </Button>
          </Magnet>
          <Button href={links.apiDocs} variant="ghost">
            API reference
          </Button>
        </motion.div>
      </Container>
    </section>
  );
}

export function Footer() {
  const items = [
    { href: links.console, label: "Console" },
    { href: links.apiDocs, label: "API reference" },
    { href: reportUrl("local"), label: "Benchmark report" },
  ];
  return (
    <footer className="border-t border-line">
      <Container className="flex flex-col gap-8 py-12 md:flex-row md:items-center md:justify-between">
        <div>
          <Logo />
          <p className="mt-2 max-w-[44ch] text-sm text-muted">
            An OpenAI-compatible inference gateway that plans each request, checks the answer and learns from the result.
          </p>
        </div>
        <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-6 gap-y-3 text-sm">
          {items.map((i) => (
            <a key={i.label} href={i.href} className="inline-flex items-center gap-1 text-muted transition-colors hover:text-fg">
              {i.label} <ArrowUpRight size={13} />
            </a>
          ))}
          {links.github && (
            <a href={links.github} className="inline-flex items-center gap-1.5 text-muted transition-colors hover:text-fg">
              <GithubLogo size={16} /> GitHub
            </a>
          )}
        </nav>
      </Container>
    </footer>
  );
}
