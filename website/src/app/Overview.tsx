import { ArrowRight } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import CountUp from "../components/reactbits/CountUp";
import { Empty, LinkButton, Panel, Skeleton, Tabs, TierTag } from "../components/ui";
import type { TraceRow } from "../lib/api";
import { fmtMs, fmtPct, fmtUsd, STOP_LABEL, TIER_NAME, TIERS, timeAgo } from "../lib/format";
import { PageTitle } from "./Layout";
import { useApi, useLive } from "./live";

interface SummaryStats { requests: number; shadow_cost_usd: number; baseline_cost_usd: number; saved_usd: number; saved_pct: number | null; avg_confidence: number | null; escalation_rate: number | null; latency_ms: { p50: number | null; p95: number | null }; tier_mix: Record<string, number> }
interface Series { bucket_seconds: number; buckets: { t: string; requests: number; cost: number; baseline: number; p50_ms: number | null; tiers: Record<string, number> }[] }
type Win = "1h" | "24h" | "7d" | "30d";

const tick = { fill: "var(--muted)", fontSize: 11, fontFamily: "var(--font-mono)" };
const tip = { contentStyle: { background: "var(--surface)", border: "1px solid var(--line-strong)", borderRadius: 6, fontSize: 12 }, cursor: { fill: "var(--surface-2)" }, labelStyle: { color: "var(--muted)" } };

function Stat({ label, children, sub }: { label: string; children: React.ReactNode; sub?: string }) {
  return (<div className="bg-surface p-5"><p className="text-sm text-muted">{label}</p><p className="tabular mt-2 text-3xl font-semibold tracking-[-0.02em]">{children}</p>{sub && <p className="mt-1 text-xs text-muted">{sub}</p>}</div>);
}

export default function Overview() {
  const [win, setWin] = useState<Win>("24h");
  const stats = useApi<SummaryStats>(`/v1/stats/summary?window=${win}`);
  const series = useApi<Series>(`/v1/stats/timeseries?window=${win}`);
  const recent = useApi<{ data: TraceRow[] }>("/v1/traces?limit=8");
  const { subscribe } = useLive();
  const [feed, setFeed] = useState<TraceRow[]>([]);
  useEffect(() => { if (recent.data) setFeed(recent.data.data); }, [recent.data]);
  useEffect(() => subscribe((ev) => {
    if (ev.type !== "trace") return;
    const s = ev.trace;
    setFeed((f) => [{ ...s, id: s.trace_id, created_at: new Date().toISOString(), prompt_preview: ev.prompt_preview } as TraceRow, ...f].slice(0, 8));
    stats.reload(); series.reload();
  }), [subscribe]); // eslint-disable-line react-hooks/exhaustive-deps

  const s = stats.data;
  const label = (iso: string) => { const d = new Date(iso); return win === "7d" || win === "30d" ? d.toLocaleDateString("en-US", { month: "short", day: "numeric" }) : d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false }); };
  const rows = (series.data?.buckets ?? []).map((b) => ({ name: label(b.t), ...Object.fromEntries(TIERS.map((t) => [t, b.tiers[t] ?? 0])), Other: Object.entries(b.tiers).filter(([k]) => !TIERS.includes(k as any)).reduce((a, [, v]) => a + v, 0), cost: b.cost, baseline: b.baseline }));
  const empty = s && s.requests === 0;

  return (
    <>
      <PageTitle title="Overview" sub="Your traffic through the gateway." action={<div><Tabs label="Window" value={win} onChange={setWin} items={[{ id: "1h", label: "1 hour" }, { id: "24h", label: "24 hours" }, { id: "7d", label: "7 days" }, { id: "30d", label: "30 days" }]} /></div>} />
      {stats.error && <p role="alert" className="mb-4 rounded-md border border-danger/40 px-4 py-3 text-sm text-danger">{stats.error}</p>}
      <div data-tour="overview-kpis" className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line lg:grid-cols-4">
        {!s ? [0, 1, 2, 3].map((i) => <div key={i} className="bg-surface p-5"><Skeleton className="h-4 w-24" /><Skeleton className="mt-3 h-8 w-20" /></div>) : (<>
          <Stat label="Requests"><CountUp key={`r${win}`} to={s.requests} duration={0.8} separator="," /></Stat>
          <Stat label="Saved vs. always large" sub={`${fmtUsd(s.shadow_cost_usd)} spent, ${fmtUsd(s.baseline_cost_usd)} baseline`}>{s.saved_pct == null ? "–" : <CountUp key={`s${win}`} to={Math.abs(s.saved_pct)} decimals={1} prefix={s.saved_pct < 0 ? "+" : "−"} suffix="%" duration={0.8} />}</Stat>
          <Stat label="Median latency" sub={`p95 ${fmtMs(s.latency_ms.p95)}`}>{fmtMs(s.latency_ms.p50)}</Stat>
          <Stat label="Escalated" sub={`average confidence ${s.avg_confidence?.toFixed(2) ?? "–"}`}>{fmtPct(s.escalation_rate, 1)}</Stat>
        </>)}
      </div>

      {empty ? (
        <Panel className="mt-5"><Empty title="No requests in this window">Send one from the playground, or point your OpenAI client at this gateway.<div className="mt-5 flex justify-center gap-3"><LinkButton to="/app/playground" size="sm">Open the playground</LinkButton><LinkButton to="/app/keys" size="sm" variant="secondary">Create an API key</LinkButton></div></Empty></Panel>
      ) : (
        <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-2">
          <Panel title="Requests by final tier">
            <div className="h-64">
              <ResponsiveContainer><BarChart data={rows} barCategoryGap={3}>
                <CartesianGrid vertical={false} stroke="var(--line)" /><XAxis dataKey="name" tick={tick} tickLine={false} axisLine={{ stroke: "var(--line)" }} minTickGap={24} /><YAxis tick={tick} tickLine={false} axisLine={false} allowDecimals={false} width={32} />
                <Tooltip {...tip} /><Legend iconType="square" iconSize={9} wrapperStyle={{ fontSize: 12, color: "var(--muted)" }} formatter={(v) => `${v}${TIER_NAME[v as string] ? " " + TIER_NAME[v as string].toLowerCase() : ""}`} />
                {TIERS.map((t) => <Bar key={t} dataKey={t} stackId="a" fill={`var(--${t.toLowerCase()})`} stroke="var(--surface)" strokeWidth={1} isAnimationActive={false} />)}
                <Bar dataKey="Other" stackId="a" fill="var(--series-muted)" stroke="var(--surface)" strokeWidth={1} isAnimationActive={false} />
              </BarChart></ResponsiveContainer>
            </div>
          </Panel>
          <Panel title="Cost against the always-large baseline">
            <div className="h-64">
              <ResponsiveContainer><LineChart data={rows}>
                <CartesianGrid vertical={false} stroke="var(--line)" /><XAxis dataKey="name" tick={tick} tickLine={false} axisLine={{ stroke: "var(--line)" }} minTickGap={24} /><YAxis tick={tick} tickLine={false} axisLine={false} width={56} tickFormatter={(v) => (v === 0 ? "$0" : "$" + Number(v).toPrecision(2))} />
                <Tooltip {...tip} cursor={{ stroke: "var(--line-strong)" }} formatter={(v) => fmtUsd(Number(v))} /><Legend iconType="plainline" wrapperStyle={{ fontSize: 12 }} />
                <Line name="Always large" dataKey="baseline" stroke="var(--series-muted)" strokeWidth={2} dot={false} isAnimationActive={false} />
                <Line name="NeuroRoute" dataKey="cost" stroke="var(--accent)" strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart></ResponsiveContainer>
            </div>
          </Panel>
        </div>
      )}

      <Panel className="mt-5" title="Recent requests" bodyClass="" action={<Link to="/app/traces" className="inline-flex items-center gap-1 text-sm text-muted hover:text-fg">All traces <ArrowRight size={14} /></Link>}>
        {recent.loading && !feed.length ? <div className="grid gap-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-5" />)}</div> : !feed.length ? <Empty title="Nothing yet" /> : (
          <ul><AnimatePresence initial={false}>
            {feed.map((t) => (
              <motion.li key={t.id} layout initial={{ opacity: 0, backgroundColor: "var(--accent-soft)" }} animate={{ opacity: 1, backgroundColor: "rgba(0,0,0,0)" }} transition={{ duration: 0.8 }} className="border-b border-line last:border-0">
                <Link to={`/app/traces?id=${t.id}`} className="grid grid-cols-[1fr_auto] items-center gap-4 px-5 py-3 text-sm hover:bg-surface-2 md:grid-cols-[1fr_4rem_9rem_5rem_6rem]">
                  <span className="truncate">{t.prompt_preview}</span>
                  <span className="hidden md:block"><TierTag tier={t.final_tier} /></span>
                  <span className="hidden truncate text-muted md:block">{STOP_LABEL[t.terminated] ?? t.terminated}</span>
                  <span className="hidden text-right font-mono text-xs md:block">{fmtMs(t.latency_ms)}</span>
                  <span className="text-right text-xs text-muted">{timeAgo(t.created_at)}</span>
                </Link>
              </motion.li>
            ))}
          </AnimatePresence></ul>
        )}
      </Panel>
    </>
  );
}
