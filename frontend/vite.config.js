import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/ingest": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/jobs": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/query": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/ask": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/chat": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/applications": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/application": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/repo": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/health": { target: "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
});
