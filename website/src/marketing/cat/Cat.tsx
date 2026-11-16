import { useEffect, useRef } from "react";

/** Hop's face. The eyes follow the pointer, blink now and then, and the ears flick on hover (see index.css). */
export default function Cat({ size = 40, thinking = false, className = "" }: { size?: number; thinking?: boolean; className?: string }) {
  const ref = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const svg = ref.current;
    if (!svg || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    const onMove = (e: PointerEvent) => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const r = svg.getBoundingClientRect();
        const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
        const d = Math.hypot(dx, dy) || 1, reach = Math.min(1, d / 160) * 1.7;
        svg.style.setProperty("--look-x", `${(dx / d) * reach}px`);
        svg.style.setProperty("--look-y", `${(dy / d) * reach}px`);
      });
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => { window.removeEventListener("pointermove", onMove); cancelAnimationFrame(frame); };
  }, []);
  // A sitting cat in silhouette with amber eyes: a white coat on the dark theme, black on the light one (index.css). `size` is its height.
  return (
    <svg ref={ref} viewBox="0 0 66 74" height={size} width={(size * 66) / 74} fill="none" aria-hidden className={`cat shrink-0 ${thinking ? "cat-thinking" : ""} ${className}`}>
      <path className="cat-tail" d="M45 64c11 1.5 16-8 11.5-17.5-1.8-3.8-1-7 1.5-9" stroke="var(--cat-coat)" strokeWidth="6.5" strokeLinecap="round" />
      <path d="M21 71c-4.5 0-6.5-3.5-5.5-9 2-14.5 7.5-25.5 17.5-25.5S48.5 47.5 50.5 62c1 5.5-1 9-5.5 9Z" fill="var(--cat-coat)" />
      <path className="cat-ear cat-ear-l" d="M19.5 19.5 20 3.5 32 12Z" fill="var(--cat-coat)" />
      <path className="cat-ear cat-ear-r" d="M46.5 19.5 46 3.5 34 12Z" fill="var(--cat-coat)" />
      <path d="M22.8 15 23 8.5l5 3.6Z" fill="var(--accent)" opacity="0.85" /><path d="M43.2 15 43 8.5l-5 3.6Z" fill="var(--accent)" opacity="0.85" />
      <ellipse cx="33" cy="25" rx="15.5" ry="13.2" fill="var(--cat-coat)" />
      <path d="M28.5 70V57.5M37.5 70V57.5" stroke="var(--cat-line)" strokeOpacity="0.16" strokeWidth="1.2" strokeLinecap="round" />
      <g className="cat-eyes">
        <ellipse cx="26.8" cy="24" rx="3.1" ry="3.6" fill="var(--accent)" /><ellipse cx="39.2" cy="24" rx="3.1" ry="3.6" fill="var(--accent)" />
        <g className="cat-pupils"><ellipse cx="26.8" cy="24" rx="1.05" ry="2.8" fill="#0e0e0d" /><ellipse cx="39.2" cy="24" rx="1.05" ry="2.8" fill="#0e0e0d" /></g>
      </g>
      <path d="M31.5 29.6h3L33 31.3Z" fill="#e58a7b" />
      <path d="M33 31.3v1.3m0 0c-.9 1.4-2.7 1.5-3.6.4m3.6-.4c.9 1.400 2.700 1.5 3.6.4" stroke="var(--cat-line)" strokeOpacity="0.55" strokeWidth="0.9" strokeLinecap="round" />
      <path d="M13 26.5l8 1.2M13.5 31.5l7.5-1M53 26.5l-8 1.2M52.5 31.5l-7.5-1" stroke="var(--cat-coat)" strokeWidth="0.9" strokeLinecap="round" opacity="0.9" />
    </svg>
  );
}
