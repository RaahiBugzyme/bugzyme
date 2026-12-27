const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const results = [];
  try {
    for (const theme of ['genz', 'zillenial', 'millennial']) for (const width of [320, 390, 1280]) {
      const context = await browser.newContext({ viewport: { width, height: 844 } });
      await context.addInitScript(theme => { localStorage.setItem('raahi.authToken.v1', 'local-test'); localStorage.setItem('raahiAppName', 'raahi'); localStorage.setItem('raahiGenerationTheme.v1', theme) }, theme);
      const page = await context.newPage();
      const errors = []; page.on('pageerror', e => errors.push(e.message));
      const records = [];
      let publishCalls = 0; let publishSuccess = false;
      let eligible = false;
      const journey = { revision: 1, data: { identity: { date_of_birth: '1995-01-01' }, purposes: { selected: ['dating'] }, preferences: {}, review: { confirmed: true } }, steps: ['location', 'privacy', 'review'], completed: ['privacy'], photos: [], cities: [], catalogs: { dating: [] }, government_id_required: true, can_publish: false, eligibility_message: 'Adult verification is awaiting an authorized review' };
      await page.route('**/*', async route => {
        const url = new URL(route.request().url());
        if (url.hostname === '127.0.0.1' && url.port === '4192' && !url.pathname.startsWith('/api/') && url.pathname !== '/me' && url.pathname !== '/health') return route.continue();
        let body = {};
        if (url.pathname === '/me') body = { id: 1, username: 'test', full_name: 'Test Member' };
        else if (url.pathname === '/api/v1/journey') {
          if (route.request().method() === 'PATCH') { const patch = route.request().postDataJSON(); journey.data[patch.section] = patch.value; journey.revision++; if (patch.complete && !journey.completed.includes(patch.section)) journey.completed.push(patch.section); }
          const categories = records.map(r => r.verification_type === 'id_govt' ? 'government' : r.verification_type === 'face' ? 'face' : 'affiliation'); const ready = new Set(categories).size >= 2; body = { ...journey, can_publish: eligible, can_discover: ready, upload_requirements: { categories, count: new Set(categories).size, ready, required: 2 } };
        } else if (url.pathname === '/api/v1/journey/publish') { publishCalls++; if (publishSuccess) { journey.published = true; return route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify({ ...journey, can_publish: true, can_discover: true }) }); } return route.fulfill({ status: 403, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify({ detail: 'Review status changed; refresh status' }) }); }
        else if (url.pathname === '/api/v1/journey/discovery') body = { profiles: [], next_cursor: null };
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
      await page.goto('http://127.0.0.1:4192/', { waitUntil: 'domcontentloaded' });
      assert.equal(await page.locator('#brandName').innerText(), 'MaiBee');
      await page.goto('http://127.0.0.1:4192/setup/verification', { waitUntil: 'domcontentloaded' });
      await page.waitForURL('**/setup/age');
      await page.getByLabel('Display name', { exact: true }).fill('Test Member');
      await page.getByLabel('Date of birth', { exact: true }).fill('1995-01-01');
      await page.getByLabel('Gender', { exact: true }).selectOption('female');
      await page.getByRole('button', { name: 'Save age details' }).click();
      await page.waitForURL('**/setup/verification');
      assert.equal(await page.getByLabel('Date of birth', { exact: true }).count(), 0);
      await page.getByRole('heading', { name: 'College / Office ID' }).waitFor();
      await page.getByRole('button', { name: 'Work', exact: true }).click();
      const document = { name: 'identity.png', mimeType: 'image/png', buffer: Buffer.from('local mock upload') };
      await page.getByLabel('Office ID · Private').setInputFiles(document);
      await page.getByRole('button', { name: 'Submit college / office ID' }).click();
      await page.getByText(/College \/ office ID saved privately/).waitFor();
      assert.equal(await page.getByRole('button', { name: /I'm real, let me in/ }).isDisabled(), true);
      await page.getByRole('button', { name: 'Govt ID', exact: true }).click();
      await page.getByLabel('Government ID · Private').setInputFiles(document);
      await page.getByRole('button', { name: 'Submit government ID' }).click();
      await page.getByText(/Government ID saved privately/).waitFor();
      assert.deepEqual(records.map(r => r.verification_type).sort(), ['id_govt', 'id_work']);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      fs.mkdirSync('test-results/verification-match', { recursive: true });
      await page.screenshot({ path: `test-results/verification-match/verification-${theme}-${width}.png`, fullPage: true });
      await page.reload(); await page.getByRole('button', { name: /I'm real, let me in/ }).click(); await page.waitForURL('**/discover'); await page.getByRole('heading', { name: 'Discover your people' }).waitFor(); await page.goto('http://127.0.0.1:4192/setup/review');
      const confirmation = page.getByRole('checkbox', { name: 'I have reviewed my profile and privacy choices' });
      await confirmation.uncheck();
      assert.equal(await page.getByRole('button', { name: 'Publish my profile' }).isDisabled(), true);
      await page.getByText('Tick ?I have reviewed my profile and privacy choices?', { exact: false }).waitFor();
      await confirmation.check();
      await page.waitForFunction(() => ![...document.querySelectorAll('button')].find(b => b.textContent === 'Publish my profile')?.disabled);
      const actionGap = await page.locator('.journey-action-group').evaluate(el => getComputedStyle(el).gap);
      assert.equal(actionGap, '12px');
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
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
      await page.waitForURL('**/setup/privacy');
      publishSuccess = true;
      await page.goto('http://127.0.0.1:4192/setup/review');
      await page.getByRole('button', { name: 'Publish my profile' }).click();
      await page.waitForURL('**/discover');
      assert.equal(journey.published, true);
      assert.equal(publishCalls, 2);
      await page.goto('http://127.0.0.1:4192/setup/location');
      const locationActions = page.locator('.journey-location-actions');
      await locationActions.waitFor();
      const hintBox = await locationActions.locator('small').first().boundingBox();
      const saveBox = await page.getByRole('button', { name: 'Save location filters' }).boundingBox();
      assert.ok(saveBox.y - hintBox.y - hintBox.height >= 15);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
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
      await page.screenshot({ path: `test-results/verification-match/flowers-${theme}-${width}.png` });
      assert.deepEqual(errors, []);
      results.push({ theme, width, orderedVerification: true, draftSavedWhilePending: true, publicationRaceHandled: true, separateUploads: true, upwardArrow: true, flowers: 24 });
      await context.close();
    }
    console.log(JSON.stringify(results));
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
