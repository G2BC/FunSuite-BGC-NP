async (page) => {
  // The whole-sample pages of the current app ("the first layer of menus"), for one or more samples: a capture of each
  // page and a survey of what it shows (headings, tables with their column heads and row counts, figures, tiles).
  // The capture is clipped to `maxHeight` px from the top; the survey always reads the whole page.
  // ARGS: { base, width, height, maxHeight, outDir, samples: [{ key, tag }], routes: [{ id, slug, route }] }
  const W = ARGS.width, H = ARGS.height;
  await page.setViewportSize({ width: W, height: H });
  await page.goto(ARGS.base + '/#/');
  const out = [];
  for (const sample of ARGS.samples) {
    await page.evaluate((s) => {
      sessionStorage.setItem('funsuite_active_sample', s);
      sessionStorage.setItem('funsuite_active_sample_name', s);
    }, sample.key);
    for (const scene of ARGS.routes) {
      await page.goto(ARGS.base + '/' + scene.route);
      await page.reload();
      await page.waitForLoadState('networkidle').catch(() => {});
      await page.waitForFunction(() => document.querySelectorAll('nav[aria-label="Main Pipeline Navigation"] > button').length > 1, null, { timeout: 30000 }).catch(() => {});
      await page.waitForTimeout(1800);
      await page.evaluate(() => window.scrollTo(0, 0));

      const survey = await page.evaluate(() => {
        const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
        const main = document.querySelector('main');
        const top = (el) => Math.round(el.getBoundingClientRect().top + window.scrollY);
        const visible = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
        const headings = [...main.querySelectorAll('h1, h2, h3, h4')].filter(visible).map((h) => ({ level: h.tagName.toLowerCase(), text: clean(h.textContent).slice(0, 140), top: top(h) }));
        const tables = [...main.querySelectorAll('table')].filter(visible).map((t) => ({
          name: clean(t.getAttribute('aria-label') || t.querySelector('caption')?.textContent || '').slice(0, 160),
          head: [...t.querySelectorAll('thead th')].map((th) => clean(th.textContent)),
          rows: t.querySelectorAll('tbody tr').length,
          top: top(t), height: Math.round(t.getBoundingClientRect().height),
          overflowPx: t.parentElement ? t.parentElement.scrollWidth - t.parentElement.clientWidth : 0,
        }));
        const figures = [...main.querySelectorAll('svg[role="img"], svg[aria-label], figure')].filter(visible).map((f) => ({
          name: clean(f.getAttribute('aria-label') || f.querySelector('title')?.textContent || f.querySelector('figcaption')?.textContent || '').slice(0, 200),
          top: top(f), width: Math.round(f.getBoundingClientRect().width), height: Math.round(f.getBoundingClientRect().height),
        })).filter((f) => f.name && f.height >= 40);
        // "Tiles": small blocks that hold a short label and a prominent value (the app's KPI cards)
        const tiles = [...main.querySelectorAll('div')].filter((d) => /rounded/.test(d.className || '') && d.children.length >= 1 && d.children.length <= 4 && visible(d))
          .map((d) => ({ text: clean(d.innerText).slice(0, 220), top: top(d), w: Math.round(d.getBoundingClientRect().width), h: Math.round(d.getBoundingClientRect().height) }))
          .filter((t) => t.h >= 60 && t.h <= 220 && t.w >= 180 && t.w <= 420 && t.text.length >= 6 && /\d/.test(t.text));
        const notes = [...main.querySelectorAll('[role="note"], [role="status"], [role="alert"]')].filter(visible).map((n) => clean(n.innerText).slice(0, 260));
        const controls = [...main.querySelectorAll('button, a[href], select, input')].filter(visible).length;
        return {
          hash: location.hash, pageHeight: document.documentElement.scrollHeight, mainText: clean(main.innerText).length,
          headings, tables, figures, tiles: tiles.slice(0, 14), notes: notes.slice(0, 12), controls,
        };
      });

      const file = `${scene.id}-${scene.slug}-${sample.tag}-${W}.png`;
      const clipHeight = Math.min(survey.pageHeight, ARGS.maxHeight || survey.pageHeight);
      await page.screenshot({ path: `${ARGS.outDir}/${file}`, fullPage: true, clip: { x: 0, y: 0, width: W, height: clipHeight } });
      out.push({ sample: sample.key, tag: sample.tag, route: scene.route, file, clippedAt: clipHeight < survey.pageHeight ? clipHeight : null, ...survey });
    }
  }
  return JSON.stringify(out);
}
