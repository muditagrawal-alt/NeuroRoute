import { FACTS, type Fact } from "./kb";

/**
 * The cat's brain: a small search engine, not a language model and not a list of canned questions.
 *
 * Every fact in kb.ts is indexed by its words. A question is cleaned the same way (lower-cased, common
 * endings removed, synonyms mapped to one word, near-miss spellings snapped to a known word) and the facts
 * are ranked with BM25, the scoring behind most text search. The best fact is the answer; the runners-up
 * become "related" suggestions. If nothing scores well, the cat says so instead of guessing. Short
 * follow-ups ("and how fast is it?") reuse the topic of the previous answer.
 */

const STOP = new Set("a an the is are was were be been am do does did can could would should will shall may might must i you he she it we they me my your our their its this that these those of to in on for with at by from as and or but if so than then there here about into over out up down not no yes please tell show give want need know like just also really very much more most some any all have has had get got make made thing things what which who whom whose when where why how".split(" "));

// Words that mean the same thing for our purposes all map to one token.
const SYNONYMS: Record<string, string> = Object.fromEntries(Object.entries({
  cost: "cheap cheaper expensive money spend bill budget dollar afford",
  price: "pricing priced fee charge subscription plan plans trial card paid pay",
  wrong: "incorrect mistake mistakes error errors hallucinate hallucination hallucinations",
  save: "saving savings reduce reduction cut lower",
  speed: "fast faster quick quicker slow slower latency delay lag",
  security: "secure safe safety protect protection threat hack hacker exploit vulnerability",
  attack: "injection jailbreak manipulate trick abuse malicious",
  accuracy: "accurate correct correctness quality reliable reliability precise right",
  verify: "check checks checking validate validation verification verifier confirm",
  model: "llm llms ai models",
  route: "routing router routes routed",
  start: "begin setup install onboard quickstart",
  local: "offline laptop selfhost selfhosted onprem premise",
  document: "doc docs documents file files rag retrieval knowledge",
  learn: "learns learning adapt adapts improve improves train training",
  compare: "versus vs competitor competitors alternative alternatives against difference different",
  privacy: "private confidential pii personal",
  console: "dashboard workspace ui interface",
  benchmark: "benchmarks eval evals evaluation results proof evidence",
  openai: "sdk compatible compatibility",
  image: "images picture photo vision multimodal",
  tier: "tiers level levels ladder",
}).flatMap(([k, v]) => v.split(" ").map((w) => [w, k])));

const stem = (w: string) => {
  if (w.length > 5 && w.endsWith("ing")) return w.slice(0, -3);
  if (w.length > 4 && w.endsWith("ies")) return w.slice(0, -3) + "y";
  if (w.length > 4 && w.endsWith("ed")) return w.slice(0, -2);
  if (w.length > 3 && w.endsWith("s") && !w.endsWith("ss")) return w.slice(0, -1);
  return w;
};
const norm = (w: string) => { const s = SYNONYMS[w] ?? stem(w); return SYNONYMS[s] ?? s; };
const words = (text: string) => text.toLowerCase().replace(/[’']/g, "").split(/[^a-z0-9]+/).filter((w) => w && !STOP.has(w));
const tokens = (text: string) => words(text).map(norm);

// ---- index (built once): title words count three times, keywords twice, the answer once
interface Doc { fact: Fact; tf: Map<string, number>; len: number }
const DOCS: Doc[] = FACTS.map((fact) => {
  const tf = new Map<string, number>();
  const add = (text: string, weight: number) => { for (const t of tokens(text)) tf.set(t, (tf.get(t) ?? 0) + weight); };
  add(fact.title, 3); add(fact.keywords, 2); add(fact.answer, 1);
  return { fact, tf, len: [...tf.values()].reduce((a, b) => a + b, 0) };
});
const AVG_LEN = DOCS.reduce((a, d) => a + d.len, 0) / DOCS.length;
const DF = new Map<string, number>();
for (const d of DOCS) for (const t of d.tf.keys()) DF.set(t, (DF.get(t) ?? 0) + 1);
const VOCAB = [...DF.keys()];

/** Edit distance, capped: used to forgive typos ("benchmrk", "secuirty"). */
function distance(a: string, b: string, max: number) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    for (let j = 1; j <= b.length; j++) row[j] = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = row;
  }
  return prev[b.length];
}
function known(t: string) {
  if (DF.has(t) || t.length < 5) return t;
  // Typos keep the first letter and most of the word; anything looser turns unrelated words into matches.
  const max = t.length >= 8 ? 2 : 1;
  let best = t, bestD = max + 1;
  for (const v of VOCAB) { if (v[0] !== t[0] || v.length < 4) continue; const d = distance(t, v, max); if (d < bestD) { best = v; bestD = d; } }
  return best;
}

function rank(query: string[]) {
  const k1 = 1.4, b = 0.75;
  return DOCS.map((d) => {
    let score = 0;
    for (const t of new Set(query)) {
      const f = d.tf.get(t);
      if (!f) continue;
      const idf = Math.log(1 + (DOCS.length - DF.get(t)! + 0.5) / (DF.get(t)! + 0.5));
      score += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * d.len / AVG_LEN));
    }
    return { fact: d.fact, score };
  }).sort((x, y) => y.score - x.score);
}

export interface Reply { text: string; link?: [string, string]; related: string[]; topic?: string; unsure?: boolean }
export const STARTERS = ["What is NeuroRoute?", "How much does it save?", "How does it check answers?", "Is it safe from prompt attacks?"];

const SMALL_TALK: [RegExp, string][] = [
  [/^(hi|hey|hello|yo|hola|namaste|sup|good (morning|afternoon|evening))\b/, "Hello! I'm Hop, the routing cat. Ask me anything about NeuroRoute: what it does, how it saves money, how it checks answers, or how to start."],
  [/\b(thanks|thank you|thx|cheers|great|awesome|cool|nice)\b/, "Happy to help. Anything else you'd like to know?"],
  [/\b(who|what) are you\b|\byour name\b|\bare you (a |an )?(bot|ai|real|human|cat|llm|model)\b/, "I'm Hop, a cat who knows this product well. I'm not a language model: I search what the team wrote about NeuroRoute and give you the closest answer, right in your browser."],
  [/\b(meow|purr|miaow|cat|kitty|pet you|treat|fish)\b/, "Meow. I mostly think about routing requests to the smallest model that can handle them, but I appreciate the thought."],
  [/^(bye|goodbye|see you|cya)\b/, "Bye! The Start free button is up top whenever you're ready."],
];
// Questions too vague to search for ("what does this do?", "why?") still have an obvious answer.
const VAGUE: [RegExp, string][] = [
  [/^why\b[^a-z]*$|\bwhy (should|would) (i|we|anyone)\b|\bwhats the point\b/, "why"],
  [/^how\b[^a-z]*$|\bhow does (it|this|that) work\b/, "how"],
  [/\bwhat (does|is|do) (it|this|that|you)\b|\bwhat is this\b|\btell me (more|about)\b|\bexplain\b|\bwhat do you do\b/, "what"],
];
const FOLLOW_UP = /^(and|what about|how about|so|but|ok|okay|then|why|how|really)\b|\b(it|that|this|they|them|those)\b/;

/** Answer a free-form question. `lastTopic` is the id of the fact the previous answer came from. */
export function ask(question: string, lastTopic?: string): Reply {
  const q = question.trim().toLowerCase();
  if (!q) return { text: "Ask me anything about NeuroRoute.", related: STARTERS };
  let query = tokens(q).map(known);
  if (!query.length) for (const [re, id] of VAGUE) if (re.test(q.replace(/[’']/g, ""))) { const f = FACTS.find((x) => x.id === id)!; return { text: f.answer, link: f.link, related: [], topic: f.id }; }
  if (query.length <= 1) for (const [re, text] of SMALL_TALK) if (re.test(q)) return { text, related: STARTERS.slice(0, 3) };

  // A short follow-up borrows the previous topic so "and how fast is it?" still lands somewhere sensible.
  const prev = lastTopic ? DOCS.find((d) => d.fact.id === lastTopic) : undefined;
  let ranked = rank(query);
  if (prev && query.length <= 2 && FOLLOW_UP.test(q) && (ranked[0]?.score ?? 0) < 2.2) {
    query = [...query, ...tokens(prev.fact.title)];
    ranked = rank(query).filter((r) => r.fact.id !== prev.fact.id || query.length <= tokens(prev.fact.title).length);
  }
  const [best, second, third] = ranked;
  // Off-topic guard: if most of the question's own words are unknown to the knowledge base, don't answer
  // on the strength of one stray match.
  const asked = tokens(q), hits = asked.filter((w) => DF.has(known(w))).length;
  const offTopic = asked.length >= 2 && hits / asked.length < 0.5;
  if (!best || best.score < 1.1 || offTopic) {
    const plain = q.replace(/[’']/g, "");
    for (const [re, id] of VAGUE) if (re.test(plain) && !offTopic) { const f = FACTS.find((x) => x.id === id)!; return { text: f.answer, link: f.link, related: [], topic: f.id }; }
    for (const [re, text] of SMALL_TALK) if (re.test(q)) return { text, related: STARTERS.slice(0, 3) };
    return { unsure: true, text: "I don't have a good answer for that one. I only know about NeuroRoute. Try one of these, or rephrase and I'll look again.", related: STARTERS };
  }
  const related = [second, third].filter((r) => r && r.score > 0.9 && r.score > best.score * 0.35).map((r) => r.fact.title);
  // Two facts that match almost equally well: give both, since the question probably spans them.
  const text = second && second.score > best.score * 0.86 && query.length >= 3 ? `${best.fact.answer}\n\n${second.fact.answer}` : best.fact.answer;
  return { text, link: best.fact.link, related: related.length ? related : [], topic: best.fact.id };
}
