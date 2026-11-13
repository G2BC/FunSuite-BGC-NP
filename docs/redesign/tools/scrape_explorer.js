async (page) => {
  // Reads the BGC Explorer of the running app as it is rendered: the filter controls, the table head, every row of
  // every page (the text of each cell, line by line), the pager and the organism panel. The mock-up of the cluster
  // list is built from this, so its columns and words are the app's own. It also measures how far the table scrolls
  // sideways at each width given.
  // ARGS: { base, samples: [{ key, name }], widths: [1280, 1440, 1920] }
  const out = {};
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(ARGS.base + '/#/');
  for (const sample of ARGS.samples) {
    await page.evaluate((s) => {
      sessionStorage.setItem('funsuite_active_sample', s);
      sessionStorage.setItem('funsuite_active_sample_name', s);
    }, sample.key);
    await page.goto(ARGS.base + '/#/bgcs');
    await page.reload();
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForSelector('table tbody tr', { timeout: 30000 });
    await page.waitForTimeout(1200);

    const readPage = () => page.evaluate(() => {
      const lines = (el) => (el.innerText || '').split('\n').map((s) => s.replace(/\s+/g, ' ').trim()).filter(Boolean);
      const table = document.querySelector('main table');
      return {
        head: [...table.querySelectorAll('thead th')].map((th) => th.textContent.replace(/\s+/g, ' ').trim()),
        rows: [...table.querySelectorAll('tbody tr')].map((tr) => ({
          name: tr.getAttribute('aria-label'),
          cells: [...tr.children].map((td) => lines(td)),
          controls: [...tr.querySelectorAll('button, a')].map((b) => b.getAttribute('aria-label') || b.textContent.trim()),
        })),
      };
    });

    const measureTable = (w) => page.evaluate((width) => {
      const scroller = document.querySelector('main table').parentElement;
      const firstRow = document.querySelector('main table tbody tr');
      return { width, innerWidth: window.innerWidth, docClient: document.documentElement.clientWidth, tableBox: scroller.clientWidth, tableContent: scroller.scrollWidth,
        overflowPx: scroller.scrollWidth - scroller.clientWidth, labelled: scroller.hasAttribute('aria-label'), firstRowTop: Math.round(firstRow.getBoundingClientRect().top + window.scrollY),
        rowHeights: [...document.querySelectorAll('main table tbody tr')].map((tr) => Math.round(tr.getBoundingClientRect().height)) };
    }, w);

    // The sideways overflow of the table's FIRST page at each width (it depends on the rows shown, so it is read before paging)
    const overflow = [];
    for (const width of ARGS.widths) {
      await page.setViewportSize({ width, height: 900 });
      await page.waitForTimeout(300);
      overflow.push(await measureTable(width));
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.waitForTimeout(300);

    const first = await readPage();
    const rows = [...first.rows];
    const perPage = [await measureTable(1440)];
    let pages = 1;
    for (;;) {
      const next = page.getByRole('button', { name: 'Next page' });
      if (!(await next.count()) || (await next.isDisabled())) break;
      await next.click();
      await page.waitForTimeout(250);
      rows.push(...(await readPage()).rows);
      perPage.push(await measureTable(1440));
      pages += 1;
      if (pages > 60) break;
    }

    const controls = await page.evaluate(() => {
      const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
      const table = document.querySelector('main table');
      const filters = [...document.querySelectorAll('main input, main select')].filter((el) => !table.contains(el)).map((el) => ({
        tag: el.tagName.toLowerCase(), type: el.getAttribute('type'), label: el.getAttribute('aria-label') || clean(document.querySelector(`label[for="${el.id}"]`)?.textContent),
        placeholder: el.getAttribute('placeholder'), options: el.tagName === 'SELECT' ? [...el.options].map((o) => clean(o.textContent)) : null,
      }));
      const pagerBox = [...document.querySelectorAll('main button')].find((b) => /Next page/.test(b.getAttribute('aria-label') || b.textContent))?.parentElement?.parentElement;
      const organism = document.querySelector('main')?.firstElementChild;
      return {
        filters,
        filterHeading: clean([...document.querySelectorAll('main h2, main h3')].map((h) => h.parentElement.textContent).find((t) => /Showing/.test(t)) || ''),
        slider: clean([...document.querySelectorAll('main label, main span, main div')].map((e) => (e.children.length ? '' : e.textContent)).find((t) => /Min MIBiG hit score/.test(t)) || ''),
        pager: pagerBox ? clean(pagerBox.innerText) : null,
        organismPanel: organism ? (organism.innerText || '').split('\n').map(clean).filter(Boolean) : null,
        notes: [...document.querySelectorAll('main [role="note"], main [role="status"]')].map((n) => clean(n.innerText)).slice(0, 6),
      };
    });

    out[sample.name] = { sample: sample.key, pagesRead: pages, head: first.head, rows, ...controls, overflow, overflowPerTablePage: perPage.map((m) => ({ overflowPx: m.overflowPx, rowHeights: m.rowHeights })) };
  }
  return JSON.stringify(out);
}
