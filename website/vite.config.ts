import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Served at "/" by the gateway. In development, API calls are proxied to a gateway on port 8000, or to
// GATEWAY_URL when that port is taken (GATEWAY_URL=http://localhost:8010 npm run dev).
const gateway = { target: process.env.GATEWAY_URL || "http://localhost:8000", changeOrigin: false };
export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/",
  server: { proxy: { "/v1": gateway, "/auth": gateway, "/docs": gateway, "/openapi.json": gateway, "/healthz": gateway } },
  // emptyOutDir is off so a rebuild never deletes files a running gateway is serving (an open tab would lose
  // its images and chunks mid-session). `npm run clean` clears old builds.
  build: { target: "es2022", sourcemap: false, emptyOutDir: false },
});
