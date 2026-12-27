import { build } from "vite";

await build({
  envDir: false,
  publicDir: false,
  build: { outDir: process.argv[2], emptyOutDir: false, rollupOptions: { input: "local-map.html" } },
});
