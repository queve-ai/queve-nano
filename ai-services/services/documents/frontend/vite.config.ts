/// <reference types="vitest/config" />
// The application of the documents (docs/design/documents.md, 3.4), built apart from the app of queve
// (docs/service-development-guide.md, 7.2), in two ES modules:
//   page.js              <queve-experts>, the `script` of its three [[page]] (static/documents/page.js): the lists of the
//                        experts and of the notebooks, which the shell of queve mounts
//   assets/app-<hash>.js the components of the collections (<queve-expert>, <queve-notebook>, <queve-my-documents>), in
//                        their own pages and in the minimal shell of the SDK. Its chunks (KaTeX, PDF.js, the editor) import
//                        it by this name, so the page loads it by this name too, from manifest.json (assets.py): another
//                        name would be a second copy of React
// scripts/service-dev.sh build runs it in a copy outside the repository (~/.cache/queve/service-dev/), with @queve/ui-kit
// of queve beside it (ui-kit/, the workspace), and the image of the portal in a stage of Node (portal/Dockerfile): its
// node_modules and its output never live in the repository.
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Its modules import each other by relative addresses: the pages work wherever the portal serves its static files.
  base: "./",
  build: {
    // static/documents/ of the service, where the shell of queve takes the script of its [[page]].
    outDir: process.env.QUEVE_SERVICE_OUT ?? "dist",
    emptyOutDir: true,
    manifest: "manifest.json",
    // The source maps, only in the image of the portal: "hidden", to GlitchTip and never to the web, as those of the app
    // of queve (docs/design/error-monitoring.md, 4.5); "inline" while it is developed (scripts/service-dev.sh watch).
    sourcemap: process.env.QUEVE_SERVICE_SOURCEMAPS === "inline" ? "inline" : process.env.QUEVE_SERVICE_SOURCEMAPS ? "hidden" : false,
    // The app (React, Radix, the Markdown of the answers) is about 180 kB compressed; what is heavy and not always needed
    // (KaTeX, PDF.js, the editor of the review) goes in its own chunks.
    chunkSizeWarningLimit: 700,
    rollupOptions: {
      input: { page: "src/page.ts", app: "src/main.tsx" },
      output: {
        entryFileNames: (chunk) => (chunk.name === "page" ? "page.js" : "assets/[name]-[hash].js"),
        chunkFileNames: "assets/[name]-[hash].js", assetFileNames: "assets/[name]-[hash][extname]",
      },
    },
  },
  test: {
    environment: "jsdom",
    // Its own tests, not those of @queve/ui-kit (its workspace), which are of queve.
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/test/setup.ts"],
    css: false,
    // Several waits of up to 12 s each (asyncUtilTimeout, src/test/setup.ts) fit in one test.
    testTimeout: 40000,
  },
});
