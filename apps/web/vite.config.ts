import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev il frontend gira su :5173 e proxa l'API locale (avviata a parte).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/v1": { target: "http://127.0.0.1:8765", ws: true, changeOrigin: true },
      "/health": { target: "http://127.0.0.1:8765", changeOrigin: true },
    },
  },
});
