import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { Books, CaretUpDown, Compass, Flask, Gauge, GearSix, House, Key, Lightning, ListMagnifyingGlass, MagnifyingGlass, Moon, Plugs, Scales, ShieldCheck, SidebarSimple, SignOut, Sun, TerminalWindow, type Icon } from "@phosphor-icons/react";
import { Command } from "cmdk";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Suspense, useEffect, useState } from "react";
import { Navigate, NavLink, useLocation, useNavigate, useOutlet } from "react-router";
import { toast, Toaster } from "sonner";
import { ByokFlashDialog } from "../components/ByokCard";
import ClickSpark from "../components/reactbits/ClickSpark";
import DotGrid from "../components/reactbits/DotGrid";
import { Avatar, Button, cx, LogoMark, Tag } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useByok, type FreeCallStatus } from "../lib/byok";
import { useTheme } from "../lib/theme";
import { LiveProvider, useLive } from "./live";
import Tour, { tourSeen } from "./Tour";

interface NavItem { to: string; label: string; icon: Icon; end?: boolean; admin?: boolean }
const GROUPS: { title: string; items: NavItem[] }[] = [
  { title: "Workspace", items: [
    { to: "/app", label: "Overview", icon: Gauge, end: true },
    { to: "/app/playground", label: "Playground", icon: TerminalWindow },
    { to: "/app/compare", label: "Compare", icon: Scales },
    { to: "/app/traces", label: "Traces", icon: ListMagnifyingGlass },
  ] },
  { title: "Gateway", items: [
    { to: "/app/knowledge", label: "Knowledge", icon: Books },
    { to: "/app/providers", label: "Providers", icon: Plugs },
    { to: "/app/keys", label: "API keys", icon: Key },
  ] },
  { title: "Account", items: [
    { to: "/app/settings", label: "Settings", icon: GearSix },
    { to: "/app/admin", label: "Admin", icon: ShieldCheck, admin: true },
  ] },
];

/** Console pages for this account, grouped; the Admin page only for admins. */
function useNav() {
  const { user } = useAuth();
  const admin = user?.role === "admin";
  return GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => !i.admin || admin) }));
}

const SPRING = { type: "spring", stiffness: 420, damping: 38 } as const;
const MENU = "z-50 w-60 rounded-xl border border-line-strong bg-surface p-1 text-sm shadow-[0_16px_40px_rgb(0_0_0/0.25)]";
const MENU_ITEM = "flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-2";

function Palette({ open, setOpen, onTour }: { open: boolean; setOpen: (v: boolean) => void; onTour: () => void }) {
  const nav = useNavigate();
  const groups = useNav();
  const { toggle } = useTheme();
  const go = (to: string) => { setOpen(false); nav(to); };
  const heading = "[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-muted";
  const item = "flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 data-[selected=true]:bg-surface-2";
  return (
    <Command.Dialog open={open} onOpenChange={setOpen} label="Command menu"
      overlayClassName="fixed inset-0 z-50 bg-black/50"
      contentClassName="fixed left-1/2 top-[18vh] z-50 w-[min(560px,92vw)] -translate-x-1/2 overflow-hidden rounded-xl border border-line-strong bg-surface shadow-[0_24px_60px_rgb(0_0_0/0.35)]">
      <Command.Input placeholder="Go to a page or run a command" className="h-12 w-full border-b border-line bg-transparent px-4 text-sm outline-none placeholder:text-muted" />
      <Command.List className="max-h-80 overflow-y-auto p-2 text-sm">
        <Command.Empty className="px-3 py-6 text-center text-muted">Nothing matches.</Command.Empty>
        <Command.Group heading="Pages" className={heading}>
          {groups.flatMap((g) => g.items).map((n) => (
            <Command.Item key={n.to} onSelect={() => go(n.to)} className={item}><n.icon size={16} className="text-muted" />{n.label}</Command.Item>
          ))}
        </Command.Group>
        <Command.Group heading="Actions" className={heading}>
          <Command.Item onSelect={() => { toggle(); setOpen(false); }} className={item}><Moon size={16} className="text-muted" />Switch theme</Command.Item>
          <Command.Item onSelect={() => go("/app/keys?new=1")} className={item}><Key size={16} className="text-muted" />Create an API key</Command.Item>
          <Command.Item onSelect={() => { setOpen(false); onTour(); }} className={item}><Compass size={16} className="text-muted" />Take the tour</Command.Item>
          <Command.Item onSelect={() => go("/developers")} className={item}><Flask size={16} className="text-muted" />Open the quickstart</Command.Item>
        </Command.Group>
      </Command.List>
    </Command.Dialog>
  );
}

/** A floating bar above the page: where you are, the gateway's live state, search and theme. */
function TopBar({ onSearch, onMenu, onTour }: { onSearch: () => void; onMenu: () => void; onTour: () => void }) {
  const { theme, toggle } = useTheme();
  const { connected } = useLive();
  const { hasKeys, freeCalls, openFlash } = useByok();
  const { pathname } = useLocation();
  const here = useNav().flatMap((g) => g.items).find((n) => (n.end ? pathname === n.to : pathname.startsWith(n.to)))?.label ?? "Console";
  return (
    <header className="sticky top-3 z-30 mx-3 flex h-12 items-center justify-between gap-4 rounded-2xl border border-line bg-surface pl-4 pr-1.5 md:mx-6 lg:ml-3">
      <div className="flex min-w-0 items-center gap-3 text-sm">
        <button type="button" onClick={onMenu} aria-label="Open navigation" className="group press -ml-2 inline-flex items-center rounded-lg p-1 lg:hidden"><LogoMark size={26} /></button>
        <span className="hidden text-muted sm:inline">Console</span><span className="hidden text-muted sm:inline">/</span>
        <AnimatePresence mode="wait" initial={false}>
          <motion.span key={here} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.16 }} className="truncate font-medium">{here}</motion.span>
        </AnimatePresence>
      </div>
      <div className="flex items-center gap-1.5">
        {!connected && <span className="hidden px-2 text-xs text-muted sm:inline" role="status">Reconnecting to live updates</span>}
        {hasKeys ? (
          <button type="button" data-tour="byok-quota" onClick={() => openFlash()} title="Manage Bring Your Own Key (BYOK) keys" className="press inline-flex items-center rounded-lg p-0.5">
            <Tag tone="ok"><Key size={12} weight="fill" /> BYOK active</Tag>
          </button>
        ) : freeCalls ? (
          <button type="button" data-tour="byok-quota" onClick={() => openFlash()} title="Hosted API calls left before BYOK is required" className="press inline-flex items-center rounded-lg p-0.5">
            <Tag tone={freeCalls.remaining <= 0 ? "danger" : freeCalls.remaining <= 1 ? "warn" : "neutral"}>
              {freeCalls.remaining}/{freeCalls.limit} free left
            </Tag>
          </button>
        ) : null}
        <button type="button" onClick={onTour} aria-label="Workspace tour" title="Take the workspace tour" className="press inline-flex h-9 items-center gap-1.5 rounded-xl px-2.5 text-sm text-muted hover:bg-surface-2 hover:text-fg">
          <Compass size={16} /> <span className="hidden xl:inline">Tour</span>
        </button>
        <button type="button" onClick={onSearch} data-tour="search" className="press hidden h-9 items-center gap-2 rounded-xl border border-line px-3 text-sm text-muted hover:bg-surface-2 sm:inline-flex">
          <MagnifyingGlass size={15} /> Search <kbd className="ml-3 font-mono text-[11px]">⌘K</kbd>
        </button>
        <button type="button" onClick={toggle} aria-label="Switch theme" className="press inline-flex size-9 items-center justify-center overflow-hidden rounded-xl text-muted hover:bg-surface-2 hover:text-fg">
          <AnimatePresence mode="wait" initial={false}>
            <motion.span key={theme} initial={{ rotate: -90, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }} exit={{ rotate: 90, opacity: 0 }} transition={{ duration: 0.18 }}>{theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}</motion.span>
          </AnimatePresence>
        </button>
      </div>
    </header>
  );
}

/** Grouped navigation shared by the sidebar and the mobile drawer. Items slide in one after another, the
 *  highlight glides between pages, and in the collapsed rail only the icons remain. */
function NavList({ collapsed, onGo, id }: { collapsed: boolean; onGo?: () => void; id: string }) {
  const groups = useNav();
  let n = 0;
  return (
    <nav aria-label="Console" className="flex-1 overflow-y-auto overflow-x-hidden px-2.5 py-2">
      {groups.map((g, gi) => (
        <div key={g.title} className={gi ? "mt-4" : ""}>
          <div className="relative mb-1 h-5">
            <motion.p animate={{ opacity: collapsed ? 0 : 1 }} transition={{ duration: 0.15 }} className="absolute inset-0 whitespace-nowrap px-2.5 font-mono text-[10px] uppercase leading-5 tracking-[0.1em] text-muted">{g.title}</motion.p>
            <motion.span aria-hidden animate={{ opacity: collapsed ? 1 : 0 }} transition={{ duration: 0.15 }} className="absolute inset-x-2.5 top-1/2 h-px bg-line" />
          </div>
          <div className="grid gap-0.5">
            {g.items.map((item) => {
              const i = n++;
              return (
                <motion.div key={item.to} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.035 * i, duration: 0.3, ease: [0.16, 1, 0.3, 1] }}>
                  <NavLink to={item.to} end={item.end} onClick={onGo} title={collapsed ? item.label : undefined} aria-label={item.label} data-tour={`nav-${item.label}`}
                    className={({ isActive }) => cx("group relative flex h-9 items-center gap-3 overflow-hidden whitespace-nowrap rounded-[10px] px-2.5 text-sm transition-colors", isActive ? "text-fg" : "text-muted hover:text-fg")}>
                    {({ isActive }) => (<>
                      {isActive && <motion.span layoutId={`${id}-bg`} className="absolute inset-0 rounded-[10px] bg-surface-2" transition={SPRING} />}
                      <span className={cx("relative inline-flex size-[22px] shrink-0 items-center justify-center rounded-md transition-[background-color,scale] duration-200 group-hover:scale-110 group-active:scale-90", isActive && "bg-accent text-accent-ink")}>
                        <item.icon size={isActive ? 14 : 18} weight={isActive ? "bold" : "regular"} />
                      </span>
                      <motion.span animate={{ opacity: collapsed ? 0 : 1, x: collapsed ? -6 : 0 }} transition={{ duration: 0.18 }} className="relative">{item.label}</motion.span>
                    </>)}
                  </NavLink>
                </motion.div>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );
}

/** The signed-in account at the foot of the sidebar; opens the account menu. */
function AccountCard({ collapsed, onTour }: { collapsed: boolean; onTour: () => void }) {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  if (!user) return null;
  return (
    <Dropdown.Root>
      <Dropdown.Trigger aria-label="Account menu" className="group m-2.5 flex items-center gap-3 overflow-hidden whitespace-nowrap rounded-xl border border-line p-1.5 text-left text-sm outline-none transition-colors hover:bg-surface-2 data-[state=open]:bg-surface-2">
        <Avatar user={user} className="transition-transform duration-200 group-active:scale-90" />
        <motion.span animate={{ opacity: collapsed ? 0 : 1 }} transition={{ duration: 0.15 }} className="flex min-w-0 flex-1 items-center justify-between gap-2">
          <span className="min-w-0"><span className="block truncate font-medium leading-tight">{user.name}</span><span className="block truncate text-xs leading-tight text-muted">{user.role === "admin" ? "Admin" : "Member"}</span></span>
          <CaretUpDown size={14} className="shrink-0 text-muted" />
        </motion.span>
      </Dropdown.Trigger>
      <Dropdown.Portal>
        <Dropdown.Content side="top" align="start" sideOffset={8} className={MENU}>
          <div className="border-b border-line px-3 py-2.5"><p className="truncate font-medium">{user.name}</p><p className="truncate text-muted">{user.email}</p></div>
          <Dropdown.Item onSelect={() => nav("/app/settings")} className={cx(MENU_ITEM, "mt-1")}><GearSix size={15} /> Settings</Dropdown.Item>
          <Dropdown.Item onSelect={onTour} className={MENU_ITEM}><Compass size={15} /> Take the tour</Dropdown.Item>
          <Dropdown.Item onSelect={() => nav("/")} className={MENU_ITEM}><House size={15} /> Website</Dropdown.Item>
          <Dropdown.Item onSelect={async () => { await logout(); nav("/"); }} className={MENU_ITEM}><SignOut size={15} /> Sign out</Dropdown.Item>
        </Dropdown.Content>
      </Dropdown.Portal>
    </Dropdown.Root>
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
  const { hasKeys, freeCalls, setFreeCalls, openFlash, flashOpen } = useByok();
  const reduce = useReducedMotion();
  const location = useLocation();
  const [palette, setPalette] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [tour, setTour] = useState(false);
  const signedIn = !!user;
  useEffect(() => {
    if (!signedIn) { setFreeCalls(null); return; }
    api<{ free_calls?: FreeCallStatus | null }>("/auth/me")
      .then((r) => setFreeCalls(r.free_calls ?? null))
      .catch(() => {});
  }, [signedIn, setFreeCalls]);
  useEffect(() => {
    if (signedIn && !hasKeys && freeCalls && freeCalls.limit > 0 && freeCalls.remaining === 0) {
      toast.warning("You have used all 5 free hosted calls — bring your own API key (BYOK) to continue.", {
        id: "nr-byok-limit-toast",
        action: { label: "Add BYOK key", onClick: () => openFlash() },
      });
    }
  }, [signedIn, hasKeys, freeCalls, openFlash]);
  // First visit: start the tour once the console has settled.
  useEffect(() => { if (!signedIn || tourSeen()) return; const t = setTimeout(() => setTour(true), 900); return () => clearTimeout(t); }, [signedIn]);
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
  if (loading) return <div className="grid min-h-[100dvh] place-items-center"><LogoMark size={44} /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (location.pathname.startsWith("/app/admin") && user.role !== "admin") return <Navigate to="/app" replace />;

  const dark = theme === "dark";
  const accent = dark ? "#ff6b3d" : "#e8551f";
  return (
    <LiveProvider>
      {/* A field of dots behind everything: they lean away from the pointer and a click sends a shockwave. */}
      <div aria-hidden className="pointer-events-none fixed inset-0 z-0">
        <DotGrid dotSize={2.5} gap={22} baseColor={dark ? "#232321" : "#dcdcd7"} activeColor={accent} proximity={130} glow={0} shockRadius={260} shockStrength={4} mouseInteraction={!reduce} clickShock={!reduce} intro={!reduce} />
      </div>
      {/* Every click in the console throws a few sparks from the pointer. */}
      <ClickSpark sparkColor={accent} sparkSize={9} sparkRadius={20} sparkCount={8} duration={420} disabled={!!reduce}>
        <div className="relative z-[2] flex min-h-[100dvh]">
          <motion.aside initial={false} animate={{ width: collapsed ? 66 : 240 }} transition={SPRING} className="sticky top-3 m-3 mr-0 hidden h-[calc(100dvh-24px)] shrink-0 flex-col overflow-hidden rounded-2xl border border-line bg-surface lg:flex">
            <button type="button" onClick={toggleSidebar} data-tour="logo" aria-expanded={!collapsed} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} title={collapsed ? "Expand sidebar (⌘B)" : "Collapse sidebar (⌘B)"}
              className="group flex h-14 w-full shrink-0 items-center gap-2.5 whitespace-nowrap px-[18px] text-left text-[15px] font-semibold tracking-tight outline-none">
              <motion.span whileTap={{ scale: 0.82, rotate: -14 }} transition={{ type: "spring", stiffness: 600, damping: 18 }} className="inline-flex"><LogoMark size={28} /></motion.span>
              <motion.span animate={{ opacity: collapsed ? 0 : 1, x: collapsed ? -6 : 0 }} transition={{ duration: 0.18 }} className="flex flex-1 items-center justify-between">NeuroRoute<SidebarSimple size={16} className="text-muted opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100" /></motion.span>
            </button>
            <NavList collapsed={collapsed} id="side" />
            <AccountCard collapsed={collapsed} onTour={() => setTour(true)} />
          </motion.aside>
          <AnimatePresence>
            {drawer && (<>
              <motion.div key="shade" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setDrawer(false)} className="fixed inset-0 z-40 bg-black/50 lg:hidden" />
              <motion.aside key="drawer" initial={{ x: "-110%" }} animate={{ x: 0 }} exit={{ x: "-110%" }} transition={SPRING} className="fixed inset-y-3 left-3 z-50 flex w-[260px] flex-col overflow-hidden rounded-2xl border border-line-strong bg-surface lg:hidden">
                <button type="button" onClick={() => setDrawer(false)} aria-label="Close navigation" className="group flex h-14 shrink-0 items-center gap-2.5 px-[18px] text-[15px] font-semibold tracking-tight"><LogoMark size={28} /> NeuroRoute</button>
                <NavList collapsed={false} id="drawer" onGo={() => setDrawer(false)} />
                <AccountCard collapsed={false} onTour={() => { setDrawer(false); setTour(true); }} />
              </motion.aside>
            </>)}
          </AnimatePresence>
          <div className="min-w-0 flex-1">
            <TopBar onSearch={() => setPalette(true)} onMenu={() => setDrawer(true)} onTour={() => setTour(true)} />
            <AnimatePresence initial={false}>
              {!hasKeys && freeCalls && freeCalls.limit > 0 && freeCalls.remaining <= 0 && !flashOpen && (
                <motion.div
                  initial={reduce ? false : { opacity: 0, y: -6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  role="alert"
                  className="mx-3 mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-accent bg-[var(--accent-soft)] px-4 py-3 text-sm md:mx-6 lg:ml-3"
                >
                  <div className="flex items-center gap-2.5">
                    <Lightning size={18} weight="fill" className="shrink-0 text-accent-text" />
                    <span>
                      <strong>5/5 free hosted API calls used.</strong> Bring your own key (BYOK) for Groq, Gemini, or NVIDIA to continue without depleting host credits.
                    </span>
                  </div>
                  <Button size="sm" onClick={() => openFlash()}>Bring your own key</Button>
                </motion.div>
              )}
            </AnimatePresence>
            <AnimatePresence mode="wait">
              <motion.main key={location.pathname} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }} className="mx-auto w-full max-w-[1320px] px-3 pb-10 pt-7 md:px-6 lg:pl-3">
                <Suspense fallback={<div className="grid gap-5"><div className="pulse h-8 w-48 rounded-lg bg-surface-2" /><div className="pulse h-40 rounded-xl bg-surface-2" /></div>}><FrozenOutlet /></Suspense>
              </motion.main>
            </AnimatePresence>
          </div>
        </div>
      </ClickSpark>
      <ByokFlashDialog />
      <Palette open={palette} setOpen={setPalette} onTour={() => setTour(true)} />
      <Tour open={tour} onClose={() => setTour(false)} />
      <Toaster theme={theme} position="bottom-right" toastOptions={{ style: { borderRadius: 12, border: "1px solid var(--line-strong)", background: "var(--surface)", color: "var(--fg)", boxShadow: "none" } }} />
    </LiveProvider>
  );
}

export function PageTitle({ title, sub, action }: { title: string; sub?: string; action?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div><h1 className="text-2xl font-semibold tracking-[-0.02em]">{title}</h1>{sub && <p className="mt-1 max-w-[70ch] text-sm text-muted">{sub}</p>}</div>
      {action}
    </div>
  );
}
