import * as Dialog from "@radix-ui/react-dialog";
import { Check, Copy, Plus, Trash } from "@phosphor-icons/react";
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";
import { BenchTable, ParetoChart, RUN_NOTE } from "../components/BenchViews";
import { Button, Empty, Field, Input, Panel, Skeleton, Tabs, Tag, TierTag } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { bench, type Profile } from "../lib/bench";
import { fmtPct, TIER_NAME, timeAgo } from "../lib/format";
import { useTheme } from "../lib/theme";
import { PageTitle } from "./Layout";
import { useApi } from "./live";

export function BenchmarksApp() {
  const { profile: active } = useAuth();
  const [profile, setProfile] = useState<Profile>(active === "local" ? "local" : "cloud");
  const run = bench[profile];
  return (
    <>
      <PageTitle title="Benchmarks" sub={`${run.items} tasks, same models for every configuration. ${RUN_NOTE[profile]}`}
        action={<div className="w-56"><Tabs label="Run" value={profile} onChange={setProfile} items={[{ id: "cloud", label: "Cloud" }, { id: "local", label: "Local" }]} /></div>} />
      <div className="grid gap-5">
        <Panel title="Accuracy against cost per correct answer"><div className="mx-auto max-w-3xl"><ParetoChart profile={profile} /></div></Panel>
        <Panel title="All configurations"><BenchTable profile={profile} /></Panel>
        <Panel title="Tasks"><dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-3 lg:grid-cols-6">{Object.entries(run.slices).map(([k, v]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="font-mono">{v}</dd></div>)}</dl></Panel>
      </div>
    </>
  );
}

interface Health { enabled: string[]; tiers: Record<string, { model: string; available: boolean; rpm: number | null; rpd: number | null }[]>; usage: { model: string; calls: number; last_minute: number; tokens_last_minute: number; today: number; circuit: string; reopens_in_s: number; last_error: string | null }[] }
interface Mem { memory: { items: number; embedder: string; sources: Record<string, number>; per_tier: Record<string, { observed: number; solve_rate: number | null }> } | null; cache: { entries: number; lookups: number; exact_hits: number; semantic_hits: number; guard_rejections: number; stores: number } | null }

export function Providers() {
  const health = useApi<Health>("/v1/providers/health");
  const mem = useApi<Mem>("/v1/memory/stats");
  useEffect(() => { const t = setInterval(() => { health.reload(); mem.reload(); }, 10_000); return () => clearInterval(t); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const usage = Object.fromEntries((health.data?.usage ?? []).map((u) => [u.model, u]));
  const m = mem.data?.memory, c = mem.data?.cache;
  return (
    <>
      <PageTitle title="Providers" sub="Models behind each tier, in failover order, with live quota and circuit state." />
      {health.error && <p role="alert" className="mb-4 text-sm text-danger">{health.error}</p>}
      <Panel title="Tier ladder" bodyClass="">
        {!health.data ? <div className="grid gap-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-5" />)}</div> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm">
            <thead><tr className="text-xs text-muted">{["Tier", "Model", "State", "Calls today", "Last minute", "Daily limit", "Last error"].map((h) => <th key={h} className="px-5 py-2.5 font-normal">{h}</th>)}</tr></thead>
            <tbody className="rows">{Object.entries(health.data.tiers).flatMap(([tier, models]) => models.map((mo, i) => {
              const u = usage[mo.model];
              return (
                <tr key={tier + mo.model} className={i === 0 ? "border-t border-line-strong" : "border-t border-line"}>
                  <td className="px-5 py-2.5">{i === 0 && <span className="inline-flex items-center gap-2"><TierTag tier={tier} /><span className="text-xs text-muted">{TIER_NAME[tier] ?? (tier === "G" ? "Guard" : "")}</span></span>}</td>
                  <td className="px-5 py-2.5 font-mono text-xs">{mo.model}{i > 0 && <span className="ml-2 text-muted">fallback {i}</span>}</td>
                  <td className="px-5 py-2.5">{mo.available ? <Tag tone="ok">available</Tag> : u?.circuit === "open" ? <Tag tone="danger">paused {u.reopens_in_s}s</Tag> : <Tag tone="warn">at quota</Tag>}</td>
                  <td className="px-5 py-2.5 font-mono text-xs">{u?.today ?? 0}</td>
                  <td className="px-5 py-2.5 font-mono text-xs">{u ? `${u.last_minute} req, ${u.tokens_last_minute} tok` : "–"}</td>
                  <td className="px-5 py-2.5 font-mono text-xs">{mo.rpd ?? "none"}</td>
                  <td className="max-w-[220px] truncate px-5 py-2.5 text-xs text-muted" title={u?.last_error ?? ""}>{u?.last_error ?? ""}</td>
                </tr>);
            }))}</tbody>
          </table></div>
        )}
      </Panel>
      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Panel title="Experience memory">
          {!mem.data ? <Skeleton className="h-24" /> : !m ? <p className="text-sm text-muted">Memory is disabled on this deployment.</p> : (<>
            <p className="tabular text-3xl font-semibold">{m.items.toLocaleString()}<span className="ml-2 text-sm font-normal text-muted">remembered requests</span></p>
            <table className="mt-4 w-full text-left text-sm"><thead><tr className="text-xs text-muted"><th className="pb-2 font-normal">Tier</th><th className="pb-2 font-normal">Outcomes seen</th><th className="pb-2 font-normal">Solved</th></tr></thead>
              <tbody className="rows">{Object.entries(m.per_tier).map(([t, v]) => <tr key={t} className="border-t border-line"><td className="py-2"><TierTag tier={t} /></td><td className="py-2 font-mono text-xs">{v.observed}</td><td className="py-2 font-mono text-xs">{fmtPct(v.solve_rate)}</td></tr>)}</tbody></table>
            <p className="mt-3 text-xs text-muted">Sources: {Object.entries(m.sources).map(([k, v]) => `${k} ${v}`).join(", ") || "none"} · embedder {m.embedder}</p>
          </>)}
        </Panel>
        <Panel title="Verified-answer cache">
          {!mem.data ? <Skeleton className="h-24" /> : !c ? <p className="text-sm text-muted">The cache is disabled on this deployment.</p> : (
            <dl className="grid grid-cols-2 gap-4 text-sm">{[["Entries", c.entries], ["Lookups", c.lookups], ["Exact hits", c.exact_hits], ["Semantic hits", c.semantic_hits], ["Rejected by guards", c.guard_rejections], ["Stored", c.stores]].map(([k, v]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="tabular font-mono text-lg">{v}</dd></div>)}</dl>
          )}
        </Panel>
      </div>
    </>
  );
}

interface KeyRow { id: number; name: string; prefix: string; created_at: string; last_used_at: string | null; key?: string }

export function Keys() {
  const { data, error, loading, reload } = useApi<{ data: KeyRow[] }>("/v1/keys");
  const [params, setParams] = useSearchParams();
  const [open, setOpen] = useState(params.get("new") === "1");
  const [name, setName] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const [made, setMade] = useState<KeyRow | null>(null), [copied, setCopied] = useState(false);
  useEffect(() => { if (params.get("new")) setParams({}, { replace: true }); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const create = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { setMade(await api<KeyRow>("/v1/keys", { body: { name } })); setName(""); reload(); }
    catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  const revoke = async (k: KeyRow) => {
    if (!window.confirm(`Revoke "${k.name}"? Requests using it will start failing.`)) return;
    try { await api(`/v1/keys/${k.id}`, { method: "DELETE" }); toast("Key revoked."); reload(); } catch (x) { toast.error((x as Error).message); }
  };
  const close = () => { setOpen(false); setMade(null); setErr(""); setCopied(false); };

  return (
    <>
      <PageTitle title="API keys" sub="Keys authenticate your applications. Their traffic shows up in this console." action={<Button onClick={() => setOpen(true)}><Plus size={15} weight="bold" /> Create key</Button>} />
      <Panel bodyClass="">
        {error ? <p role="alert" className="p-5 text-sm text-danger">{error}</p> : loading && !data ? <div className="grid gap-3 p-5">{[0, 1].map((i) => <Skeleton key={i} className="h-5" />)}</div> : !data?.data.length ? <Empty title="No keys yet" /> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-left text-sm">
            <thead><tr className="text-xs text-muted">{["Name", "Key", "Created", "Last used", ""].map((h) => <th key={h} className="px-5 py-2.5 font-normal">{h}</th>)}</tr></thead>
            <tbody className="rows">{data.data.map((k) => (
              <tr key={k.id} className="border-t border-line">
                <td className="px-5 py-3">{k.name}{k.name === "Console" && <span className="ml-2 text-xs text-muted">used by this dashboard</span>}</td>
                <td className="px-5 py-3 font-mono text-xs">{k.prefix}…</td>
                <td className="px-5 py-3 text-muted">{timeAgo(k.created_at)}</td>
                <td className="px-5 py-3 text-muted">{k.last_used_at ? timeAgo(k.last_used_at) : "never"}</td>
                <td className="px-5 py-3 text-right">{k.name !== "Console" && <Button variant="danger" size="sm" onClick={() => revoke(k)}><Trash size={14} /> Revoke</Button>}</td>
              </tr>))}</tbody>
          </table></div>
        )}
      </Panel>
      <Dialog.Root open={open} onOpenChange={(o) => (o ? setOpen(true) : close())}>
        <Dialog.Portal>
          <Dialog.Overlay className="overlay-in fixed inset-0 z-50 bg-black/50" />
          <Dialog.Content className="fixed left-1/2 top-[20vh] z-50 w-[min(480px,92vw)] -translate-x-1/2 rounded-lg border border-line-strong bg-surface p-6" aria-describedby={undefined}>
            <Dialog.Title className="text-lg font-semibold">{made ? "Copy your key now" : "Create an API key"}</Dialog.Title>
            {made ? (
              <div className="mt-4 grid gap-4">
                <p className="text-sm text-muted">This is the only time the full key is shown. Store it somewhere safe.</p>
                <div className="flex items-center gap-2 rounded-md border border-line-strong bg-bg p-3"><code className="min-w-0 flex-1 break-all font-mono text-xs">{made.key}</code>
                  <Button size="sm" variant="secondary" onClick={async () => { try { await navigator.clipboard.writeText(made.key!); setCopied(true); } catch { toast.error("Copy failed. Select the key and copy it manually."); } }}>{copied ? <Check size={14} className="text-ok" /> : <Copy size={14} />}{copied ? "Copied" : "Copy"}</Button></div>
                <Button onClick={close}>Done</Button>
              </div>
            ) : (
              <form onSubmit={create} className="mt-4 grid gap-4">
                <Field label="Name" htmlFor="key-name" hint="For example the application or environment that will use it." error={err}><Input id="key-name" autoFocus value={name} onChange={(e) => setName(e.target.value)} maxLength={100} /></Field>
                <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={close}>Cancel</Button><Button type="submit" disabled={busy || !name.trim()}>{busy ? "Creating" : "Create key"}</Button></div>
              </form>
            )}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}

export function Settings() {
  const { user, profile, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const nav = useNavigate();
  const me = useApi<{ limits: { per_minute: number; per_day: number } }>("/auth/me");
  if (!user) return null;
  const rows: [string, React.ReactNode][] = [["Name", user.name], ["Email", user.email], ["Role", user.role === "admin" ? "Admin: sees all traffic on this deployment" : "Member: sees its own traffic"], ["Member since", new Date(user.created_at).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" })]];
  return (
    <>
      <PageTitle title="Settings" />
      <div className="grid max-w-2xl gap-5">
        <Panel title="Account"><dl className="grid gap-4 text-sm">{rows.map(([k, v]) => <div key={k} className="grid grid-cols-[9rem_1fr]"><dt className="text-muted">{k}</dt><dd>{v}</dd></div>)}</dl></Panel>
        <Panel title="Deployment"><dl className="grid gap-4 text-sm">
          <div className="grid grid-cols-[9rem_1fr]"><dt className="text-muted">Model profile</dt><dd className="font-mono">{profile}</dd></div>
          <div className="grid grid-cols-[9rem_1fr]"><dt className="text-muted">Your limits</dt><dd>{user.role === "admin" ? "Not limited (admin)" : me.data ? `${me.data.limits.per_minute || "unlimited"} requests a minute, ${me.data.limits.per_day || "unlimited"} a day` : "…"}</dd></div>
        </dl></Panel>
        <Panel title="Appearance"><div className="flex items-center justify-between text-sm"><span>Theme: {theme}</span><Button variant="secondary" size="sm" onClick={toggle}>Switch to {theme === "dark" ? "light" : "dark"}</Button></div></Panel>
        <Panel title="Session"><div className="flex items-center justify-between text-sm"><span className="text-muted">Signing out ends this session on the server.</span><Button variant="secondary" size="sm" onClick={async () => { await logout(); nav("/"); }}>Sign out</Button></div></Panel>
      </div>
    </>
  );
}
