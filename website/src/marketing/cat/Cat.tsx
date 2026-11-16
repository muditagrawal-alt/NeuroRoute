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
  return (
    <svg ref={ref} viewBox="0 0 48 48" width={size} height={size} fill="none" aria-hidden className={`cat shrink-0 ${thinking ? "cat-thinking" : ""} ${className}`}>
      <path className="cat-ear cat-ear-l" d="M8 21 9.5 6.5 21 14Z" fill="var(--fg)" />
      <path className="cat-ear cat-ear-r" d="M40 21 38.5 6.5 27 14Z" fill="var(--fg)" />
      <path d="M12.5 17 11.8 10.5 17 14Z" fill="var(--accent)" /><path d="M35.5 17 36.2 10.5 31 14Z" fill="var(--accent)" />
      <ellipse cx="24" cy="27" rx="17" ry="14.5" fill="var(--fg)" />
      <g className="cat-eyes">
        <ellipse cx="17.5" cy="25.5" rx="3.6" ry="4.2" fill="var(--bg)" /><ellipse cx="30.5" cy="25.5" rx="3.6" ry="4.2" fill="var(--bg)" />
        <g className="cat-pupils"><ellipse cx="17.5" cy="25.5" rx="1.5" ry="2.9" fill="var(--fg)" /><ellipse cx="30.5" cy="25.5" rx="1.5" ry="2.9" fill="var(--fg)" /></g>
      </g>
      <path d="M22.4 31.2h3.2L24 33Z" fill="var(--accent)" />
      <path d="M24 33v1.6m0 0c-1 1.5-3 1.6-4 .4m4-.4c1 1.5 3 1.6 4 .4" stroke="var(--bg)" strokeWidth="1.1" strokeLinecap="round" />
      <path d="M3.5 28.5 10 29.5M4 33.5l6-1.2M44.5 28.5 38 29.5M44 33.5l-6-1.2" stroke="var(--fg)" strokeWidth="1" strokeLinecap="round" opacity="0.55" />
    </svg>
  );
}
