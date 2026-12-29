const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path');
const base = process.env.MAIBEE_UI_TEST_BASE || 'http://127.0.0.1:4192';
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    for (const width of [320, 390, 1280]) for (const visible of [true, false]) {
      const context = await browser.newContext({ viewport: { width, height: 844 } });
      await context.addInitScript(() => localStorage.setItem('raahi.authToken.v1', 'mock-only'));
      const page = await context.newPage(); page.on('dialog', d => d.accept());
      const errors = []; page.on('pageerror', e => errors.push(e.message));
      let publishes = 0; let photoDeletes = 0; let photoUploads = 0; let evidenceDeletes = 0;
      let records = [{ id: 9, verification_type: 'face', status: 'pending' }];
      const journey = { revision: 1, review_on_hold: true, auto_publish_ready: visible, can_discover: true, can_publish: visible, published: false, paused: !visible, data: { welcome: { theme: 'genz' }, identity: { display_name: 'Member', date_of_birth: '1990-01-01', gender: 'female' }, introduction: { bio: 'Before edit' }, purposes: { selected: ['exploring'] }, lifestyle: {}, preferences: { criteria: {}, discovery: { mode: 'global' }, by_intent: {} }, privacy: { discoverable: visible }, review: { confirmed: false } }, completed: ['identity', 'privacy'], steps: ['welcome', 'identity', 'photos', 'introduction', 'purposes', 'preferences', 'privacy', 'review'], cities: [], photos: [1,2,3,4].map(id => ({ id, primary: id === 1, status: 'pending', url: '' })), catalogs: { exploring: [] }, upload_requirements: { categories: ['face'], count: 1, ready: false, required: 2 } };
      await page.route('**/*', async route => {
        const url = new URL(route.request().url()); const method = route.request().method();
        if (url.origin === base && !url.pathname.startsWith('/api/') && !['/me','/health'].includes(url.pathname)) {
          if (!base.startsWith('http://127.0.0.1:')) return route.continue();
          const root=path.resolve('dist'), asset=path.resolve(root,'.'+url.pathname);
          return route.fulfill({path:asset.startsWith(root+path.sep)&&fs.existsSync(asset)&&fs.statSync(asset).isFile()?asset:path.join(root,'index.html')});
        }
        let body = {};
        if (url.pathname === '/me') body = { id: 1, email: 'member@example.test', username: 'member' };
        else if (url.pathname === '/health') body = { status: 'ok' };
        else if (url.pathname === '/api/v1/journey') {
          if (method === 'PATCH') { const patch = route.request().postDataJSON(); journey.data[patch.section] = patch.value; journey.revision++; }
          body = journey;
        } else if (url.pathname === '/api/v1/journey/publish') { publishes++; journey.published = true; body = journey; }
        else if (url.pathname.startsWith('/api/v1/journey/photos/') && method === 'DELETE') { photoDeletes++; journey.photos = journey.photos.filter(p => p.id !== Number(url.pathname.split('/').pop())); journey.revision++; body = journey; }
        else if (url.pathname === '/api/v1/journey/photos' && method === 'POST') { photoUploads++; journey.photos.push({ id: 5, primary: false, status: 'pending', url: '' }); journey.revision++; body = journey; }
        else if (url.pathname === '/api/v1/verification/status') body = { verification_available: true, verifications: records, current_status: 'pending' };
        else if (url.pathname === '/api/v1/verification/9' && method === 'DELETE') { evidenceDeletes++; records = []; journey.upload_requirements = { categories: [], count: 0, ready: false, required: 2 }; body = { status: 'cancelled', evidence_deletion_pending: false }; }
        else if (url.pathname.includes('connections') || url.pathname.includes('conversations')) body = [];
        return route.fulfill({ contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(body) });
      });
      await page.goto(base + '/setup/review');
      if (!visible) {
        await page.getByRole('button', { name: 'Publish my profile' }).waitFor();
        await page.waitForTimeout(400);
        assert.equal(publishes, 0);
      } else {
        await page.getByText('Your profile is live. You can edit it at any time.', { exact: true }).waitFor();
        assert.equal(publishes, 1);
        await page.getByRole('button', { name: 'Refresh review status' }).click();
        await page.getByRole('button', { name: 'Publish my profile' }).waitFor();
        assert.equal(publishes, 1);
        await page.goto(base + '/setup/introduction');
        await page.getByRole('textbox').first().fill('Updated after publication');
        await page.getByRole('button', { name: /Save & continue/ }).click();
        assert.equal(journey.data.introduction.bio, 'Updated after publication');
        assert.equal(journey.published, true);
        await page.goto(base + '/setup/education_work');
        for (const [title, value] of [['Profession','Software Engineer'],['Education','Bachelors'],['Work / job title','Platform Lead'],['Company','Example Company'],['College / institute','Example Institute']]) await page.getByLabel(title, { exact:true }).fill(value);
        await page.getByRole('button', { name:/Save & continue/ }).click();
        assert.equal(journey.data.education_work.profession, 'Software Engineer');
        assert.equal(journey.data.education_work.company, 'Example Company');
        assert.equal(journey.data.education_work.institute, 'Example Institute');
        await page.goto(base + '/setup/photos');
        assert.equal(await page.getByLabel('Choose photos', { exact: true }).isDisabled(), true);
        await page.getByLabel('Select photo 1', { exact: true }).check();
        await page.getByLabel('Photo action', { exact: true }).selectOption('remove');
        await page.getByRole('button', { name: 'Apply photo action', exact: true }).click();
        await page.waitForFunction(() => document.querySelectorAll('.profile-photo-manager .journey-photos article').length === 3);
        await page.getByLabel('Photo action', { exact: true }).selectOption('add');
        await page.getByLabel('Choose photos', { exact: true }).setInputFiles({ name:'photo.png', mimeType:'image/png', buffer:Buffer.from('mock-upload') });
        await page.getByRole('button', { name: 'Apply photo action', exact: true }).click();
        await page.waitForFunction(() => document.querySelectorAll('.profile-photo-manager .journey-photos article').length === 4);
        assert.equal(await page.locator('.profile-photo-manager .journey-photos button').count(), 0);
        assert.equal(photoDeletes, 1); assert.equal(photoUploads, 1);
        await page.goto(base + '/setup/verification');
        await page.getByRole('heading', { name: /Prove you're real/ }).waitFor();
        assert.equal(await page.getByRole('button', { name:'Replace upload' }).count(), 0);
        assert.equal(await page.getByRole('button', { name:'Remove upload' }).count(), 0);
      }
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      assert.deepEqual(errors, []);
      console.log(JSON.stringify({ width, visible, automaticPublication: publishes === (visible ? 1 : 0), editAfterPublication: visible, photoLimitAndReplacement: visible, verificationUnchanged: true }));
      await context.close();
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
