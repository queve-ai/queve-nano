/// <reference types="vitest/config" />
// The pages of agentplugins (the skills and the MCP servers), built apart from the app of queve (docs/service-development-guide.md, 7.2): one
// ES module, the `script` of its six [[page]] (static/agentplugins/page.js), with React and @queve/ui-kit inside it.
// scripts/service-dev.sh build runs it in a copy outside the repository (~/.cache/queve/service-dev/), with @queve/ui-kit
// of queve beside it (ui-kit/, the workspace), and the image of the portal in a stage of Node (portal/Dockerfile): its
// node_modules and its output never live in the repository.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // Its modules import each other by relative addresses: the page works wherever the portal serves its static files.
  base: "./",
  build: {
    // static/agentplugins/ of the service, where the shell of queve takes the script of its [[page]].
    outDir: process.env.QUEVE_SERVICE_OUT ?? "dist",
    emptyOutDir: true,
    // The source maps, only in the image of the portal: "hidden", to GlitchTip and never to the web, as those of the app
    // of queve (docs/design/error-monitoring.md, 4.5); "inline" while it is developed (scripts/service-dev.sh watch).
    sourcemap: process.env.QUEVE_SERVICE_SOURCEMAPS === "inline" ? "inline" : process.env.QUEVE_SERVICE_SOURCEMAPS ? "hidden" : false,
    rollupOptions: {
      input: { page: "src/page.tsx" },
      output: { entryFileNames: "[name].js", chunkFileNames: "assets/[name]-[hash].js", assetFileNames: "assets/[name]-[hash][extname]" },
    },
  },
  test: {
    environment: "jsdom",
    // Its own tests, not those of @queve/ui-kit (its workspace), which are of queve.
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/setup.ts"],
    css: false,
    // Several waits of up to 5 s each (asyncUtilTimeout, src/setup.ts) fit in one test.
    testTimeout: 20000,
  },
});
