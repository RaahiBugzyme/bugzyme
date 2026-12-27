const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const base = process.env.MAIBEE_UI_TEST_BASE || 'http://127.0.0.1:4192';
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    for (const width of [320, 390, 1280]) {
      const context = await browser.newContext({ viewport: { width, height: 844 } });
      await context.addInitScript(() => localStorage.setItem('raahi.authToken.v1', 'mock-only'));
      const page = await context.newPage();
      let publishes = 0;
      const journey = { revision: 1, review_on_hold: true, can_discover: true, can_publish: false, published: false, data: { identity: { display_name: 'Member', date_of_birth: '1990-01-01' }, purposes: { selected: ['exploring'] }, preferences: { criteria: {}, discovery: { mode: 'global' }, by_intent: {} }, privacy: {}, review: { confirmed: false } }, completed: [], steps: ['identity', 'purposes', 'privacy', 'review'], cities: [], photos: [], catalogs: { exploring: [] } };
      await page.route('**/*', async route => {
        const url = new URL(route.request().url());
        if (url.origin === base && !url.pathname.startsWith('/api/') && !['/me', '/health'].includes(url.pathname)) return route.continue();
        let body = {};
        if (url.pathname === '/me') body = { id: 1, email: 'member@example.test', username: 'member' };
        else if (url.pathname === '/health') body = { status: 'ok' };
        else if (url.pathname === '/api/v1/journey') {
          if (route.request().method() === 'PATCH') {
            const patch = route.request().postDataJSON();
            journey.data[patch.section] = patch.value; journey.revision++;
            journey.can_publish = !!journey.data.review.confirmed;
          }
          body = journey;
        } else if (url.pathname === '/api/v1/journey/publish') { publishes++; journey.published = true; body = journey; }
        else if (url.pathname === '/api/v1/journey/discovery') body = { profiles: [{ user_id: 2, name: 'Pending Member', age: 30, bio: '', photo_url: '/api/v1/journey/photos/2/content', photos: [], shared_interests: [], review_pending: width !== 390, verification_status: width === 390 ? 'verified' : width === 1280 ? 'not_submitted' : 'pending', photo_review_status: width === 390 ? 'approved' : 'pending' }], next_cursor: null };
        else if (url.pathname === '/api/v1/journey/photos/2/content') return route.fulfill({ contentType: 'image/png', body: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aMioAAAAASUVORK5CYII=', 'base64'), headers: { 'access-control-allow-origin': '*' } });
        else if (url.pathname.includes('connections') || url.pathname.includes('conversations')) body = [];
        return route.fulfill({ contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(body) });
      });
      await page.goto(base + '/setup/review');
      await page.getByRole('checkbox', { name: 'I have reviewed my profile and privacy choices' }).check();
      const publish = page.getByRole('button', { name: 'Publish my profile' });
      await publish.click();
      await page.waitForURL('**/discover');
      await page.getByText(width === 390 ? 'Profile reviewed' : 'Review pending', { exact: true }).waitFor();
      await page.getByText(width === 390 ? 'Identity verified' : width === 1280 ? 'Not verified' : 'Verification pending', { exact: true }).waitFor();
      if (width !== 390) await page.getByText('Photo review pending', { exact: true }).waitFor();
      else assert.equal(await page.getByText('Photo review pending', { exact: true }).count(), 0);
      await page.waitForFunction(() => { const image = document.querySelector('img[alt="Pending Member"]'); return image?.complete && image.naturalWidth > 0; });
      assert.equal(publishes, 1);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      console.log(JSON.stringify({ width, pendingPhotoLoaded: true, accurateLabels: true, explicitPublication: true }));
      await context.close();
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
