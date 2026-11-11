import { ShareNetwork } from "@phosphor-icons/react";
import { motion, useReducedMotion } from "motion/react";
import type { ReactNode } from "react";
import { useScrollTo } from "../lib/smooth";

export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 font-semibold tracking-tight ${className}`}>
      <ShareNetwork weight="bold" className="size-5 text-accent" aria-hidden />
      NeuroRoute
    </span>
  );
}

type ButtonProps = {
  href: string;
  children: ReactNode;
  variant?: "primary" | "ghost";
  className?: string;
};

/** Pill button. In-page anchors ("#results") scroll smoothly; everything else is a normal link. */
export function Button({ href, children, variant = "primary", className = "" }: ButtonProps) {
  const scrollTo = useScrollTo();
  const base =
    "inline-flex h-11 items-center justify-center gap-2 whitespace-nowrap rounded-full px-5 text-sm font-medium " +
    "transition-[background-color,color,border-color,transform] duration-200 active:scale-[0.98]";
  const look =
    variant === "primary"
      ? "bg-accent text-accent-ink hover:bg-accent-strong"
      : "border border-line bg-bg/60 text-fg backdrop-blur hover:bg-surface-2";
  return (
    <a
      href={href}
      className={`${base} ${look} ${className}`}
      onClick={(e) => {
        if (href.startsWith("#")) {
          e.preventDefault();
          scrollTo(href);
        }
      }}
    >
      {children}
    </a>
  );
}

/** A dark and a light screenshot of the same screen; CSS shows the one matching the theme. */
export function ThemedImage({
  dark,
  light,
  alt,
  width,
  height,
  className = "",
  eager = false,
}: {
  dark: string;
  light: string;
  alt: string;
  width: number;
  height: number;
  className?: string;
  eager?: boolean;
}) {
  const common = { width, height, alt, decoding: "async" as const, loading: eager ? ("eager" as const) : ("lazy" as const) };
  return (
    <>
      <img src={dark} {...common} className={`hidden h-auto w-full dark:block ${className}`} />
      <img src={light} {...common} className={`block h-auto w-full dark:hidden ${className}`} />
    </>
  );
}

/** Fade-and-rise when the element scrolls into view. Static for reduced-motion visitors. */
export function Reveal({
  children,
  delay = 0,
  className = "",
  y = 24,
}: {
  children: ReactNode;
  delay?: number;
  className?: string;
  y?: number;
}) {
  const reduce = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial={reduce ? false : { opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.25 }}
      transition={{ duration: 0.7, delay, ease: [0.16, 1, 0.3, 1] }}
    >
      {children}
    </motion.div>
  );
}

export function Container({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`mx-auto w-full max-w-7xl px-4 sm:px-6 ${className}`}>{children}</div>;
}
