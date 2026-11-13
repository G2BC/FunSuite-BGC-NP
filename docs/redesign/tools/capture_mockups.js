async (page) => {
  // The static mock-ups in a real browser.
  // ARGS: { base, mode: 'widths' | 'capture', pages: [name], sizes: [[w, h]], outDir?, blockFonts?, kinds?: { name: kind }, suffix?, fullPage?: [name] }
  //   mode 'widths'  : the natural width of every item of the view menu (for the More rule), read at a wide window
  //   mode 'capture' : one screenshot per page and size, with the measurements of both bars, the pickers and the table
  //   blockFonts     : refuse the web fonts, to measure with the system's fallback fonts
  //   fullPage       : the pages photographed from top to bottom (the dashboards and the gene table), not only the window
  if (ARGS.blockFonts) {
    await page.route(/fonts\.(googleapis|gstatic)\.com/, (route) => route.abort());
  }
  const open = async (name) => {
    await page.goto(ARGS.base + '/' + name + '.html');
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(200);
  };

  if (ARGS.mode === 'widths') {
    const out = {};
    await page.setViewportSize({ width: 1920, height: 900 });
    for (const name of ARGS.pages) {
      await open(name);
      out[ARGS.kinds[name]] = await page.evaluate(() => {
        const nav = document.querySelector('nav.bar-views');
        const left = nav.getBoundingClientRect().left;
        const items = [...nav.querySelectorAll(':scope > a.view')];
        const more = nav.querySelector('.more');
        more.style.display = 'block';
        const moreWidth = more.getBoundingClientRect().width;
        more.style.display = '';
        return {
          labels: items.map((a) => a.textContent.replace(/\s+/g, ' ').trim()),
          rights: items.map((a) => Math.round((a.getBoundingClientRect().right - left) * 100) / 100),
          widths: items.map((a) => Math.round(a.getBoundingClientRect().width * 100) / 100),
          more: Math.round(moreWidth * 100) / 100,
          fonts: [...new Set([...document.fonts].filter((f) => f.status === 'loaded').map((f) => f.family))],
        };
      });
    }
    return JSON.stringify(out);
  }

  const out = [];
  for (const [width, height] of ARGS.sizes) {
    await page.setViewportSize({ width, height });
    for (const name of ARGS.pages) {
      await open(name);
      const m = await page.evaluate(() => {
        const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
        const shown = (el) => el && getComputedStyle(el).display !== 'none' && el.getBoundingClientRect().width > 0;
        const box = (sel) => { const el = document.querySelector(sel); return el ? { client: el.clientWidth, scroll: el.scrollWidth, height: Math.round(el.getBoundingClientRect().height) } : null; };
        const nav = document.querySelector('nav.bar-views');
        const views = nav ? [...nav.querySelectorAll(':scope > a.view')] : [];
        const more = nav ? nav.querySelector('.more') : null;
        const visible = views.filter(shown);
        const lastThing = more && shown(more) ? more : visible[visible.length - 1];
        const context = document.querySelector('.bar-context');
        const contextRight = context ? Math.max(...[...context.children].filter(shown).map((el) => el.getBoundingClientRect().right)) : null;
        const table = document.querySelector('main table');
        const rows = table ? [...table.querySelectorAll('tbody tr')].map((tr) => Math.round(tr.getBoundingClientRect().height)) : [];
        const scroller = table ? table.parentElement : null;
        const fonts = [...new Set([...document.fonts].filter((f) => f.status === 'loaded').map((f) => f.family))];
        const pop = [...document.querySelectorAll('details[open] > .pop')].map((p) => { const r = p.getBoundingClientRect(); return { left: Math.round(r.left), right: Math.round(r.right), bottom: Math.round(r.bottom) }; });
        // the grey note at the top is outside the design: positions are given from the top of the design
        const noteHeight = Math.round(document.querySelector('.mock-note')?.getBoundingClientRect().height || 0);
        const fromDesignTop = (el) => (el ? Math.round(el.getBoundingClientRect().top + window.scrollY) - noteHeight : null);
        return {
          innerWidth: window.innerWidth, layoutWidth: document.documentElement.clientWidth, noteHeight,
          pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          bars: box('.bars'), contextBar: box('.bar-context'), viewBar: box('.bar-views'),
          contextRight: contextRight === null ? null : Math.round(contextRight),
          views: visible.map((a) => `${clean(a.textContent)}:${Math.round(a.getBoundingClientRect().width)}`),
          viewsInMore: views.length - visible.length, moreShown: !!(more && shown(more)),
          lastViewRight: lastThing ? Math.round(lastThing.getBoundingClientRect().right) : null,
          pickers: [...document.querySelectorAll('summary.picker')].map((p) => {
            const head = p.querySelector('.val .head'), cap = p.querySelector('.cap');
            return { id: clean(p.querySelector('.val').textContent), width: Math.round(p.getBoundingClientRect().width),
              idCut: head.scrollWidth > head.clientWidth + 0.5, captionCut: cap.scrollWidth > cap.clientWidth + 0.5 };
          }),
          popovers: pop,
          aboutLink: (() => { const a = document.querySelector('.app-links a[aria-label="About FunSuite-BGC-NP"]'); if (!a) return null;
            const label = [...a.querySelectorAll('span')].find((x) => getComputedStyle(x).display !== 'none');
            return { shown: clean(label ? label.textContent : a.textContent), width: Math.round(a.getBoundingClientRect().width) }; })(),
          h1: clean(document.querySelector('h1')?.textContent), title: document.title,
          headingTop: fromDesignTop(document.querySelector('h1')), viewTitleTop: fromDesignTop(document.querySelector('.view-title')),
          firstPanelTop: fromDesignTop(document.querySelector('.panel')),
          table: table ? { rows: rows.length, rowMin: Math.min(...rows), rowMax: Math.max(...rows), rowMean: Math.round(rows.reduce((a, b) => a + b, 0) / rows.length * 10) / 10,
            overflowPx: scroller.scrollWidth - scroller.clientWidth, firstRowTop: fromDesignTop(table.querySelector('tbody tr')) } : null,
          fonts,
          // the dashboards: where the figure and the sections stand, and whether anything in them meets or overflows
          pageHeight: document.documentElement.scrollHeight,
          hero: (() => { const h = document.querySelector('.hero'); return h ? { top: fromDesignTop(h), height: Math.round(h.getBoundingClientRect().height) } : null; })(),
          sectionsTop: fromDesignTop(document.querySelector('.dash-cols, .sec.full')),
          sections: [...document.querySelectorAll('.sec .sec-head h2')].map((h) => clean(h.textContent)),
          glyphs: document.querySelectorAll('.glyph').length,
          flags: document.querySelectorAll('.flag').length,
          flagOverlaps: (() => {
            let n = 0;
            for (const box of document.querySelectorAll('.flags')) {
              const r = [...box.querySelectorAll('.flag')].map((f) => f.getBoundingClientRect());
              for (let i = 0; i < r.length; i++) for (let j = i + 1; j < r.length; j++) {
                if (r[i].left < r[j].right - 1 && r[j].left < r[i].right - 1 && r[i].top < r[j].bottom - 1 && r[j].top < r[i].bottom - 1) n += 1;
              }
            }
            return n;
          })(),
          flagsOutside: (() => {
            let n = 0;
            for (const box of document.querySelectorAll('.flags')) {
              const b = box.getBoundingClientRect();
              for (const f of box.querySelectorAll('.flag')) { const r = f.getBoundingClientRect(); if (r.left < b.left - 1 || r.right > b.right + 1) n += 1; }
            }
            return n;
          })(),
          // marks of the figures and bars that are in the page and are drawn with no size (a lost style rule shows here)
          marks: document.querySelectorAll('.pair i, td.bar i, .seg-bar i, .glyph svg, .unit, svg.track polygon, .tm, .st, .sw, .vb i, .u-col i, .pt, .st-bar i, .donut svg circle, .ring circle, .strip-ctx i, .sm-row i, .hb i, .fam-id, .colbar span i, .bc-row i, .ic-col div, .cv-bar, .lp-track i, .sp-track i, img.mol, .mk, .dom-chips i').length,
          emptyMarks: [...document.querySelectorAll('.pair i, td.bar i, .seg-bar i, .glyph svg, .unit, svg.track polygon, .tm, .st, .sw, .vb i, .u-col i, .pt, .st-bar i, .donut svg circle, .ring circle, .strip-ctx i, .sm-row i, .hb i, .fam-id, .colbar span i, .bc-row i, .ic-col div, .cv-bar, .lp-track i, .sp-track i, img.mol, .mk, .dom-chips i')]
            .filter((el) => { const r = el.getBoundingClientRect(); return r.width < 0.5 || r.height < 0.5; }).slice(0, 5)
            .map((el) => `${el.tagName.toLowerCase()}.${String(el.getAttribute('class') || '').split(' ')[0]} in ${String(el.parentElement.getAttribute('class') || el.parentElement.tagName).split(' ')[0]}`),
          // anything in the page's content that is wider than the box that holds it, outside a labelled scroller
          overflowing: [...document.querySelectorAll('main *')].filter((el) => el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1
            && getComputedStyle(el).overflowX === 'visible' && !el.closest('svg') && !el.closest('.pop')).slice(0, 5).map((el) => `${el.tagName.toLowerCase()}.${String(el.className).split(' ')[0]}: ${el.scrollWidth} in ${el.clientWidth}`),
        };
      });
      if (ARGS.outDir) await page.screenshot({ path: `${ARGS.outDir}/${name}-${width}${ARGS.suffix || ''}.png`, fullPage: (ARGS.fullPage || []).includes(name) });
      out.push({ page: name, width, height, fontsBlocked: !!ARGS.blockFonts, ...m });
    }
  }
  return JSON.stringify(out);
}
