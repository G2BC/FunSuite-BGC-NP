async (page) => {
  // Reads tables of the running app as they are rendered: the column heads and, for every row of every table page, the
  // text of each cell line by line. The mock-ups of the gene table use these words, so their columns and cell wording
  // are the app's own and not written from memory.
  // ARGS: { base, jobs: [{ sample, route, tables: [{ key, match }] }] }   `match` is a regular expression tried against
  //        the table's accessible name (aria-label of the table or of its scroll region, or its caption)
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(ARGS.base + '/#/');
  const out = {};
  for (const job of ARGS.jobs) {
    await page.evaluate((s) => {
      sessionStorage.setItem('funsuite_active_sample', s);
      sessionStorage.setItem('funsuite_active_sample_name', s);
    }, job.sample);
    await page.goto(ARGS.base + '/' + job.route);
    await page.reload();
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForSelector('main table tbody tr', { timeout: 30000 });
    await page.waitForTimeout(1500);

    const read = (match) => page.evaluate((pattern) => {
      const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
      const lines = (el) => (el.innerText || '').split('\n').map(clean).filter(Boolean);
      const nameOf = (t) => [t.getAttribute('aria-label'), t.querySelector('caption')?.textContent, t.closest('[role="region"]')?.getAttribute('aria-label')].map(clean).filter(Boolean).join(' | ');
      const table = [...document.querySelectorAll('main table')].find((t) => new RegExp(pattern, 'i').test(nameOf(t)));
      if (!table) return null;
      return {
        name: nameOf(table),
        head: [...table.querySelectorAll('thead th')].map((th) => clean(th.textContent)),
        rows: [...table.querySelectorAll('tbody tr')].map((tr) => [...tr.children].map((td) => lines(td))),
      };
    }, match);

    for (const wanted of job.tables) {
      const first = await read(wanted.match);
      if (!first) { out[`${job.sample}|${wanted.key}`] = null; continue; }
      const rows = [...first.rows];
      let pages = 1;
      for (;;) {
        const next = page.getByRole('button', { name: /^Next page/ }).first();
        if (!(await next.count()) || (await next.isDisabled())) break;
        await next.click();
        await page.waitForTimeout(250);
        const more = await read(wanted.match);
        if (!more || !more.rows.length) break;
        rows.push(...more.rows);
        pages += 1;
        if (pages > 40) break;
      }
      out[`${job.sample}|${wanted.key}`] = { sample: job.sample, route: job.route, name: first.name, head: first.head, pagesRead: pages, rows };
    }
  }
  return JSON.stringify(out);
}
