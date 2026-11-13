import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Served at "/" by the gateway. In development, API calls are proxied to a gateway on port 8000.
const gateway = { target: "http://localhost:8000", changeOrigin: false };
export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/",
  server: { proxy: { "/v1": gateway, "/auth": gateway, "/docs": gateway, "/openapi.json": gateway, "/healthz": gateway } },
  build: { target: "es2022", sourcemap: false },
});
