/// <reference types="vitest/config" />
// What the chat has of its own in the browser, built apart from the app of queve (docs/service-development-guide.md, 7.2), in
// two ES modules:
//   page.js         <queve-chat>, the `script` of its two [[page]] (static/chat/page.js), which the shell of queve mounts
//   chat-attach.js  the window of the chat (docs/design/chat-processor.md), which LibreChat loads before its own code.
//                   The image of LibreChat names it by its address (docker/chat/Dockerfile): its name has no hash
// Neither uses React: it is among the dependencies because @queve/ui-kit asks for it (its peerDependencies).
// scripts/service-dev.sh build runs it in a copy outside the repository (~/.cache/queve/service-dev/), with @queve/ui-kit
// of queve beside it (ui-kit/, the workspace), and the image of the portal in a stage of Node (portal/Dockerfile): its
// node_modules and its output never live in the repository.
import { defineConfig } from "vite";

export default defineConfig({
  // Its modules import each other by relative addresses: they work wherever the portal serves its static files.
  base: "./",
  build: {
    // static/chat/ of the service, where the shell of queve takes the script of its [[page]].
    outDir: process.env.QUEVE_SERVICE_OUT ?? "dist",
    emptyOutDir: true,
    // The source maps, only in the image of the portal: "hidden", to GlitchTip and never to the web, as those of the app
    // of queve (docs/design/error-monitoring.md, 4.5); "inline" while it is developed (scripts/service-dev.sh watch).
    sourcemap: process.env.QUEVE_SERVICE_SOURCEMAPS === "inline" ? "inline" : process.env.QUEVE_SERVICE_SOURCEMAPS ? "hidden" : false,
    rollupOptions: {
      input: { page: "src/chat_frame/main.ts", "chat-attach": "src/chat_attach/main.ts" },
      output: { entryFileNames: "[name].js", chunkFileNames: "assets/[name]-[hash].js", assetFileNames: "assets/[name]-[hash][extname]" },
    },
  },
  test: {
    environment: "jsdom",
    // Its own tests, not those of @queve/ui-kit (its workspace), which are of queve.
    include: ["src/**/*.test.ts"],
    setupFiles: ["src/setup.ts"],
    css: false,
  },
});
