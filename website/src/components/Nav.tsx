import { Moon, Sun } from "@phosphor-icons/react";
import { motion, useMotionValueEvent, useScroll, useSpring } from "motion/react";
import { useState } from "react";
import { links } from "../lib/site";
import { useScrollTo } from "../lib/smooth";
import { useTheme } from "../lib/theme";
import { Button, Logo } from "./ui";

const SECTIONS = [
  { href: "#how", label: "How it works" },
  { href: "#results", label: "Results" },
  { href: "#compare", label: "Compare" },
  { href: "#run", label: "Run it" },
];

export default function Nav() {
  const { scrollY, scrollYProgress } = useScroll();
  const [solid, setSolid] = useState(false);
  // Only re-render when crossing the threshold, not on every scroll frame.
  useMotionValueEvent(scrollY, "change", (y) => {
    const next = y > 24;
    if (next !== solid) setSolid(next);
  });
  const progress = useSpring(scrollYProgress, { stiffness: 140, damping: 30, mass: 0.3 });
  const scrollTo = useScrollTo();
  const { theme, toggle } = useTheme();

  return (
    <>
      <motion.div
        aria-hidden
        className="fixed inset-x-0 top-0 z-50 h-[2px] origin-left bg-accent"
        style={{ scaleX: progress }}
      />
      <header className="fixed inset-x-0 top-3 z-40 px-3 sm:px-4">
        <nav
          aria-label="Main"
          className={`mx-auto flex h-14 max-w-6xl items-center justify-between rounded-full border pl-5 pr-2 transition-[background-color,border-color,box-shadow] duration-300 ${
            solid
              ? "border-line bg-bg/75 shadow-[0_10px_30px_-18px_rgb(0_0_0/0.45)] backdrop-blur-xl"
              : "border-transparent bg-transparent"
          }`}
        >
          <a
            href="#top"
            onClick={(e) => {
              e.preventDefault();
              scrollTo("#top");
            }}
            aria-label="NeuroRoute, back to top"
          >
            <Logo />
          </a>
          <ul className="hidden items-center gap-1 md:flex">
            {SECTIONS.map((s) => (
              <li key={s.href}>
                <a
                  href={s.href}
                  onClick={(e) => {
                    e.preventDefault();
                    scrollTo(s.href);
                  }}
                  className="rounded-full px-3 py-2 text-sm text-muted transition-colors hover:text-fg"
                >
                  {s.label}
                </a>
              </li>
            ))}
          </ul>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={toggle}
              aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
              className="inline-flex size-10 items-center justify-center rounded-full text-muted transition-colors hover:bg-surface-2 hover:text-fg"
            >
              {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <Button href={links.console} className="h-10">
              Open the console
            </Button>
          </div>
        </nav>
      </header>
    </>
  );
}
