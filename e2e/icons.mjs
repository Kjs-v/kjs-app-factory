// Makes the app icons from the SVG files: node icons.mjs
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";
const b = await chromium.launch({ channel: "chrome" });
const p = await b.newPage({ viewport: { width: 1024, height: 1024 } });
for (const n of ["icon", "icon-front"]) {
  await p.setContent(`<style>*{margin:0}svg{display:block}</style>${readFileSync(`../mobile/assets/${n}.svg`, "utf8")}`);
  await p.screenshot({ path: `../mobile/assets/${n}.png`, omitBackground: n !== "icon" });
}
await b.close();
