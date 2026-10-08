import path from "node:path";
import { defineConfig } from "vitest/config";

// Юнит-тесты чистой логики из lib/ (без браузера и без React). Сквозные тесты — в e2e/ (Playwright).
export default defineConfig({
  test: {
    environment: "node",
    include: ["lib/**/*.test.ts"],
    restoreMocks: true,
    unstubGlobals: true,
  },
  resolve: { alias: { "@": path.resolve(__dirname, ".") } },
});
