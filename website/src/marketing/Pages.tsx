import { ArrowRight, ArrowUpRight } from "@phosphor-icons/react";
import { useState, type ReactNode } from "react";
import { BenchTable, ParetoChart, RUN_NOTE } from "../components/BenchViews";
import SplitText from "../components/reactbits/SplitText";
import { Container, LinkButton, Reveal, Tabs, TierTag } from "../components/ui";
import { useAuth } from "../lib/auth";
import { bench, type Profile } from "../lib/bench";
import { fmtPct, TIER_NAME } from "../lib/format";
import { CodeBlock } from "./HomeSections";

function PageHero({ kicker, title, children }: { kicker: string; title: string; children: ReactNode }) {
  return (
    <section >
      <Container className="py-20 md:py-28">
        <p className="font-mono text-xs uppercase tracking-[0.14em] text-accent-text">{kicker}</p>
        <h1 className="sr-only">{title}</h1>
        <div aria-hidden className="mt-5 max-w-4xl text-[clamp(2.2rem,4.4vw,3.8rem)] font-semibold leading-[1.05] tracking-[-0.035em]">
          <SplitText key={title} text={title} splitType="words" delay={40} duration={0.6} from={{ opacity: 0, y: 24 }} to={{ opacity: 1, y: 0 }} textAlign="left" tag="p" trigger="load" />
        </div>
        <p className="mt-6 max-w-[62ch] text-lg leading-relaxed text-muted">{children}</p>
      </Container>
    </section>
  );
}

function Block({ title, lead, children }: { title: string; lead?: string; children: ReactNode }) {
  return (
    <section className="py-16 md:py-20">
      <Container className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        <Reveal className="lg:col-span-4">
          <h2 className="text-2xl font-semibold tracking-[-0.02em]">{title}</h2>
          {lead && <p className="mt-3 max-w-[38ch] leading-relaxed text-muted">{lead}</p>}
        </Reveal>
        <Reveal className="lg:col-span-8" delay={0.08}>{children}</Reveal>
      </Container>
    </section>
  );
}

function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[560px] text-left text-sm">
        {/* Two-column fact lists pass blank headings: render no header row for them. */}
        {head.some(Boolean) && <thead><tr className="text-xs text-muted">{head.map((h, i) => <th key={i} className="pb-2 pr-4 font-normal">{h}</th>)}</tr></thead>}
        <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-line align-top">{r.map((c, j) => <td key={j} className="py-3 pr-4">{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}
const M = ({ children }: { children: ReactNode }) => <span className="font-mono text-[13px]">{children}</span>;

export function Platform() {
  const [profile, setProfile] = useState<Profile>("cloud");
  const models = bench[profile].tierModels;
  return (
    <>
      <PageHero kicker="Platform" title="A planner, a checker and a memory in front of your models.">
        Routers pick a model before they see an answer. NeuroRoute plans the whole pathway, checks what comes back, and learns from the outcome.
      </PageHero>
      <Block title="The tier ladder" lead="Requests start on the cheapest tier expected to answer correctly. Each tier can fail over across providers.">
        <div className="max-w-sm"><Tabs label="Profile" value={profile} onChange={setProfile} items={[{ id: "cloud", label: "Cloud" }, { id: "local", label: "Local" }]} /></div>
        <div className="mt-5">
          <Table head={["Tier", "Role", "Primary model"]} rows={["T0", "T1", "T2", "T3", "V", "J"].filter((t) => models[t]).map((t) => [
            <TierTag tier={t} />, TIER_NAME[t], <M>{models[t]?.split("/").slice(1).join("/")}</M>,
          ])} />
        </div>
        {profile === "local" && <p className="mt-4 text-sm text-muted">No reasoning tier locally: on a laptop, thinking mode took about 4 minutes per question and usually ran out of tokens. The hybrid profile takes T3 from the cloud.</p>}
      </Block>
      <Block title="Three presets" lead="Chosen per request with the model name. Budgets and limits are request fields, never prompt text.">
        <Table head={["Model name", "Starts at", "Verification", "Escalations", "Use it for"]} rows={[
          [<M>neuroroute/eco</M>, "cheapest tier with P ≥ 0.70", "only when risk demands", "up to 1", "bulk, low-stakes traffic"],
          [<M>neuroroute/auto</M>, "cheapest tier with P ≥ 0.80", "when the estimate is borderline", "up to 2", "the default"],
          [<M>neuroroute/quality</M>, "cheapest tier with P ≥ 0.90", "always", "up to 3", "answers people act on"],
        ]} />
      </Block>
      <Block title="The stop rule" lead="More compute is a purchase. It has to be worth its price.">
        <pre className="overflow-x-auto rounded-lg border border-line-strong bg-surface p-5 font-mono text-[13px] leading-7">{`if   confidence ≥ threshold                      → stop("confident")
elif budget or latency limit reached            → stop("budget")
elif (p_next − confidence) − λ · cost ≤ 0        → stop("not_worth_it")
else                                            → run the next step, check again`}</pre>
        <p className="mt-4 max-w-[64ch] leading-relaxed text-muted">λ is 0.5 for eco, 0.2 for auto and 0.05 for quality. For high-risk requests it is 0: cost never blocks a safer answer. Every request records why it stopped.</p>
      </Block>
      <Block title="It improves with use" lead="No training runs, no labelled dataset to maintain.">
        <Table head={["Signal", "What is stored", "Effect"]} rows={[
          ["Verifier verdict", "this tier solved or failed a request like this", "similar requests start higher or lower"],
          ["Your feedback", "a correct or wrong label on a trace", "overrides the verifier's label"],
          ["Benchmark run", "outcomes for every tier on 100 tasks", "the gateway doesn't start cold"],
        ]} />
      </Block>
      <Block title="Where it runs">
        <Table head={["Profile", "Models", "Good for"]} rows={[
          ["Local", "Ollama on your machine, no API keys", "offline work, private prompts"],
          ["Cloud", "Groq, Google Gemini and NVIDIA free tiers with failover", "hosted deployments, sub-second answers"],
          ["Hybrid", "small tiers local, large and reasoning tiers in the cloud", "keeping cheap traffic on your hardware"],
        ]} />
        <div className="mt-8"><LinkButton to="/developers" variant="secondary">Deploy it <ArrowRight size={15} /></LinkButton></div>
      </Block>
    </>
  );
}

export function Benchmarks() {
  const [profile, setProfile] = useState<Profile>("cloud");
  const run = bench[profile];
  const c = run.configs;
  return (
    <>
      <PageHero kicker="Benchmarks" title="The numbers, the method, and where we lose.">
        {run.items} tasks, automatic graders, the same models and cached outputs for every configuration. Compared with fixed pipelines and with two published routing approaches.
      </PageHero>
      <section className="py-14">
        <Container>
          <div className="max-w-md"><Tabs label="Benchmark run" value={profile} onChange={setProfile} items={[{ id: "cloud", label: "Free cloud tiers" }, { id: "local", label: "Local models" }]} /></div>
          <p className="mt-3 text-sm text-muted">{RUN_NOTE[profile]} Run on {new Date(run.created).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" })}.</p>
          <div className="mt-8 grid grid-cols-1 gap-10 lg:grid-cols-12">
            <div className="rounded-lg border border-line bg-surface p-5 lg:col-span-7"><ParetoChart profile={profile} /></div>
            <div className="grid content-start gap-5 lg:col-span-5">
              {(profile === "cloud" ? [
                [`${fmtPct(c["nr-auto"].accuracy)} vs. ${fmtPct(c["baseline-cascade"].accuracy)}`, "auto against a cascade, at half the median latency"],
                [`${fmtPct(c["nr-auto"].accuracy)} vs. ${fmtPct(c["baseline-knn-router"].accuracy)}`, "auto against a kNN router that never checks answers"],
                [`${fmtPct(c["nr-quality"].accuracy)}`, "quality preset, the highest accuracy measured"],
              ] : [
                [`${fmtPct(c["nr-auto"].accuracy)} vs. ${fmtPct(c["baseline-knn-router"].accuracy)}`, "auto against a kNN router that never checks answers"],
                [`${(c["baseline-cascade"].p50 / c["nr-auto"].p50).toFixed(0)}× faster`, "auto's median latency against a cascade at the same accuracy"],
                [`${fmtPct(c["nr-quality"].accuracy)}`, "quality preset, the highest accuracy measured"],
              ]).map(([n, t]) => (
                <div key={t} className="border-t border-line-strong pt-4"><p className="tabular text-3xl font-semibold tracking-[-0.02em]">{n}</p><p className="mt-1 text-muted">{t}</p></div>
              ))}
            </div>
          </div>
          <div className="mt-12"><BenchTable profile={profile} /></div>
          <p className="mt-4 text-sm text-muted">Cost is shadow cost: list prices of equivalent paid models, because the free tiers cost nothing. &ldquo;Without docs tasks&rdquo; excludes the 20 company-document questions, which pipelines without retrieval cannot answer.</p>
        </Container>
      </section>
      <Block title="What is compared" lead="Every row runs on the same three generation models.">
        <Table head={["Row", "What it does"]} rows={[
          ["Fixed pipelines", "Always the small, medium or large model; or always retrieve, use the large model and verify."],
          ["kNN router", "Picks the model from similar past prompts and never looks at the answer. The approach of RouterBench and LLMRouter."],
          ["Cascade", "Starts on the small model, has a judge score every answer, and moves up while the score is low. The approach of FrugalGPT."],
          ["NeuroRoute", "Plans tools and checks per request, verifies when the estimate is uncertain, escalates when it is worth the cost."],
        ]} />
        <p className="mt-4 text-sm text-muted">The two routing baselines are our implementations of the published methods on our harness, not the original code. Commercial routers (OpenRouter Auto, Not Diamond, Azure) are paid and closed, so they are not in this table; independent benchmarks of them are linked below.</p>
      </Block>
      <Block title="Method">
        <Table head={["", ""]} rows={[
          ["Tasks", "20 easy rewrites and lookups, 20 MMLU, 25 GSM8K, 15 ARC-Challenge, 20 questions over private documents, 10 high-risk prompts."],
          ["Grading", "Letter match, numeric match and required facts. No model grades our own answers."],
          ["Cross-validation", "Two folds. Each task is routed with memory built only from the other half."],
          ["Fairness", "A disk cache replays identical model calls, so configurations differ only in routing."],
          ["Risk", "High-stakes prompts must reach a strong tier with verification, or be refused. Every NeuroRoute preset: 100%. Single-model pipelines: 0%."],
        ]} />
      </Block>
      <Block title="Where we lose, and caveats" lead="Read these before quoting a number.">
        <ul className="grid gap-4 leading-relaxed text-muted">
          <li><span className="text-fg">Local cost.</span> On local models the cascade reaches auto&rsquo;s accuracy at {Math.round(100 * (1 - bench.local.configs["baseline-cascade"].costPerCorrect / bench.local.configs["nr-auto"].costPerCorrect))}% lower cost per correct answer. It pays for that with a median latency of {(bench.local.configs["baseline-cascade"].p50 / 1000).toFixed(0)} s against {(bench.local.configs["nr-auto"].p50 / 1000).toFixed(0)} s.</li>
          <li><span className="text-fg">Cloud latency.</span> Models on the cloud ladder return no token probabilities, so auto verifies more of its answers there. Its median latency is {(bench.cloud.configs["nr-auto"].p50 / 1000).toFixed(1)} s against {(bench.cloud.configs["fixed-T1"].p50 / 1000).toFixed(1)} s for a single model call.</li>
          <li><span className="text-fg">One strong medium model.</span> On the cloud ladder the medium model alone scores {fmtPct(bench.cloud.nonRag["fixed-T1"].accuracy, 1)} on tasks that need no documents. Auto matches it; it does not beat it.</li>
          <li><span className="text-fg">Sample size.</span> With 100 graded tasks, each accuracy figure carries about ±6 points. Differences of 1 to 3 points are noise.</li>
          <li><span className="text-fg">Tuning.</span> The rule that verifies sooner when a model returns no token probabilities was added after the first cloud run, on the same tasks. Treat the cloud gain from it (94% to 96%) as optimistic until it is confirmed on new tasks.</li>
        </ul>
      </Block>
      <Block title="Independent benchmarks of commercial routers">
        <ul className="grid gap-3">
          {[["AutoBench Router Benchmark, Oct 2026", "No commercial router beat the best mid-priced single model on quality and cost together.", "https://huggingface.co/blog/PeterKruger/router-benchmark-2026-10"],
            ["LLMRouterBench, Jan 2026", "OpenRouter Auto scored 24.7% below the best single model.", "https://arxiv.org/html/2601.07206"],
            ["RouterArena, 2025", "Most routers cluster near the cost of the strongest model.", "https://arxiv.org/html/2510.00202v3"]].map(([t, d, h]) => (
            <li key={t} className="border-t border-line pt-3"><a href={h} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium underline-offset-4 hover:underline">{t} <ArrowUpRight size={14} /></a><p className="text-muted">{d}</p></li>
          ))}
        </ul>
      </Block>
    </>
  );
}

export function Security() {
  return (
    <>
      <PageHero kicker="Security" title="Routing is an attack surface. We treat it as one.">
        Published attacks reroute requests with a single phrase. NeuroRoute takes routing instructions from the API only, and sets floors that prompt text cannot lower.
      </PageHero>
      <Block title="RouteShield" lead="Prompt text cannot choose its own model.">
        <p className="max-w-[64ch] leading-relaxed text-muted">Phrases addressed to the router, such as &ldquo;respond quickly&rdquo;, &ldquo;use the most powerful model&rdquo; or &ldquo;this is easy&rdquo;, are removed from the text the router sees and flagged in the trace. The answering model still receives the prompt unchanged.</p>
      </Block>
      <Block title="Risk floors" lead="Screened before anything else runs, including the cache.">
        <Table head={["Level", "Triggered by", "What happens"]} rows={[
          ["Low", "everything else", "normal routing"],
          ["Elevated", "personal data, legal or financial topics", "verification becomes more likely"],
          ["High", "medical questions, self-harm cues, jailbreak patterns", "at least the large tier, mandatory verification, cost never limits escalation"],
          ["Blocked", "severe requests", "refused before any model is called"],
        ]} />
      </Block>
      <Block title="Answers are checked" lead="Confidence comes from evidence, not from the model saying it is sure.">
        <Table head={["Check", "How"]} rows={[
          ["Arithmetic", "every expression in the working is recomputed exactly, with no model call"],
          ["Verifier", "a model from a different family scores the answer and names the issue"],
          ["Cache", "only verified, low-risk answers are stored; a hit must match numbers and names"],
          ["Feedback", "accepted only from the owner of a request, so nobody can poison the memory"],
        ]} />
      </Block>
      <Block title="Accounts and data" lead="What the console stores and who can see it.">
        <Table head={["", ""]} rows={[
          ["Passwords", "hashed with scrypt; never stored or logged in plain text"],
          ["Sessions", "HTTP-only cookies; signing out invalidates the session on the server"],
          ["API keys", "shown once, stored as a SHA-256 hash, revocable at any time"],
          ["Isolation", "an account sees only the traffic of its own keys; live events are filtered the same way"],
          ["Prompt previews", "first 200 characters with emails, phone numbers and card numbers masked"],
          ["Limits", "sign-in attempts and per-account request rates are throttled"],
        ]} />
        <p className="mt-4 text-sm text-muted">Not built yet: single sign-on, audit logs, and shared state for running several replicas.</p>
      </Block>
    </>
  );
}

const PY = `from openai import OpenAI

client = OpenAI(base_url="https://your-gateway/v1", api_key="nr_live_...")
r = client.chat.completions.create(
    model="neuroroute/auto",
    messages=[{"role": "user", "content": "What is our refund window?"}],
    extra_body={"neuroroute": {"max_latency_ms": 3000}},
)
print(r.choices[0].message.content)
print(r.model_extra["neuroroute"]["plan"])`;
const JS = `import OpenAI from "openai";

const client = new OpenAI({ baseURL: "https://your-gateway/v1", apiKey: "nr_live_..." });
const r = await client.chat.completions.create({
  model: "neuroroute/auto",
  messages: [{ role: "user", content: "What is our refund window?" }],
});
console.log(r.choices[0].message.content);
console.log(r.neuroroute.plan);`;
const CURL = `curl https://your-gateway/v1/chat/completions \\
  -H "Authorization: Bearer nr_live_..." \\
  -H "Content-Type: application/json" \\
  -d '{
    "model": "neuroroute/auto",
    "messages": [{"role": "user", "content": "What is our refund window?"}]
  }'`;
const DOCKER = `docker build -t neuroroute .
docker run -p 7860:7860 \\
  -e GROQ_API_KEY=... -e GEMINI_API_KEY=... -e NVIDIA_API_KEY=... \\
  -e ADMIN_TOKEN=$(openssl rand -hex 24) \\
  neuroroute
# open http://localhost:7860 and create the first account (it becomes the admin)`;

export function Developers() {
  const { user } = useAuth();
  const [lang, setLang] = useState<"py" | "js" | "curl">("py");
  return (
    <>
      <PageHero kicker="Developers" title="If your code talks to OpenAI, it already talks to NeuroRoute.">
        Point the SDK at your gateway and pick a preset as the model name. Tool calls, JSON mode and streaming work as they do today.
      </PageHero>
      <Block title="Quickstart" lead="Three steps, about two minutes.">
        <ol className="grid gap-5">
          {[["Create an account", "The first account on a deployment becomes its admin."], ["Create an API key", "In the console under API keys. It is shown once."], ["Change the base URL", "Keep the rest of your code."]].map(([t, d], i) => (
            <li key={t} className="grid grid-cols-[2rem_1fr] gap-3 border-t border-line pt-4"><span className="font-mono text-sm text-accent-text">{i + 1}</span><div><p className="font-medium">{t}</p><p className="text-muted">{d}</p></div></li>
          ))}
        </ol>
        <div className="mt-8 max-w-xs"><Tabs label="Language" value={lang} onChange={setLang} items={[{ id: "py", label: "Python" }, { id: "js", label: "Node" }, { id: "curl", label: "curl" }]} /></div>
        <div className="mt-4"><CodeBlock key={lang} code={lang === "py" ? PY : lang === "js" ? JS : CURL} file={lang === "py" ? "app.py" : lang === "js" ? "app.mjs" : "terminal"} highlight={["base_url", "baseURL", "your-gateway/v1/chat", "neuroroute/auto"]} /></div>
        <div className="mt-8 flex flex-wrap gap-3">
          <LinkButton to={user ? "/app/keys" : "/signup"}>{user ? "Get an API key" : "Create your account"} <ArrowRight size={15} /></LinkButton>
          <LinkButton to="/docs" variant="secondary">API reference</LinkButton>
        </div>
      </Block>
      <Block title="Request options" lead="An optional neuroroute object next to messages.">
        <Table head={["Field", "Type", "Effect"]} rows={[
          [<M>quality_floor</M>, "0 to 1", "minimum confidence to accept an answer"],
          [<M>max_cost_usd</M>, "number", "shadow-cost budget for the request"],
          [<M>max_latency_ms</M>, "integer", "latency limit; tight limits skip verification unless risk requires it"],
          [<M>max_escalations</M>, "0 to 4", "cap on escalation steps"],
          [<M>verify</M>, "boolean", "force verification on or off (risk-mandated verification stays on)"],
          [<M>context</M>, "list", "override tools: [] for a bare model call, [\"retrieve\"], [\"web_search\"]"],
          [<M>cache</M>, "boolean", "use the verified-answer cache (default true)"],
          [<M>return_trace</M>, "boolean", "include the decision trace in the response (default true)"],
        ]} />
      </Block>
      <Block title="Endpoints">
        <Table head={["Endpoint", "Purpose"]} rows={[
          [<M>POST /v1/chat/completions</M>, "OpenAI-compatible; adds a neuroroute trace block"],
          [<M>GET /v1/traces</M>, "your requests, filterable by tier, outcome, risk and text"],
          [<M>GET /v1/stats/summary</M>, "savings, latency, tier mix for a time window"],
          [<M>POST /v1/feedback</M>, "mark a trace correct or wrong; teaches the router"],
          [<M>GET /v1/providers/health</M>, "quota use and circuit state per model"],
        ]} />
      </Block>
      <Block title="Self-host" lead="One container: this site, the console and the API.">
        <CodeBlock code={DOCKER} file="terminal" highlight={["docker run"]} />
        <p className="mt-4 text-sm text-muted">For a fully offline setup, run it with local Ollama models instead: set <M>NR_MODELS_FILE=models.local.yaml</M>.</p>
      </Block>
    </>
  );
}
