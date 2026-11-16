// Writes the site mark (the route-shaped N from src/components/ui.tsx, on a dark tile) to public/favicon.svg.
import { writeFileSync } from "node:fs";

const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#0e0e0d"/><path d="M9 23V9l14 14V9" fill="none" stroke="#f7f7f5" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/><circle cx="23" cy="9" r="4.2" fill="#ff6b3d" stroke="#0e0e0d" stroke-width="1.6"/></svg>`;
writeFileSync(new URL("../public/favicon.svg", import.meta.url), svg + "\n");
console.log("wrote public/favicon.svg");
