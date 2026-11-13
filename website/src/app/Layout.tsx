import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { ChartLineUp, Flask, Gauge, Key, ListMagnifyingGlass, MagnifyingGlass, Moon, Plugs, SignOut, Sun, TerminalWindow, User as UserIcon, type Icon } from "@phosphor-icons/react";
import { Command } from "cmdk";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { Toaster } from "sonner";
import { cx, Logo, Skeleton } from "../components/ui";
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

function Palette({ open, setOpen }: { open: boolean; setOpen: (v: boolean) => void }) {
  const nav = useNavigate();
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

function TopBar({ onSearch }: { onSearch: () => void }) {
  const { user, profile, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const { connected } = useLive();
  const nav = useNavigate();
  const { pathname } = useLocation();
  const here = NAV.find((n) => (n.end ? pathname === n.to : pathname.startsWith(n.to)))?.label ?? "Console";
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-4 border-b border-line bg-bg px-5">
      <div className="flex items-center gap-3 text-sm">
        <Link to="/app" className="lg:hidden"><Logo /></Link>
        <span className="hidden text-muted lg:inline">Console</span><span className="hidden text-muted lg:inline">/</span>
        <span className="hidden font-medium lg:inline">{here}</span>
      </div>
      <div className="flex items-center gap-2">
        <span className="hidden items-center gap-2 rounded-md border border-line px-2.5 py-1 font-mono text-xs text-muted sm:inline-flex" title={connected ? "Receiving live events" : "Reconnecting to the event stream"}>
          <span className={cx("size-1.5 rounded-full", connected ? "bg-ok" : "bg-warn pulse")} />{profile ?? "…"} · {connected ? "live" : "reconnecting"}
        </span>
        <button type="button" onClick={onSearch} className="hidden h-9 items-center gap-2 rounded-md border border-line px-3 text-sm text-muted hover:bg-surface-2 sm:inline-flex">
          <MagnifyingGlass size={15} /> Search <kbd className="ml-3 font-mono text-[11px]">⌘K</kbd>
        </button>
        <button type="button" onClick={toggle} aria-label="Switch theme" className="inline-flex size-9 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg">{theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}</button>
        <Dropdown.Root>
          <Dropdown.Trigger className="inline-flex size-9 items-center justify-center rounded-md bg-surface-2 text-sm font-medium uppercase" aria-label="Account menu">{(user?.name || user?.email || "?")[0]}</Dropdown.Trigger>
          <Dropdown.Portal>
            <Dropdown.Content align="end" sideOffset={6} className="z-50 w-60 rounded-lg border border-line-strong bg-surface p-1 text-sm shadow-[0_16px_40px_rgb(0_0_0/0.25)]">
              <div className="border-b border-line px-3 py-2.5"><p className="truncate font-medium">{user?.name}</p><p className="truncate text-muted">{user?.email}</p></div>
              <Dropdown.Item onSelect={() => nav("/app/settings")} className="mt-1 flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 outline-none data-[highlighted]:bg-surface-2"><UserIcon size={15} /> Settings</Dropdown.Item>
              <Dropdown.Item onSelect={async () => { await logout(); nav("/"); }} className="flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 outline-none data-[highlighted]:bg-surface-2"><SignOut size={15} /> Sign out</Dropdown.Item>
            </Dropdown.Content>
          </Dropdown.Portal>
        </Dropdown.Root>
      </div>
    </header>
  );
}

export default function AppLayout() {
  const { user, loading } = useAuth();
  const { theme } = useTheme();
  const location = useLocation();
  const [palette, setPalette] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); setPalette((v) => !v); } };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  if (loading) return <div className="grid min-h-[100dvh] place-items-center"><Skeleton className="h-8 w-40" /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;

  return (
    <LiveProvider>
      <div className="grid grid-cols-1 min-h-[100dvh] lg:grid-cols-[232px_1fr]">
        <aside className="sticky top-0 hidden h-[100dvh] flex-col border-r border-line bg-bg lg:flex">
          <Link to="/" className="flex h-14 items-center border-b border-line px-5" aria-label="NeuroRoute home"><Logo /></Link>
          <nav aria-label="Console" className="grid gap-0.5 p-3">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => cx("relative flex h-9 items-center gap-3 rounded-md px-3 text-sm transition-colors", isActive ? "bg-surface-2 text-fg" : "text-muted hover:bg-surface-2 hover:text-fg")}>
                {({ isActive }) => (<>{isActive && <motion.span layoutId="side-active" className="absolute inset-y-1.5 left-0 w-0.5 bg-accent" />}<n.icon size={17} weight={isActive ? "fill" : "regular"} />{n.label}</>)}
              </NavLink>
            ))}
          </nav>
          <div className="mt-auto border-t border-line p-4 text-xs text-muted">
            <Link to="/developers" className="hover:text-fg">Quickstart</Link><span className="mx-2">·</span><a href="/docs" className="hover:text-fg">API reference</a>
          </div>
        </aside>
        <div className="min-w-0">
          <TopBar onSearch={() => setPalette(true)} />
          <nav aria-label="Console sections" className="flex gap-1 overflow-x-auto border-b border-line px-3 py-2 lg:hidden">
            {NAV.map((n) => <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => cx("shrink-0 rounded-md px-3 py-1.5 text-sm", isActive ? "bg-surface-2 text-fg" : "text-muted")}>{n.label}</NavLink>)}
          </nav>
          <AnimatePresence mode="wait">
            <motion.main key={location.pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }} className="mx-auto w-full max-w-[1320px] p-5 md:p-8">
              <Outlet />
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
