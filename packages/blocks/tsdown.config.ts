import { defineConfig } from "tsdown";

export default defineConfig({
  entry: ["src/*/index.ts", "src/charts/*/index.ts", "src/emoji-icon-picker/data.ts"],
  format: ["esm"],
  dts: true,
  platform: "neutral",
  // left as imports, so that Vite serves the pictures as files of the app that uses them
  external: [/^@plane\/blocks\/assets\//],
});
