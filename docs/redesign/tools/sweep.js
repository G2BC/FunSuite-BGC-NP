async (page) => {
  // Width sweep: for each scene, the box and content width of every strip-like menu at a range of viewport widths.
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(ARGS.base + '/#/');
  const out = [];
  let currentSample = null;
  for (const scene of ARGS.scenes) {
    if (scene.sample !== currentSample) {
      await page.evaluate((s) => { sessionStorage.setItem('funsuite_active_sample', s); sessionStorage.setItem('funsuite_active_sample_name', s); }, scene.sample);
      currentSample = scene.sample;
    }
    await page.goto(ARGS.base + '/' + scene.route);
    await page.reload();
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForFunction(() => document.querySelectorAll('nav[aria-label="Main Pipeline Navigation"] > button').length > 1, null, { timeout: 30000 }).catch(() => {});
    await page.waitForTimeout(1200);
    if (scene.tab) {
      await page.locator('[role="tablist"][aria-label="BGC inspection tabs"] [role="tab"]').nth(scene.tab - 1).click();
      await page.waitForTimeout(900);
    }
    const rows = [];
    for (const width of ARGS.widths) {
      await page.setViewportSize({ width, height: 900 });
      await page.waitForTimeout(250);
      const m = await page.evaluate(() => {
        const q = (sel) => { const el = document.querySelector(sel); return el ? { box: el.clientWidth, content: el.scrollWidth } : null; };
        const groups = [...document.querySelectorAll('main [role="group"], main [aria-label="Colour the genes by"]')].map((el) => ({ label: el.getAttribute('aria-label'), box: el.clientWidth, content: el.scrollWidth, height: Math.round(el.getBoundingClientRect().height) }));
        return {
          header: Math.round(document.querySelector('header').getBoundingClientRect().height),
          strip: q('nav[aria-label="Main Pipeline Navigation"]'),
          tabs: q('[role="tablist"][aria-label="BGC inspection tabs"]'),
          pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          wideScrollers: [...document.querySelectorAll('main [role="region"]')].filter((el) => el.scrollWidth > el.clientWidth + 1).map((el) => ({ label: (el.getAttribute('aria-label') || '').slice(0, 60), over: el.scrollWidth - el.clientWidth })),
          groups,
        };
      });
      rows.push({ width, ...m });
    }
    out.push({ scene: scene.name, rows });
  }
  return JSON.stringify(out);
}
