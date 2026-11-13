// Renders the site mark (Phosphor "ShareNetwork", bold) to public/favicon.svg in the accent colour (orange).
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { ShareNetworkIcon } from "@phosphor-icons/react/ssr";
import { writeFileSync } from "node:fs";

const svg = renderToStaticMarkup(createElement(ShareNetworkIcon, { weight: "bold", size: 32, color: "#e8551f" }));
writeFileSync(new URL("../public/favicon.svg", import.meta.url), svg);
console.log("wrote public/favicon.svg");
