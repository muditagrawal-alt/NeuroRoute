import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { ChartLineUp, Flask, Gauge, House, Key, ListMagnifyingGlass, MagnifyingGlass, Moon, Plugs, ShieldCheck, SidebarSimple, SignOut, Sun, TerminalWindow, User as UserIcon, type Icon } from "@phosphor-icons/react";
import { Command } from "cmdk";
import { AnimatePresence, motion } from "motion/react";
import { Suspense, useEffect, useState } from "react";
import { Link, Navigate, NavLink, useLocation, useNavigate, useOutlet } from "react-router";
import { Toaster } from "sonner";
import { cx, LogoMark } from "../components/ui";
import { useAuth } from "../lib/auth";
import { useTheme } from "../lib/theme";
import { LiveProvider, useLive } from "./live";

const NAV: { to: string; label: string; icon: Icon; end?: boolean }[] = [
  { to: "/app", label: "Overview", icon: Gauge, end: true },
  { to: "/app/playground", label: "Playground", icon: TerminalWindow },
  { to: "/app/traces", label: "Traces", icon: ListMagnifyingGlass },
  { to: "/app/benchmarks", label: "Benchmarks", icon: ChartLineUp },
  { to: "/app/providers", label: "Providers", icon: Plugs },
  { to: "/app/keys", label: "API keys", icon: Key },
  { to: "/app/settings", label: "Settings", icon: UserIcon },
];
const ADMIN_NAV: (typeof NAV)[number] = { to: "/app/admin", label: "Admin", icon: ShieldCheck };

/** Console pages for this account; admins get the Admin page as well. */
function useNav() {
  const { user } = useAuth();
  return user?.role === "admin" ? [...NAV, ADMIN_NAV] : NAV;
}

function Palette({ open, setOpen }: { open: boolean; setOpen: (v: boolean) => void }) {
  const nav = useNavigate();
  const NAV = useNav();
  const { toggle } = useTheme();
  const go = (to: string) => { setOpen(false); nav(to); };
  return (
    <Command.Dialog open={open} onOpenChange={setOpen} label="Command menu"
      overlayClassName="fixed inset-0 z-50 bg-black/50"
      contentClassName="fixed left-1/2 top-[18vh] z-50 w-[min(560px,92vw)] -translate-x-1/2 overflow-hidden rounded-lg border border-line-strong bg-surface shadow-[0_24px_60px_rgb(0_0_0/0.35)]">
      <Command.Input placeholder="Go to a page or run a command" className="h-12 w-full border-b border-line bg-transparent px-4 text-sm outline-none placeholder:text-muted" />
      <Command.List className="max-h-80 overflow-y-auto p-2 text-sm">
        <Command.Empty className="px-3 py-6 text-center text-muted">Nothing matches.</Command.Empty>
        <Command.Group heading="Pages" className="[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-muted">
          {NAV.map((n) => (
            <Command.Item key={n.to} onSelect={() => go(n.to)} className="flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 data-[selected=true]:bg-surface-2"><n.icon size={16} className="text-muted" />{n.label}</Command.Item>
          ))}
        </Command.Group>
        <Command.Group heading="Actions" className="[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-muted">
          <Command.Item onSelect={() => { toggle(); setOpen(false); }} className="flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 data-[selected=true]:bg-surface-2"><Moon size={16} className="text-muted" />Switch theme</Command.Item>
          <Command.Item onSelect={() => go("/app/keys?new=1")} className="flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 data-[selected=true]:bg-surface-2"><Key size={16} className="text-muted" />Create an API key</Command.Item>
          <Command.Item onSelect={() => go("/developers")} className="flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 data-[selected=true]:bg-surface-2"><Flask size={16} className="text-muted" />Open the quickstart</Command.Item>
        </Command.Group>
      </Command.List>
    </Command.Dialog>
  );
}

function TopBar({ onSearch, onMenu }: { onSearch: () => void; onMenu: () => void }) {
  const NAV = useNav();
  const { user, profile, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const { connected } = useLive();
  const nav = useNavigate();
  const { pathname } = useLocation();
  const here = NAV.find((n) => (n.end ? pathname === n.to : pathname.startsWith(n.to)))?.label ?? "Console";
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-4 border-b border-line bg-bg px-5">
      <div className="flex items-center gap-3 text-sm">
        <button type="button" onClick={onMenu} aria-label="Open navigation" className="group press -ml-1.5 inline-flex items-center gap-2 rounded-md p-1.5 text-[15px] font-semibold tracking-tight hover:bg-surface-2 lg:hidden"><LogoMark size={24} /> NeuroRoute</button>
        <span className="hidden text-muted lg:inline">Console</span><span className="hidden text-muted lg:inline">/</span>
        <span className="hidden font-medium lg:inline">{here}</span>
      </div>
      <div className="flex items-center gap-2">
        <span className="hidden items-center gap-2 rounded-md border border-line px-2.5 py-1 font-mono text-xs text-muted sm:inline-flex" title={connected ? "Receiving live events" : "Reconnecting to the event stream"}>
          <span className={cx("size-1.5 rounded-full", connected ? "bg-ok" : "bg-warn pulse")} />{profile ?? "…"} · {connected ? "live" : "reconnecting"}
        </span>
        <button type="button" onClick={onSearch} className="press hidden h-9 items-center gap-2 rounded-md border border-line px-3 text-sm text-muted hover:bg-surface-2 sm:inline-flex">
          <MagnifyingGlass size={15} /> Search <kbd className="ml-3 font-mono text-[11px]">⌘K</kbd>
        </button>
        <button type="button" onClick={toggle} aria-label="Switch theme" className="press inline-flex size-9 items-center justify-center overflow-hidden rounded-md text-muted hover:bg-surface-2 hover:text-fg"><AnimatePresence mode="wait" initial={false}><motion.span key={theme} initial={{ rotate: -90, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }} exit={{ rotate: 90, opacity: 0 }} transition={{ duration: 0.18 }}>{theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}</motion.span></AnimatePresence></button>
        <Dropdown.Root>
          <Dropdown.Trigger className="press inline-flex size-9 items-center justify-center rounded-md bg-surface-2 text-sm font-medium uppercase" aria-label="Account menu">{(user?.name || user?.email || "?")[0]}</Dropdown.Trigger>
          <Dropdown.Portal>
            <Dropdown.Content align="end" sideOffset={6} className="z-50 w-60 rounded-lg border border-line-strong bg-surface p-1 text-sm shadow-[0_16px_40px_rgb(0_0_0/0.25)]">
              <div className="border-b border-line px-3 py-2.5"><p className="truncate font-medium">{user?.name}</p><p className="truncate text-muted">{user?.email}</p></div>
              <Dropdown.Item onSelect={() => nav("/app/settings")} className="mt-1 flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 outline-none data-[highlighted]:bg-surface-2"><UserIcon size={15} /> Settings</Dropdown.Item>
              <Dropdown.Item onSelect={() => nav("/")} className="flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 outline-none data-[highlighted]:bg-surface-2"><House size={15} /> Website</Dropdown.Item>
              <Dropdown.Item onSelect={async () => { await logout(); nav("/"); }} className="flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 outline-none data-[highlighted]:bg-surface-2"><SignOut size={15} /> Sign out</Dropdown.Item>
            </Dropdown.Content>
          </Dropdown.Portal>
        </Dropdown.Root>
      </div>
    </header>
  );
}

const SPRING = { type: "spring", stiffness: 420, damping: 38 } as const;

/** Navigation list shared by the docked sidebar and the mobile drawer. Items slide in one after another;
 *  the accent marker glides between pages; in the collapsed rail only the icons remain. */
function NavList({ collapsed, onGo, id }: { collapsed: boolean; onGo?: () => void; id: string }) {
  const NAV = useNav();
  return (
    <nav aria-label="Console" className="grid gap-0.5 p-3">
      {NAV.map((n, i) => (
        <motion.div key={n.to} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.04 * i, duration: 0.3, ease: [0.16, 1, 0.3, 1] }}>
          <NavLink to={n.to} end={n.end} onClick={onGo} title={collapsed ? n.label : undefined} aria-label={n.label}
            className={({ isActive }) => cx("group relative flex h-9 items-center gap-3 overflow-hidden whitespace-nowrap rounded-md px-[11px] text-sm transition-colors", isActive ? "text-fg" : "text-muted hover:text-fg")}>
            {({ isActive }) => (<>
              {isActive && <motion.span layoutId={`${id}-bg`} className="absolute inset-0 rounded-md bg-surface-2" transition={SPRING} />}
              {isActive && <motion.span layoutId={`${id}-bar`} className="absolute inset-y-1.5 left-0 w-0.5 bg-accent" transition={SPRING} />}
              <n.icon size={18} weight={isActive ? "fill" : "regular"} className={cx("relative shrink-0 transition-transform duration-200 group-hover:scale-110 group-active:scale-90", isActive && "text-accent-text")} />
              <motion.span animate={{ opacity: collapsed ? 0 : 1, x: collapsed ? -6 : 0 }} transition={{ duration: 0.18 }} className="relative">{n.label}</motion.span>
            </>)}
          </NavLink>
        </motion.div>
      ))}
    </nav>
  );
}

/** The page this <main> was created for. While a page fades out it must keep showing itself: a plain
 *  <Outlet /> would swap in the next page inside the exiting element, whose new animated children never
 *  report "exit finished", leaving the console blank. */
function FrozenOutlet() {
  const outlet = useOutlet();
  const [frozen] = useState(outlet);
  return frozen;
}

export default function AppLayout() {
  const { user, loading } = useAuth();
  const { theme } = useTheme();
  const location = useLocation();
  const [palette, setPalette] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [collapsed, setCollapsed] = useState(() => { try { return localStorage.getItem("nr-sidebar") === "collapsed"; } catch { return false; } });
  const toggleSidebar = () => setCollapsed((v) => { try { localStorage.setItem("nr-sidebar", v ? "open" : "collapsed"); } catch { /* private window */ } return !v; });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey)) return;
      if (e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((v) => !v); }
      if (e.key.toLowerCase() === "b") { e.preventDefault(); toggleSidebar(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => setDrawer(false), [location.pathname]);
  if (loading) return <div className="grid min-h-[100dvh] place-items-center text-muted"><LogoMark size={40} /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (location.pathname.startsWith("/app/admin") && user.role !== "admin") return <Navigate to="/app" replace />;

  return (
    <LiveProvider>
      <div className="flex min-h-[100dvh]">
        <motion.aside initial={false} animate={{ width: collapsed ? 64 : 232 }} transition={SPRING} className="sticky top-0 hidden h-[100dvh] shrink-0 flex-col overflow-hidden border-r border-line bg-bg lg:flex">
          <button type="button" onClick={toggleSidebar} aria-expanded={!collapsed} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} title={collapsed ? "Expand sidebar (⌘B)" : "Collapse sidebar (⌘B)"}
            className="group flex h-14 w-full shrink-0 items-center gap-2 whitespace-nowrap border-b border-line px-5 text-left text-[15px] font-semibold tracking-tight transition-colors hover:bg-surface-2">
            <motion.span whileTap={{ scale: 0.85, rotate: -8 }} transition={{ type: "spring", stiffness: 600, damping: 20 }} className="inline-flex"><LogoMark size={24} /></motion.span>
            <motion.span animate={{ opacity: collapsed ? 0 : 1, x: collapsed ? -6 : 0 }} transition={{ duration: 0.18 }} className="flex flex-1 items-center justify-between">NeuroRoute<SidebarSimple size={16} className="text-muted opacity-0 transition-opacity group-hover:opacity-100" /></motion.span>
          </button>
          <NavList collapsed={collapsed} id="side" />
          <motion.div animate={{ opacity: collapsed ? 0 : 1 }} transition={{ duration: 0.15 }} className={cx("mt-auto whitespace-nowrap border-t border-line p-4 text-xs text-muted", collapsed && "pointer-events-none")}>
            <Link to="/developers" tabIndex={collapsed ? -1 : 0} className="link-wipe hover:text-fg">Quickstart</Link><span className="mx-2">·</span><a href="/docs" tabIndex={collapsed ? -1 : 0} className="link-wipe hover:text-fg">API reference</a>
          </motion.div>
        </motion.aside>
        <AnimatePresence>
          {drawer && (<>
            <motion.div key="shade" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setDrawer(false)} className="fixed inset-0 z-40 bg-black/50 lg:hidden" />
            <motion.aside key="drawer" initial={{ x: "-100%" }} animate={{ x: 0 }} exit={{ x: "-100%" }} transition={SPRING} className="fixed inset-y-0 left-0 z-50 flex w-[260px] flex-col border-r border-line-strong bg-bg lg:hidden">
              <button type="button" onClick={() => setDrawer(false)} aria-label="Close navigation" className="group flex h-14 items-center gap-2 border-b border-line px-5 text-[15px] font-semibold tracking-tight"><LogoMark size={24} /> NeuroRoute</button>
              <NavList collapsed={false} id="drawer" onGo={() => setDrawer(false)} />
            </motion.aside>
          </>)}
        </AnimatePresence>
        <div className="min-w-0 flex-1">
          <TopBar onSearch={() => setPalette(true)} onMenu={() => setDrawer(true)} />
          <AnimatePresence mode="wait">
            <motion.main key={location.pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }} className="mx-auto w-full max-w-[1320px] p-5 md:p-8">
              <Suspense fallback={<div className="grid gap-5"><div className="pulse h-8 w-48 rounded bg-surface-2" /><div className="pulse h-40 rounded-lg bg-surface-2" /></div>}><FrozenOutlet /></Suspense>
            </motion.main>
          </AnimatePresence>
        </div>
      </div>
      <Palette open={palette} setOpen={setPalette} />
      <Toaster theme={theme} position="bottom-right" toastOptions={{ style: { borderRadius: 8, border: "1px solid var(--line-strong)", background: "var(--surface)", color: "var(--fg)", boxShadow: "none" } }} />
    </LiveProvider>
  );
}

export function PageTitle({ title, sub, action }: { title: string; sub?: string; action?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div><h1 className="text-2xl font-semibold tracking-[-0.02em]">{title}</h1>{sub && <p className="mt-1 text-sm text-muted">{sub}</p>}</div>
      {action}
    </div>
  );
}
