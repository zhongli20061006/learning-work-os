import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig(({ command }) => {
  const apiOrigin = process.env.LEARNING_OS_API_ORIGIN;
  if (command === "serve" && !apiOrigin) {
    throw new Error(
      "LEARNING_OS_API_ORIGIN is required. Start v0.3.3 with scripts/start-v033.ps1 -DevFrontend.",
    );
  }
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: apiOrigin ? { "/api": apiOrigin } : undefined,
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
      rollupOptions: {
        treeshake: false,
        output: {
          manualChunks: {
            react: ["react", "react-dom/client"],
            katex: ["katex"],
            markdown: ["react-markdown", "rehype-katex", "remark-gfm", "remark-math"],
          },
        },
      },
    },
  };
});
