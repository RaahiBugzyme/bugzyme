const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const results = [];
  try {
    for (const width of [390, 1280]) {
      const context = await browser.newContext({ viewport: { width, height: 844 } });
      await context.addInitScript(() => localStorage.setItem('raahi.authToken.v1', 'local-test'));
      const page = await context.newPage();
      const errors = []; page.on('pageerror', e => errors.push(e.message));
      const records = [];
      let publishCalls = 0;
      let eligible = false;
      const journey = { revision: 1, data: { identity: { date_of_birth: '1995-01-01' }, purposes: { selected: ['dating'] }, preferences: {}, review: { confirmed: true } }, steps: ['privacy', 'review'], completed: ['privacy'], photos: [], cities: [], government_id_required: true, can_publish: false, eligibility_message: 'Adult verification is awaiting an authorized review' };
      await page.route('**/*', async route => {
        const url = new URL(route.request().url());
        if (url.hostname === '127.0.0.1' && url.port === '4192' && !url.pathname.startsWith('/api/') && url.pathname !== '/me' && url.pathname !== '/health') return route.continue();
        let body = {};
        if (url.pathname === '/me') body = { id: 1, username: 'test', full_name: 'Test Member' };
        else if (url.pathname === '/api/v1/journey') {
          if (route.request().method() === 'PATCH') { const patch = route.request().postDataJSON(); journey.data[patch.section] = patch.value; journey.revision++; if (patch.complete && !journey.completed.includes(patch.section)) journey.completed.push(patch.section); }
          body = { ...journey, can_publish: eligible };
        } else if (url.pathname === '/api/v1/journey/publish') { publishCalls++; return route.fulfill({ status: 403, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify({ detail: 'Review status changed; refresh status' }) }); }
        else if (url.pathname === '/api/v1/verification/status') body = { verification_available: true, verifications: records, is_face_verified: false, is_id_verified: false, current_status: 'pending' };
        else if (url.pathname === '/api/v1/verification/id') {
          const data = route.request().postDataBuffer().toString();
          const type = data.includes('id_work') ? 'id_work' : data.includes('id_college') ? 'id_college' : 'id_govt';
          records.unshift({ id: records.length + 1, verification_type: type, status: 'pending' });
          body = { verification_id: records.length, verification_type: type, status: 'pending' };
        } else if (url.pathname.includes('connections')) body = [];
        else if (url.pathname.includes('matches')) body = { matches: [] };
        else if (url.pathname.includes('conversations')) body = [];
        return route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(body) });
      });
      await page.goto('http://127.0.0.1:4192/setup/privacy', { waitUntil: 'domcontentloaded' });
      await page.getByRole('button', { name: 'Save & continue' }).click();
      await page.waitForURL('**/setup/verification');
      await page.getByRole('heading', { name: 'College / Office ID' }).waitFor();
      await page.getByLabel('ID type').selectOption('id_work');
      const document = { name: 'identity.png', mimeType: 'image/png', buffer: Buffer.from('local mock upload') };
      await page.getByLabel('Office ID · Private').setInputFiles(document);
      await page.getByRole('button', { name: 'Submit college / office ID' }).click();
      await page.getByText('Your college / office ID is awaiting private review.').waitFor();
      await page.getByLabel('Government ID · Private').setInputFiles(document);
      await page.getByRole('button', { name: 'Submit government ID' }).click();
      await page.getByText('Your government ID is awaiting a private review.').waitFor();
      assert.deepEqual(records.map(r => r.verification_type).sort(), ['id_govt', 'id_work']);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      fs.mkdirSync('test-results/verification-match', { recursive: true });
      await page.screenshot({ path: `test-results/verification-match/verification-${width}.png`, fullPage: true });
      await page.getByRole('link', { name: 'Continue to profile review' }).click();
      await page.getByRole('button', { name: 'Publish my profile' }).click();
      await page.getByText('Your profile draft is saved.', { exact: false }).waitFor();
      assert.equal(publishCalls, 0);
      assert.equal(journey.data.review.confirmed, true);
      assert.equal(await page.getByRole('button', { name: 'Retry saving' }).count(), 0);
      eligible = true;
      await page.getByRole('button', { name: 'Refresh review status' }).click();
      await page.getByRole('button', { name: 'Publish my profile' }).click();
      await page.getByText('Publication could not be completed:', { exact: false }).waitFor();
      assert.equal(publishCalls, 1);
      assert.equal(await page.getByRole('button', { name: 'Retry saving' }).count(), 0);
      await page.getByRole('button', { name: /Back/, exact: false }).click();
      await page.waitForURL('**/setup/verification');
      await page.goto('http://127.0.0.1:4192/matches', { waitUntil: 'domcontentloaded' });
      await page.getByRole('heading', { name: 'Connections', exact: true }).waitFor();
      await page.evaluate(() => window.dispatchEvent(new CustomEvent('raahi:match-celebration', { detail: { chatId: 999 } })));
      await page.locator('.match-flower-arrow').waitFor({ state: 'attached' });
      const direction = await page.locator('.match-flower-arrow').evaluate(el => {
        const frames = el.getAnimations()[0].effect.getKeyframes();
        return frames[frames.length - 1].transform;
      });
      assert.match(direction, /translateY\(-/);
      assert.equal(await page.locator('.match-flower').count(), 24);
      await page.waitForTimeout(1500);
      await page.screenshot({ path: `test-results/verification-match/flowers-${width}.png` });
      assert.deepEqual(errors, []);
      results.push({ width, orderedVerification: true, draftSavedWhilePending: true, publicationRaceHandled: true, separateUploads: true, upwardArrow: true, flowers: 24 });
      await context.close();
    }
    console.log(JSON.stringify(results));
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
