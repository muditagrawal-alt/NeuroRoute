import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../lib/api";

type Listener = (ev: any) => void;
interface Live { connected: boolean; subscribe: (fn: Listener) => () => void }
const LiveContext = createContext<Live>({ connected: false, subscribe: () => () => {} });

/** One server-sent-events connection for the whole console (the session cookie authenticates it). */
export function LiveProvider({ children }: { children: ReactNode }) {
  const listeners = useRef(new Set<Listener>());
  const [connected, setConnected] = useState(false);
  useEffect(() => {
    const es = new EventSource("/v1/stats/stream");
    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false);
    es.onmessage = (m) => {
      let ev; try { ev = JSON.parse(m.data); } catch { return; }
      listeners.current.forEach((fn) => fn(ev));
    };
    return () => es.close();
  }, []);
  const subscribe = useCallback((fn: Listener) => { listeners.current.add(fn); return () => { listeners.current.delete(fn); }; }, []);
  return <LiveContext.Provider value={{ connected, subscribe }}>{children}</LiveContext.Provider>;
}
export const useLive = () => useContext(LiveContext);

/** Fetch JSON with loading and error state; `reload` refetches. */
export function useApi<T>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(!!path);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    const ctl = new AbortController();
    setLoading(true);
    api<T>(path, { signal: ctl.signal })
      .then((d) => { setData(d); setError(null); })
      .catch((e) => { if (e.name !== "AbortError") setError(e.message); })
      .finally(() => { if (!ctl.signal.aborted) setLoading(false); });
    return () => ctl.abort();
  }, [path, tick, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error, loading, reload: useCallback(() => setTick((t) => t + 1), []) };
}
