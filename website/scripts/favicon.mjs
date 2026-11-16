// Writes the site mark (the routing glyph from src/components/ui.tsx, without its animation) to public/favicon.svg.
import { writeFileSync } from "node:fs";

const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none"><rect width="32" height="32" rx="9" fill="#e8551f"/><path d="M9.5 16C17 16 14.5 23.5 22.5 23.5" stroke="#0e0e0d" stroke-opacity=".36" stroke-width="2.6" stroke-linecap="round"/><path d="M9.5 16C17 16 14.5 8.5 22.5 8.5" stroke="#0e0e0d" stroke-width="2.6" stroke-linecap="round"/><circle cx="22.5" cy="23.5" r="2.5" fill="#e8551f" stroke="#0e0e0d" stroke-opacity=".36" stroke-width="1.8"/><circle cx="9.5" cy="16" r="3.1" fill="#0e0e0d"/><circle cx="22.5" cy="8.5" r="3.3" fill="#0e0e0d"/></svg>`;
writeFileSync(new URL("../public/favicon.svg", import.meta.url), svg + "\n");
console.log("wrote public/favicon.svg");
