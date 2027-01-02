// The frame of the AI services (src/container/): platform-adapter/container/Dockerfile builds it, and scripts/test.sh web tests it.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  base: "/static/container/",
  plugins: [react()],
  build: {
    outDir: process.env.FRONTEND_OUT ?? "dist-container",
    emptyOutDir: true,
    rollupOptions: { input: { container: "src/container/main.tsx" }, output: { entryFileNames: "[name].js" } },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    css: false,
    // Several waits of up to 5 s each (asyncUtilTimeout, src/test/setup.ts) fit in one test.
    testTimeout: 20000,
  },
});
