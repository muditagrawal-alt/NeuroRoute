import { AnimatePresence, motion } from "motion/react";
import { lazy, Suspense, useEffect, useState } from "react";
import Cat from "./Cat";

const load = () => import("./CatChat");
const CatChat = lazy(load);

/** The cat in the corner of the website. The chat (and everything it knows) loads only when it is opened. */
export default function CatButton() {
  const [open, setOpen] = useState(false);
  const [hint, setHint] = useState(false);
  // One nudge, a few seconds in, then it stays quiet.
  useEffect(() => {
    let seen = false; try { seen = sessionStorage.getItem("nr-hop") === "1"; } catch { /* private window */ }
    if (seen) return;
    const a = setTimeout(() => setHint(true), 6000), b = setTimeout(() => setHint(false), 13000);
    return () => { clearTimeout(a); clearTimeout(b); };
  }, []);
  const show = () => { setOpen(true); setHint(false); try { sessionStorage.setItem("nr-hop", "1"); } catch { /* private window */ } };
  return (
    <>
      <AnimatePresence>
        {!open && (
          <motion.div key="btn" initial={{ opacity: 0, y: 30, scale: 0.8 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, scale: 0.8 }} transition={{ type: "spring", stiffness: 360, damping: 24, delay: 0.6 }} className="fixed bottom-5 right-5 z-40 flex items-end gap-2">
            <AnimatePresence>
              {hint && <motion.button type="button" onClick={show} initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 10 }} className="mb-2 rounded-xl rounded-br-sm border border-line-strong bg-surface px-3 py-2 text-sm shadow-[0_10px_30px_rgb(0_0_0/0.16)] max-sm:hidden">Questions? Ask me.</motion.button>}
            </AnimatePresence>
            <motion.button type="button" onClick={show} onPointerEnter={load} onFocus={load} aria-label="Ask Hop, the NeuroRoute cat" whileHover={{ y: -3 }} whileTap={{ scale: 0.9 }}
              className="cat-button inline-flex size-14 items-center justify-center rounded-2xl border border-line-strong bg-surface shadow-[0_10px_30px_rgb(0_0_0/0.2)]">
              <Cat size={40} />
            </motion.button>
          </motion.div>
        )}
      </AnimatePresence>
      <AnimatePresence>{open && <Suspense fallback={null}><CatChat key="chat" onClose={() => setOpen(false)} /></Suspense>}</AnimatePresence>
    </>
  );
}
