import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Khi phát triển: frontend ở cổng 5173, chuyển tiếp /api sang backend ở cổng 8000.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
});
