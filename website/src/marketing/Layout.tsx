import { ArrowRight, ArrowUp, ArrowUpRight, Compass, GithubLogo, List, Moon, Sun, X } from "@phosphor-icons/react";
import { AnimatePresence, motion, useMotionValueEvent, useReducedMotion, useScroll, useSpring } from "motion/react";
import { useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router";
import { Toaster } from "sonner";
import { Container, cx, LinkButton, Logo, LogoMark } from "../components/ui";
import { useAuth } from "../lib/auth";
import { links } from "../lib/site";
import { SmoothScroll, useScrollTo } from "../lib/smooth";
import { useTheme } from "../lib/theme";
import CatButton from "./cat/CatButton";
import SiteTour, { siteTourSeen } from "./SiteTour";

const NAV = [
  { to: "/#cap-title", label: "Platform" },
  { to: "/#how", label: "How it works" },
  { to: "/#proof-title", label: "Benchmarks" },
  { to: "/#guard-title", label: "Security" },
  { to: "/#adopt-title", label: "Developers" },
];

const EASE = [0.16, 1, 0.3, 1] as const;

/** The logo always leads back to the top of the home page. */
function HomeLink({ className = "" }: { className?: string }) {
  const { pathname } = useLocation();
  return (
    <Link to="/" aria-label="NeuroRoute home" className={cx("group rounded-md", className)}
      onClick={(e) => { if (pathname === "/") { e.preventDefault(); window.scrollTo({ top: 0, behavior: "smooth" }); } }}>
      <Logo />
    </Link>
  );
}

/** A fixed bar that stays in view, narrows after scrolling, and highlights the hovered section link. */
function Header({ onTour }: { onTour: () => void }) {
  const { user } = useAuth();
  const { theme, toggle } = useTheme();
  const reduce = useReducedMotion();
  const [open, setOpen] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  const [scrolled, setScrolled] = useState(false);
  const { pathname, hash } = useLocation();
  const { scrollY, scrollYProgress } = useScroll();
  const progress = useSpring(scrollYProgress, { stiffness: 160, damping: 32, mass: 0.3 });
  useMotionValueEvent(scrollY, "change", (y) => {
    setScrolled(y > 24);
  });
  useEffect(() => setOpen(false), [pathname]);

  return (
    <header className="pointer-events-none fixed inset-x-0 top-0 z-30 px-3 pt-3 sm:px-5">
      <motion.div
        initial={reduce ? false : { y: -96, opacity: 0 }}
        animate={{ y: 0, opacity: 1, maxWidth: scrolled ? 920 : 1240 }}
        transition={{ type: "spring", stiffness: 260, damping: 30 }}
        className="pointer-events-auto relative mx-auto overflow-hidden rounded-xl border border-line-strong bg-surface shadow-[0_10px_30px_rgb(0_0_0/0.16)]"
      >
        <div className="flex h-14 items-center justify-between gap-4 pl-4 pr-2">
          <div className="flex items-center gap-6">
            <HomeLink />
            <nav data-tour="site-nav" aria-label="Main" className="hidden items-center md:flex" onMouseLeave={() => setHover(null)}>
              {NAV.map((n) => (
                <Link key={n.to} to={n.to} onMouseEnter={() => setHover(n.to)} onFocus={() => setHover(n.to)} onBlur={() => setHover(null)}
                  className={cx("relative px-3 py-2 text-sm transition-colors", hash === n.to.slice(1) || hover === n.to ? "text-fg" : "text-muted")}>
                  {hover === n.to && <motion.span layoutId="nav-hover" className="absolute inset-0 rounded-md bg-surface-2" transition={{ type: "spring", stiffness: 500, damping: 38 }} />}
                  <span className="relative">{n.label}</span>
                  {hash === n.to.slice(1) && <motion.span layoutId="nav-active" className="absolute inset-x-3 -bottom-px h-0.5 bg-accent" />}
                </Link>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-1.5">
            <button type="button" onClick={onTour} aria-label="Take website tour" title="Take the guided tour"
              className="press inline-flex h-10 items-center gap-1.5 rounded-md px-2.5 text-sm text-muted hover:bg-surface-2 hover:text-fg">
              <Compass size={17} />
              <span className="max-lg:hidden">Tour</span>
            </button>
            <button type="button" onClick={toggle} aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
              className="press inline-flex size-10 items-center justify-center overflow-hidden rounded-md text-muted hover:bg-surface-2 hover:text-fg">
              <AnimatePresence mode="wait" initial={false}>
                <motion.span key={theme} initial={{ rotate: -90, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }} exit={{ rotate: 90, opacity: 0 }} transition={{ duration: 0.18 }}>
                  {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
                </motion.span>
              </AnimatePresence>
            </button>
            <div data-tour="site-auth" className="flex items-center gap-1.5 max-sm:hidden">
              {user ? (
                <LinkButton to="/app">Open console</LinkButton>
              ) : (
                <>
                  <LinkButton to="/login" variant="ghost">Sign in</LinkButton>
                  <LinkButton to="/signup">Start free</LinkButton>
                </>
              )}
            </div>
            <button type="button" className="press inline-flex size-10 items-center justify-center rounded-md text-fg hover:bg-surface-2 md:hidden"
              aria-expanded={open} aria-label="Menu" onClick={() => setOpen((v) => !v)}>
              {open ? <X size={20} /> : <List size={20} />}
            </button>
          </div>
        </div>
        <AnimatePresence>
          {open && (
            <motion.nav aria-label="Mobile" initial={{ height: 0 }} animate={{ height: "auto" }} exit={{ height: 0 }} transition={{ duration: 0.35, ease: EASE }} className="overflow-hidden border-t border-line md:hidden">
              <div className="grid gap-1 p-3">
                {NAV.map((n, i) => (
                  <motion.div key={n.to} initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.05 + i * 0.05, duration: 0.3, ease: EASE }}>
                    <Link to={n.to} onClick={() => setOpen(false)} className="block rounded-md px-3 py-3 text-base hover:bg-surface-2">{n.label}</Link>
                  </motion.div>
                ))}
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {user ? <LinkButton to="/app" className="col-span-2">Open console</LinkButton> : (<><LinkButton to="/login" variant="secondary">Sign in</LinkButton><LinkButton to="/signup">Start free</LinkButton></>)}
                </div>
              </div>
            </motion.nav>
          )}
        </AnimatePresence>
        <motion.div aria-hidden className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-accent" style={{ scaleX: progress }} />
      </motion.div>
    </header>
  );
}

/** The page slides up off the footer, which waits underneath (desktop). Its columns rise in one by one and
 *  the mark redraws its route each time the footer comes into view. */
function Footer({ onTour }: { onTour: () => void }) {
  const { profile } = useAuth();
  const reduce = useReducedMotion();
  const cols = [
    { title: "Product", items: [["Platform", "/platform"], ["Benchmarks", "/benchmarks"], ["Security", "/security"]] },
    { title: "Build", items: [["Quickstart", "/developers"], ["API reference", links.apiDocs], ["Console", "/app"]] },
    { title: "Account", items: [["Sign in", "/login"], ["Create account", "/signup"]] },
  ];
  const rise = { hidden: reduce ? { opacity: 1 } : { opacity: 0, y: 24 }, show: { opacity: 1, y: 0, transition: { duration: 0.6, ease: EASE } } };
  return (
    <footer className="bg-bg md:sticky md:bottom-0 md:z-0">
      <motion.div initial="hidden" whileInView="show" viewport={{ amount: 0.35 }} variants={{ show: { transition: { staggerChildren: 0.08 } } }}>
        <Container className="grid grid-cols-1 gap-10 pb-10 pt-16 md:grid-cols-12">
          <motion.div variants={rise} className="md:col-span-5">
            <FooterMark />
            <p className="mt-5 max-w-[40ch] text-sm leading-relaxed text-muted">
              The inference gateway that plans each request, checks the answer, and spends more compute only when it pays off.
            </p>
            {links.github && <a href={links.github} className="mt-5 inline-flex items-center gap-2 text-sm text-muted hover:text-fg"><GithubLogo size={16} /> <span className="link-wipe">GitHub</span></a>}
          </motion.div>
          {cols.map((c) => (
            <motion.nav key={c.title} variants={rise} aria-label={c.title} className="md:col-span-2">
              <p className="font-mono text-xs uppercase tracking-[0.08em] text-muted">{c.title}</p>
              <ul className="mt-4 grid gap-3 text-sm">
                {c.items.map(([label, to]) => (
                  <li key={label}>
                    {to === "/docs"
                      ? <a href={to} className="group inline-flex items-center gap-1.5"><span className="link-wipe">{label}</span><ArrowUpRight size={13} className="text-muted transition-transform duration-300 group-hover:-translate-y-0.5 group-hover:translate-x-0.5" /></a>
                      : <Link to={to} className="group inline-flex items-center gap-1.5"><span className="link-wipe">{label}</span><ArrowRight size={13} className="-translate-x-1 text-accent-text opacity-0 transition duration-300 group-hover:translate-x-0 group-hover:opacity-100" /></Link>}
                  </li>
                ))}
              </ul>
            </motion.nav>
          ))}
        </Container>
        <Container>
          <motion.div variants={rise} className="flex flex-wrap items-center justify-between gap-4 border-t border-line py-5 text-sm text-muted">
            <p>&copy; {new Date().getFullYear()} NeuroRoute{profile && <span className="ml-3 font-mono text-xs">gateway online · {profile} profile</span>}</p>
            <div className="flex items-center gap-5">
              <button type="button" onClick={onTour} className="inline-flex items-center gap-1.5 hover:text-fg">
                <Compass size={15} className="text-accent-text" /> Website tour
              </button>
              <button type="button" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })} className="group inline-flex items-center gap-2 hover:text-fg">
                <span className="link-wipe">Back to top</span>
                <span className="relative inline-flex size-7 items-center justify-center overflow-hidden rounded-md border border-line-strong"><ArrowUp size={14} className="transition-transform duration-300 group-hover:-translate-y-6" /><ArrowUp size={14} className="absolute translate-y-6 text-accent-text transition-transform duration-300 group-hover:translate-y-0" /></span>
              </button>
            </div>
          </motion.div>
        </Container>
      </motion.div>
    </footer>
  );
}

/** The mark at footer size. */
function FooterMark() {
  return (
    <HomeLinkBare>
      <LogoMark size={52} />
      <span className="text-2xl font-semibold tracking-[-0.03em]">NeuroRoute</span>
    </HomeLinkBare>
  );
}

function HomeLinkBare({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation();
  return (
    <Link to="/" aria-label="NeuroRoute home" className="group inline-flex items-center gap-3"
      onClick={(e) => { if (pathname === "/") { e.preventDefault(); window.scrollTo({ top: 0, behavior: "smooth" }); } }}>{children}</Link>
  );
}

function ScrollToTop() {
  const { pathname, hash } = useLocation();
  const scrollTo = useScrollTo();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  useEffect(() => {
    if (!hash) return;
    const target = `#${decodeURIComponent(hash.slice(1))}`;
    requestAnimationFrame(() => scrollTo(target));
  }, [hash, scrollTo]);
  return null;
}

export default function MarketingLayout() {
  const { theme } = useTheme();
  const { pathname } = useLocation();
  const [tour, setTour] = useState(false);

  useEffect(() => {
    if (pathname !== "/" || siteTourSeen()) return;
    const t = setTimeout(() => setTour(true), 1100);
    return () => clearTimeout(t);
  }, [pathname]);

  return (
    <SmoothScroll>
      <ScrollToTop />
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-accent focus:px-4 focus:py-2 focus:text-accent-ink">Skip to content</a>
      <Header onTour={() => setTour(true)} />
      {/* The page sits above the footer and slides off it; pt-[76px] clears the floating bar. */}
      <main id="main" className="relative z-10 bg-bg pt-[76px]"><Outlet /></main>
      <Footer onTour={() => setTour(true)} />
      <CatButton />
      <SiteTour open={tour} onClose={() => setTour(false)} />
      <Toaster theme={theme} position="bottom-right" toastOptions={{ style: { borderRadius: 12, border: "1px solid var(--line-strong)", background: "var(--surface)", color: "var(--fg)", boxShadow: "none" } }} />
    </SmoothScroll>
  );
}
