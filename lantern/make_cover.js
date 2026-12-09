// Render lantern/cover.html to lantern/src/cover.png (1200x750).
// Needs Playwright; run by hand when the cover should change:  node lantern/make_cover.js
const { chromium } = require("playwright");
const path = require("path");
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 750 }, deviceScaleFactor: 1 });
  await page.goto("file://" + path.resolve(__dirname, "cover.html"));
  await page.screenshot({ path: path.resolve(__dirname, "src", "cover.png") });
  await browser.close();
  console.log("wrote lantern/src/cover.png");
})();
