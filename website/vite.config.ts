import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Served at "/" by the gateway (dashboard at /ui, API at /v1), or deployed on its own as a static site.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/",
  build: { target: "es2022", sourcemap: false },
});
