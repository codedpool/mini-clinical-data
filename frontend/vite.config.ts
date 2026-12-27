import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The build goes into the Python package and is committed, so running the platform needs no Node.
export default defineConfig(({ command }) => ({
  plugins: [react()],
  base: command === "build" ? "/static/" : "/",
  build: {
    outDir: "../src/clinical_platform/api/static",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1200,
  },
  server: { proxy: { "/v1": "http://127.0.0.1:8000", "/live": "http://127.0.0.1:8000" } },
}));
