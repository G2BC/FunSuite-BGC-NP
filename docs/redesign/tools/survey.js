async (page) => {
  // Survey of navigation-like controls in the rendered app, for one sample at one viewport size.
  // For every route (and, on the cluster page, every tab) it records each tab list, nav landmark, group of
  // pressed-state buttons, select, disclosure and in-app link, with its size and overflow, and saves a screenshot.
  await page.setViewportSize({ width: ARGS.width, height: ARGS.height });
  await page.goto(ARGS.base + '/#/');
  await page.evaluate((s) => {
    sessionStorage.setItem('funsuite_active_sample', s);
    sessionStorage.setItem('funsuite_active_sample_name', s);
  }, ARGS.sample);

  const collect = () => page.evaluate(() => {
    const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
    const box = (el) => { const r = el.getBoundingClientRect(); return { x: Math.round(r.x), y: Math.round(r.y + window.scrollY), w: Math.round(r.width), h: Math.round(r.height) }; };
    const visible = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
    const inHeader = (el) => !!el.closest('header');
    const inFooter = (el) => !!el.closest('footer');
    const where = (el) => inHeader(el) ? 'header' : inFooter(el) ? 'footer' : 'main';
    const nameOf = (el) => clean(el.getAttribute('aria-label')) || clean(el.textContent).slice(0, 90);
    const scroller = (el) => ({ clientWidth: el.clientWidth, scrollWidth: el.scrollWidth, overflowPx: el.scrollWidth - el.clientWidth });

    const tablists = [...document.querySelectorAll('[role="tablist"]')].filter(visible).map((el) => ({
      kind: 'tablist', where: where(el), label: el.getAttribute('aria-label'), ...scroller(el), box: box(el),
      items: [...el.querySelectorAll('[role="tab"]')].map((t) => ({ text: clean(t.textContent), selected: t.getAttribute('aria-selected') === 'true' })),
    }));
    const navs = [...document.querySelectorAll('nav')].filter(visible).map((el) => ({
      kind: 'nav', where: where(el), label: el.getAttribute('aria-label'), ...scroller(el), box: box(el),
      items: [...el.querySelectorAll('button, a')].filter(visible).map((t) => ({ text: clean(t.textContent), current: t.getAttribute('aria-current') })),
    }));
    // Groups of toggle buttons: siblings (same parent) that carry aria-pressed.
    const pressedParents = new Map();
    for (const b of document.querySelectorAll('button[aria-pressed]')) {
      if (!visible(b)) continue;
      const parent = b.parentElement;
      if (!pressedParents.has(parent)) pressedParents.set(parent, []);
      pressedParents.get(parent).push(b);
    }
    const toggles = [...pressedParents.entries()].map(([parent, buttons]) => ({
      kind: 'toggle-group', where: where(parent), label: parent.getAttribute('aria-label') || (parent.closest('[role="group"]') && parent.closest('[role="group"]').getAttribute('aria-label')) || null,
      role: parent.getAttribute('role'), ...scroller(parent), box: box(parent),
      items: buttons.map((b) => ({ text: nameOf(b), pressed: b.getAttribute('aria-pressed') === 'true' })),
    }));
    const radios = [...document.querySelectorAll('[role="radiogroup"]')].filter(visible).map((el) => ({
      kind: 'radiogroup', where: where(el), label: el.getAttribute('aria-label'), box: box(el),
      items: [...el.querySelectorAll('[role="radio"], input[type="radio"]')].map((r) => ({ text: nameOf(r), checked: r.getAttribute('aria-checked') === 'true' || r.checked === true })),
    }));
    const selects = [...document.querySelectorAll('select')].filter(visible).map((el) => {
      const lab = el.id && document.querySelector('label[for="' + el.id + '"]');
      return { kind: 'select', where: where(el), label: el.getAttribute('aria-label') || (lab ? clean(lab.textContent) : null), box: box(el), value: el.value,
        items: [...el.options].slice(0, 60).map((o) => ({ text: clean(o.textContent) })), optionCount: el.options.length };
    });
    const disclosures = [...document.querySelectorAll('details > summary')].filter(visible).map((el) => ({
      kind: 'details', where: where(el), text: clean(el.textContent).slice(0, 100), open: el.parentElement.open, box: box(el) }));
    const expanders = [...document.querySelectorAll('button[aria-expanded]')].filter(visible).map((el) => ({
      kind: 'expander', where: where(el), text: nameOf(el), expanded: el.getAttribute('aria-expanded') === 'true', box: box(el) }));
    const links = [...document.querySelectorAll('a[href^="#/"]')].filter(visible).map((el) => ({ where: where(el), text: clean(el.textContent).slice(0, 70), href: el.getAttribute('href') }));
    const linkSummary = {};
    for (const l of links) { const k = l.where + ' ' + l.href.replace(/BGC_[^?]+/, 'BGC_<id>'); linkSummary[k] = (linkSummary[k] || 0) + 1; }
    const buttons = [...document.querySelectorAll('main button')].filter(visible).map((b) => nameOf(b));
    const buttonSummary = {};
    for (const b of buttons) { const k = b.replace(/BGC_[A-Za-z0-9_.]+/g, 'BGC_<id>').replace(/\d+/g, 'N').slice(0, 70); buttonSummary[k] = (buttonSummary[k] || 0) + 1; }
    const scrollers = [...document.querySelectorAll('main *, header *')].filter((el) => {
      const cs = getComputedStyle(el);
      return /(auto|scroll)/.test(cs.overflowX) && el.scrollWidth > el.clientWidth + 1 && visible(el);
    }).map((el) => ({ tag: el.tagName.toLowerCase(), role: el.getAttribute('role'), label: el.getAttribute('aria-label'), where: where(el), ...scroller(el), box: box(el),
      holds: el.querySelector('table') ? 'table' : el.querySelector('svg') ? 'svg' : el.querySelector('button') ? 'buttons' : 'other' }));
    return {
      hash: location.hash,
      doc: { scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth, scrollHeight: document.documentElement.scrollHeight },
      headerHeight: document.querySelector('header') ? Math.round(document.querySelector('header').getBoundingClientRect().height) : null,
      headings: [...document.querySelectorAll('main h1, main h2, main h3')].filter(visible).slice(0, 40).map((h) => h.tagName.toLowerCase() + ' ' + clean(h.textContent).slice(0, 70)),
      tablists, navs, toggles, radios, selects, disclosures: disclosures.slice(0, 40), expanders: expanders.slice(0, 40),
      linkSummary, buttonSummary, scrollers,
    };
  });

  const out = [];
  for (const shot of ARGS.routes) {
    await page.goto(ARGS.base + '/' + shot.route);
    await page.reload();
    await page.waitForLoadState('networkidle').catch(() => {});
    await page.waitForTimeout(shot.wait ?? 1800);
    if (!shot.tabs) {
      const info = await collect();
      if (ARGS.shotDir) await page.screenshot({ path: `${ARGS.shotDir}/${shot.name}_${ARGS.width}.png` });
      out.push({ name: shot.name, route: shot.route, info });
      continue;
    }
    const count = await page.locator('[role="tablist"][aria-label="BGC inspection tabs"] [role="tab"]').count();
    for (let i = 0; i < count; i++) {
      const tab = page.locator('[role="tablist"][aria-label="BGC inspection tabs"] [role="tab"]').nth(i);
      const label = (await tab.textContent()).replace(/\s+/g, ' ').trim();
      await tab.click();
      await page.waitForLoadState('networkidle').catch(() => {});
      await page.waitForTimeout(1500);
      const info = await collect();
      if (ARGS.shotDir) {
        await page.evaluate(() => { const t = document.querySelector('[role="tablist"][aria-label="BGC inspection tabs"]'); window.scrollTo(0, t.getBoundingClientRect().top + window.scrollY - 170); });
        await page.waitForTimeout(300);
        await page.screenshot({ path: `${ARGS.shotDir}/${shot.name}_tab${i + 1}_${ARGS.width}.png` });
      }
      out.push({ name: `${shot.name}_tab${i + 1}`, route: shot.route, tab: label, info });
    }
  }
  return JSON.stringify(out);
}
