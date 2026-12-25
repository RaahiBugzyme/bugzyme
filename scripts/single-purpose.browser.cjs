const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const catalog = require('../bugzyme-backend/app/resources/journey-catalog.json');
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const results = [];
  fs.mkdirSync('test-results/single-purpose', { recursive: true });
  try {
    for (const theme of ['genz', 'zillenial', 'millennial']) for (const width of [320, 375, 390, 430, 768, 1024, 1440]) {
      const context = await browser.newContext({ viewport: { width, height: 844 } });
      await context.addInitScript(theme => { localStorage.setItem('raahi.authToken.v1', 'local-radio-test'); localStorage.setItem('raahiGenerationTheme.v1', theme); }, theme);
      const page = await context.newPage();
      const errors = []; page.on('pageerror', error => errors.push(error.message));
      const state = { revision: 0, data: { welcome: { theme }, identity: { date_of_birth: '1995-01-01' }, purposes: { selected: [] }, preferences: { criteria: {}, discovery: { mode: 'global' }, by_intent: {} } }, completed: [], steps: catalog.steps, next_step: 'purposes', catalogs: {}, photos: [], cities: [] };
      await page.route('**/*', async route => {
        const url = new URL(route.request().url());
        if (url.hostname === '127.0.0.1' && url.port === '4192') return route.continue();
        let body = {};
        if (url.pathname === '/me') body = { id: 1, username: 'test', full_name: 'Test member' };
        else if (url.pathname === '/api/v1/journey') {
          if (route.request().method() === 'PATCH') {
            const payload = route.request().postDataJSON();
            if (payload.section === 'purposes') assert.equal(payload.value.selected.length, 1);
            state.data[payload.section] = payload.value; state.revision += 1;
          }
          body = state;
        }
        return route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(body) });
      });
      await page.goto('http://127.0.0.1:4192/setup/purposes', { waitUntil: 'domcontentloaded' });
      await page.getByRole('radiogroup', { name: 'Connection purpose' }).waitFor();
      assert.equal(await page.getByRole('radio').count(), 7);
      for (const purpose of catalog.purposes) {
        await page.getByRole('radio', { name: purpose.label, exact: true }).check();
        assert.equal(await page.locator('input[name="connection-purpose"]:checked').count(), 1);
      }
      await page.getByRole('radio', { name: 'Dating', exact: true }).check();
      await page.getByRole('radio', { name: 'Dating', exact: true }).focus(); await page.keyboard.press('ArrowDown');
      assert.equal(await page.getByRole('radio', { name: 'Long-term relationship', exact: true }).isChecked(), true);
      assert.equal(await page.locator('input[name="connection-purpose"]:checked').count(), 1);
      await page.getByRole('radio', { name: 'Dating', exact: true }).check();
      await page.getByRole('button', { name: 'Save & continue' }).click();
      await page.waitForURL('**/setup/boundaries');
      assert.deepEqual(state.data.purposes.selected, ['dating']);
      await page.goto('http://127.0.0.1:4192/setup/purposes', { waitUntil: 'domcontentloaded' });
      await page.getByRole('radio', { name: 'Dating', exact: true }).waitFor();
      assert.equal(await page.getByRole('radio', { name: 'Dating', exact: true }).isChecked(), true);
      assert.equal(await page.locator('input[name="connection-purpose"]:checked').count(), 1);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      if (width === 390) await page.screenshot({ path: `test-results/single-purpose/${theme}-390.png`, fullPage: true });
      assert.deepEqual(errors, []);
      results.push({ theme, width, sevenChoices: true, singleSelection: true, keyboard: true, persisted: true });
      await context.close();
    }
    fs.writeFileSync('test-results/single-purpose/results.json', JSON.stringify(results, null, 2));
    console.log(JSON.stringify({ passed: results.length, choicesCheckedPerViewport: 7, browserErrors: [] }));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
