const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const catalog = require('../bugzyme-backend/app/resources/journey-catalog.json');
const base = 'http://127.0.0.1:4192';
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const results = [];
  fs.mkdirSync('test-results/illustrated-setup', { recursive: true });
  try {
    for (const theme of ['genz', 'zillenial', 'millennial']) for (const width of [320, 390, 1280]) {
      const context = await browser.newContext({ viewport: { width, height: 844 } });
      await context.addInitScript(value => { localStorage.setItem('raahi.authToken.v1', 'mock-only'); localStorage.setItem('raahiGenerationTheme.v1', value) }, theme);
      const page = await context.newPage(); const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      const data = Object.fromEntries(catalog.steps.map(step => [step, {}]));
      Object.assign(data, { welcome: { theme }, identity: { display_name: 'Test member', gender: 'female', date_of_birth: '1995-01-01' }, purposes: { selected: ['dating'] }, lifestyle: { education: 'Bachelors', work: 'Designer' }, education_work: { education: 'Bachelors', work: 'Designer' }, preferences: { criteria: {}, discovery: { mode: 'global' }, by_intent: {} } });
      const journey = { revision: 1, data, steps: catalog.steps, completed: ['identity'], photos: [], cities: [], catalogs: { dating: [] }, review_on_hold: true, can_discover: false, published: false, upload_requirements: { categories: [], count: 0, ready: false } };
      await page.route('**/*', async route => {
        const url = new URL(route.request().url());
        if (url.origin === base && !url.pathname.startsWith('/api/') && !['/me', '/health'].includes(url.pathname)) return route.continue();
        let response = {};
        if (url.pathname === '/health') response = { status: 'ok' };
        else if (url.pathname === '/me') response = { id: 1, username: 'member' };
        else if (url.pathname === '/api/v1/journey') {
          if (route.request().method() === 'PATCH') { const patch = route.request().postDataJSON(); data[patch.section] = patch.value; journey.revision++; }
          response = journey;
        } else if (url.pathname === '/api/v1/verification/status') response = { verification_available: true, verifications: [], current_status: 'unverified' };
        else if (url.pathname.includes('connections') || url.pathname.includes('conversations')) response = [];
        await route.fulfill({ contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(response) });
      });
      for (const step of ['interests', 'personality', 'communication', 'lifestyle', 'education_work']) {
        await page.goto(base + '/setup/' + step);
        await page.locator('.journey-panel h1').waitFor();
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
        const choices = page.locator('.journey-choices > div > button');
        if (await choices.count()) {
          const grid = await page.locator('.journey-choices > div').first().evaluate(element => ({ display: getComputedStyle(element).display, columns: getComputedStyle(element).gridTemplateColumns.split(' ').length }));
          assert.equal(grid.display, 'grid'); assert.equal(grid.columns, width >= 900 ? 3 : 2);
        }
        assert.equal(await choices.count(), await page.locator('.journey-choices > div > button > .choice-art').count());
        assert.equal(await choices.evaluateAll(buttons => buttons.some(button => /\p{Extended_Pictographic}/u.test(button.textContent))), false);
        if (step === 'interests') {
          await page.getByLabel('Search Interests', { exact: true }).fill('books');
          const books = page.getByRole('button', { name: 'Books', exact: true });
          assert.equal(await books.locator('.choice-art-book').count(), 1);
          const saved = page.waitForResponse(response => response.url().endsWith('/api/v1/journey') && response.request().method() === 'PATCH');
          await books.click(); await saved;
          assert.equal(await books.getAttribute('aria-pressed'), 'true');
          await page.getByLabel('Search Interests', { exact: true }).fill('');
        }
        if (step === 'lifestyle') assert.equal(await page.getByLabel('Education', { exact: true }).count(), 0);
        if (step === 'education_work') {
          assert.equal(await page.getByRole('heading', { name: 'Education & Work', exact: true }).count(), 1);
          assert.equal(await page.getByLabel('Education', { exact: true }).inputValue(), 'Bachelors');
        }
        await page.screenshot({ path: `test-results/illustrated-setup/${step}-${theme}-${width}.png`, fullPage: true });
        results.push({ theme, width, step });
      }
      await page.goto(base + '/setup/verification');
      await page.getByRole('button', { name: 'Continue to my profile', exact: true }).waitFor();
      assert.equal(await page.getByRole('button', { name: 'Continue to my profile', exact: true }).isEnabled(), true);
      assert.equal(await page.locator('.verification-summary').innerText(), 'You can continue without verification for now. Your uploads stay private.');
      assert.equal(await page.getByText(/Choose any two/).count(), 0);
      assert.deepEqual(errors, []);
      await context.close();
    }
    console.log(JSON.stringify({ illustratedScreens: results.length, themes: 3, widths: [320, 390, 1280], semanticCustomSvg: true, accessibleSelectionAndSearch: true, educationSeparate: true, verificationOptionalCopyConsistent: true, browserErrors: [] }));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
