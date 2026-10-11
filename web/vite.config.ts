import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
const apiOrigin = process.env.LEARNING_OS_API_ORIGIN || "http://127.0.0.1:8000";
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": apiOrigin },
    fs: {
      deny: [
        ".env",
        ".env.*",
        "*.{crt,pem,key}",
        "**/.git/**",
        "**/test-results/**",
        "**/playwright-report/**",
        "**/artifacts/**",
        "**/data/control/**",
      ],
    },
  },
  build: {
    outDir: "dist",
    // Rollup 4.64 exhausts Node's heap while tree-shaking React 19's CJS
    // react-dom/client entry. Esbuild still performs production minification.
    rollupOptions: { treeshake: false },
  },
});
