async (page) => {
  // How many Tab presses it takes, from the top of a cluster page, to reach the cluster's own tab strip; and the box of the track's figure.
  // ARGS: { base, sample, route, width, height }
  await page.setViewportSize({ width: ARGS.width, height: ARGS.height });
  await page.goto(ARGS.base + '/#/');
  await page.evaluate((s) => { sessionStorage.setItem('funsuite_active_sample', s); sessionStorage.setItem('funsuite_active_sample_name', s); }, ARGS.sample);
  await page.goto(ARGS.base + '/' + ARGS.route);
  await page.reload();
  await page.waitForLoadState('networkidle').catch(() => {});
  await page.waitForSelector('[role="tablist"][aria-label="BGC inspection tabs"]', { timeout: 30000 });
  await page.waitForTimeout(1500);
  await page.evaluate(() => { window.scrollTo(0, 0); document.activeElement && document.activeElement.blur(); });
  const stops = [];
  for (let i = 0; i < 400; i += 1) {
    await page.keyboard.press('Tab');
    const at = await page.evaluate(() => {
      const el = document.activeElement;
      if (!el || el === document.body) return null;
      const name = (el.getAttribute('aria-label') || el.textContent || el.getAttribute('title') || '').replace(/\s+/g, ' ').trim().slice(0, 50);
      return { tag: el.tagName.toLowerCase(), role: el.getAttribute('role'), name, inTablist: !!el.closest('[role="tablist"][aria-label="BGC inspection tabs"]'),
        inHeader: !!el.closest('header'), inTrack: !!el.closest('svg') || /track|zoom|export|colour/i.test(name) };
    });
    if (!at) continue;
    stops.push(at);
    if (at.inTablist) break;
  }
  const track = await page.evaluate(() => {
    const svgs = [...document.querySelectorAll('main svg')].map((s) => ({ w: Math.round(s.getBoundingClientRect().width), h: Math.round(s.getBoundingClientRect().height), parentW: Math.round(s.parentElement.getBoundingClientRect().width), viewBox: s.getAttribute('viewBox') }));
    const biggest = svgs.sort((a, b) => b.w * b.h - a.w * a.h)[0];
    const tablist = document.querySelector('[role="tablist"][aria-label="BGC inspection tabs"]');
    return { figure: biggest, tablistTop: Math.round(tablist.getBoundingClientRect().top + window.scrollY), tablistHeight: Math.round(tablist.getBoundingClientRect().height) };
  });
  return JSON.stringify({ tabPressesToFirstClusterTab: stops.length, beforeTheTabs: stops.length - 1, inHeader: stops.filter((s) => s.inHeader).length, names: stops.map((s) => `${s.tag}${s.role ? '[' + s.role + ']' : ''}: ${s.name}`), ...track });
}
