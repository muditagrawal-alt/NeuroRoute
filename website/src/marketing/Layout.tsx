import { GithubLogo, List, Moon, Sun, X } from "@phosphor-icons/react";
import { AnimatePresence, motion, useScroll, useSpring } from "motion/react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { Container, cx, LinkButton, Logo } from "../components/ui";
import { useAuth } from "../lib/auth";
import { links } from "../lib/site";
import { SmoothScroll } from "../lib/smooth";
import { useTheme } from "../lib/theme";

const NAV = [
  { to: "/platform", label: "Platform" },
  { to: "/benchmarks", label: "Benchmarks" },
  { to: "/security", label: "Security" },
  { to: "/developers", label: "Developers" },
];

function Header() {
  const { user } = useAuth();
  const { theme, toggle } = useTheme();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const { scrollYProgress } = useScroll();
  const progress = useSpring(scrollYProgress, { stiffness: 160, damping: 32, mass: 0.3 });
  useEffect(() => setOpen(false), [pathname]);

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-bg">
      <Container className="flex h-16 items-center justify-between">
        <div className="flex items-center gap-10">
          <Link to="/" aria-label="NeuroRoute home"><Logo /></Link>
          <nav aria-label="Main" className="hidden items-center gap-7 md:flex">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} className={({ isActive }) => cx("text-sm transition-colors hover:text-fg", isActive ? "text-fg" : "text-muted")}>
                {n.label}
              </NavLink>
            ))}
          </nav>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={toggle} aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            className="inline-flex size-10 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg">
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </button>
          {user ? (
            <LinkButton to="/app" className="max-sm:hidden">Open console</LinkButton>
          ) : (
            <>
              <LinkButton to="/login" variant="ghost" className="max-sm:hidden">Sign in</LinkButton>
              <LinkButton to="/signup" className="max-sm:hidden">Start free</LinkButton>
            </>
          )}
          <button type="button" className="inline-flex size-10 items-center justify-center rounded-md text-fg hover:bg-surface-2 md:hidden"
            aria-expanded={open} aria-label="Menu" onClick={() => setOpen((v) => !v)}>
            {open ? <X size={20} /> : <List size={20} />}
          </button>
        </div>
      </Container>
      <motion.div aria-hidden className="absolute inset-x-0 bottom-[-1px] h-px origin-left bg-accent" style={{ scaleX: progress }} />
      <AnimatePresence>
        {open && (
          <motion.nav aria-label="Mobile" initial={{ height: 0 }} animate={{ height: "auto" }} exit={{ height: 0 }} className="overflow-hidden border-t border-line bg-bg md:hidden">
            <Container className="grid gap-1 py-4">
              {NAV.map((n) => <Link key={n.to} to={n.to} className="rounded-md px-2 py-3 text-base hover:bg-surface-2">{n.label}</Link>)}
              <div className="mt-3 grid grid-cols-2 gap-2">
                {user ? <LinkButton to="/app" className="col-span-2">Open console</LinkButton> : (<><LinkButton to="/login" variant="secondary">Sign in</LinkButton><LinkButton to="/signup">Start free</LinkButton></>)}
              </div>
            </Container>
          </motion.nav>
        )}
      </AnimatePresence>
    </header>
  );
}

function Footer() {
  const cols = [
    { title: "Product", items: [["Platform", "/platform"], ["Benchmarks", "/benchmarks"], ["Security", "/security"]] },
    { title: "Build", items: [["Quickstart", "/developers"], ["API reference", links.apiDocs], ["Console", "/app"]] },
    { title: "Account", items: [["Sign in", "/login"], ["Create account", "/signup"]] },
  ];
  return (
    <footer className="border-t border-line">
      <Container className="grid grid-cols-1 gap-10 py-14 md:grid-cols-12">
        <div className="md:col-span-5">
          <Logo />
          <p className="mt-4 max-w-[40ch] text-sm leading-relaxed text-muted">
            The inference gateway that plans each request, checks the answer, and spends more compute only when it pays off.
          </p>
          {links.github && <a href={links.github} className="mt-5 inline-flex items-center gap-2 text-sm text-muted hover:text-fg"><GithubLogo size={16} /> GitHub</a>}
        </div>
        {cols.map((c) => (
          <nav key={c.title} aria-label={c.title} className="md:col-span-2">
            <p className="text-sm font-medium">{c.title}</p>
            <ul className="mt-4 grid gap-3 text-sm text-muted">
              {c.items.map(([label, to]) => (
                <li key={label}>{to === "/docs" ? <a href={to} className="hover:text-fg">{label}</a> : <Link to={to} className="hover:text-fg">{label}</Link>}</li>
              ))}
            </ul>
          </nav>
        ))}
      </Container>
    </footer>
  );
}

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return null;
}

export default function MarketingLayout() {
  return (
    <SmoothScroll>
      <ScrollToTop />
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-accent focus:px-4 focus:py-2 focus:text-accent-ink">Skip to content</a>
      <Header />
      <main id="main"><Outlet /></main>
      <Footer />
    </SmoothScroll>
  );
}
