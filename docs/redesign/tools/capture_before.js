async (page) => {
  // "Before" captures of the current viewer at one viewport size, plus the measurements of every strip in each scene.
  // ARGS: { base, width, height, outDir, scenes: [{ id, slug, sample, route, tab?, stripEnd?, tabsEnd?, shot }] }
  //   shot: 'header' (clip of the sticky header), 'top' (viewport at scroll 0), 'tabs' (viewport with the cluster tab
  //         strip just under the header), 'full' (whole page), 'footer' (clip of the footer)
  const W = ARGS.width, H = ARGS.height;
  await page.setViewportSize({ width: W, height: H });
  await page.goto(ARGS.base + '/#/');
  let currentSample = null;
  const results = [];

  const measure = () => page.evaluate(() => {
    const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
    const describe = (el) => {
      if (!el) return null;
      const box = el.getBoundingClientRect();
      const items = [...el.querySelectorAll(':scope > button, :scope > a')].filter((b) => getComputedStyle(b).display !== 'none').map((b) => {
        const r = b.getBoundingClientRect();
        const left = r.left - box.left, right = r.right - box.left;
        const state = right <= 0.5 || left >= box.width - 0.5 ? 'hidden' : (left < -0.5 || right > box.width + 0.5 ? 'cut' : 'visible');
        return { label: clean(b.textContent), width: Math.round(r.width), state, current: b.getAttribute('aria-current') === 'page' || b.getAttribute('aria-selected') === 'true' };
      });
      return { clientWidth: el.clientWidth, scrollWidth: el.scrollWidth, overflowPx: el.scrollWidth - el.clientWidth, scrollLeft: Math.round(el.scrollLeft),
        top: Math.round(box.top + window.scrollY), items };
    };
    const header = document.querySelector('header');
    const main = document.querySelector('main');
    return {
      hash: location.hash,
      viewport: { width: window.innerWidth, height: window.innerHeight },
      page: { scrollWidth: document.documentElement.scrollWidth, scrollHeight: document.documentElement.scrollHeight },
      headerHeight: header ? Math.round(header.getBoundingClientRect().height) : null,
      mainColumnWidth: main ? Math.round(main.getBoundingClientRect().width) : null,
      headerStrip: describe(document.querySelector('nav[aria-label="Main Pipeline Navigation"]')),
      clusterTabs: describe(document.querySelector('[role="tablist"][aria-label="BGC inspection tabs"]')),
    };
  });

  for (const scene of ARGS.scenes) {
    if (scene.sample !== currentSample) {
      await page.evaluate((s) => {
        sessionStorage.setItem('funsuite_active_sample', s);
        sessionStorage.setItem('funsuite_active_sample_name', s);
      }, scene.sample);
      currentSample = scene.sample;
    }
    await page.goto(ARGS.base + '/' + scene.route);
    await page.reload();
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForFunction(() => document.querySelectorAll('nav[aria-label="Main Pipeline Navigation"] > button').length > 1, null, { timeout: 30000 }).catch(() => {});
    await page.waitForTimeout(1500);
    await page.evaluate(() => window.scrollTo(0, 0));

    if (scene.tab) {
      const tab = page.locator('[role="tablist"][aria-label="BGC inspection tabs"] [role="tab"]').nth(scene.tab - 1);
      await tab.click();
      await page.waitForLoadState('networkidle').catch(() => {});
      await page.waitForTimeout(1200);
    }
    if (scene.stripEnd) await page.evaluate(() => { const n = document.querySelector('nav[aria-label="Main Pipeline Navigation"]'); n.scrollLeft = n.scrollWidth; });
    if (scene.stripStart) await page.evaluate(() => { const n = document.querySelector('nav[aria-label="Main Pipeline Navigation"]'); n.scrollLeft = 0; });
    if (scene.tabsEnd) await page.evaluate(() => { const n = document.querySelector('[role="tablist"][aria-label="BGC inspection tabs"]'); n.scrollLeft = n.scrollWidth; });
    if (scene.tabsStart) await page.evaluate(() => { const n = document.querySelector('[role="tablist"][aria-label="BGC inspection tabs"]'); n.scrollLeft = 0; });

    const file = `${ARGS.outDir}/${scene.id}-${scene.slug}-${W}.png`;
    if (scene.shot === 'header') {
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.waitForTimeout(200);
      const m = await measure();
      await page.screenshot({ path: file, clip: { x: 0, y: 0, width: W, height: (m.headerHeight || 150) + 6 } });
    } else if (scene.shot === 'top') {
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.waitForTimeout(200);
      await page.screenshot({ path: file });
    } else if (scene.shot === 'tabs') {
      await page.evaluate(() => {
        const t = document.querySelector('[role="tablist"][aria-label="BGC inspection tabs"]');
        const h = document.querySelector('header').getBoundingClientRect().height;
        window.scrollTo(0, t.getBoundingClientRect().top + window.scrollY - h - 14);
      });
      await page.waitForTimeout(300);
      await page.screenshot({ path: file });
    } else if (scene.shot === 'full') {
      await page.screenshot({ path: file, fullPage: true });
    } else if (scene.shot === 'footer') {
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
      await page.waitForTimeout(300);
      const box = await page.locator('footer').boundingBox();
      await page.screenshot({ path: file, clip: { x: 0, y: Math.max(0, box.y - 6), width: W, height: Math.min(box.height + 6, H) } });
    }
    const m = await measure();
    results.push({ id: scene.id, slug: scene.slug, file: `${scene.id}-${scene.slug}-${W}.png`, sample: scene.sample, route: scene.route, tab: scene.tab || null, shot: scene.shot, what: scene.what, measured: m });
  }
  return JSON.stringify(results);
}
