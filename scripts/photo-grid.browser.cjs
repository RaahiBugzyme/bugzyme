const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path');
const fixtures = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../test-results/journey/fixtures.json')));
const base = 'http://127.0.0.1:4178', api = 'http://127.0.0.1:5257/api/v1/journey';
const token = fixtures.member.token;
async function request(route = '', method = 'GET', body) {
  const response = await fetch(api + route, { method, headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  assert.equal(response.status, 200, await response.clone().text()); return response.json();
}
async function patch(section, value) {
  const state = await request(); return request('', 'PATCH', { request_id: crypto.randomUUID().replaceAll('-', ''), revision: state.revision, section, value, complete: true });
}
(async () => {
  await patch('identity', { display_name: 'New Photo Member', date_of_birth: '1995-01-01', gender: 'female' });
  await patch('welcome', { theme: 'genz' });
  await patch('purposes', { selected: ['dating'] });
  await patch('boundaries', { romantic_genders: ['everyone'] });
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    await context.addInitScript(value => localStorage.setItem('raahi.authToken.v1', value), token);
    const page = await context.newPage(), errors = [];
    page.on('pageerror', error => errors.push(error.message)); page.on('dialog', dialog => dialog.accept());
    await page.goto(base + '/setup/photos');
    const next = page.getByRole('button', { name: /Save & continue/ });
    await next.waitFor(); assert.equal(await next.isDisabled(), true);
    assert.equal(await page.getByLabel('Photo action', { exact: true }).count(), 0);
    assert.equal(await page.getByRole('button', { name: 'Apply photo action' }).count(), 0);
    assert.equal(await page.locator('.photo-add').count(), 4);
    const chooser = page.waitForEvent('filechooser');
    await page.getByRole('button', { name: 'Add photo 1', exact: true }).click();
    const image = path.resolve(__dirname, '../test-results/journey/photo.png');
    await (await chooser).setFiles([image, image]);
    await page.getByText('Photo changes saved.', { exact: true }).waitFor();
    assert.equal(await next.isEnabled(), true);
    assert.equal((await request()).photos.length, 2);
    const first = (await request()).photos.map(photo => photo.id);
    await page.getByRole('button', { name: 'Select photo 2', exact: true }).click();
    await page.getByRole('button', { name: 'Move photo earlier', exact: true }).click();
    await page.getByText('Photo changes saved.', { exact: true }).waitFor();
    assert.deepEqual((await request()).photos.map(photo => photo.id), first.reverse());
    await page.getByRole('button', { name: 'Remove photo 2', exact: true }).click();
    await page.waitForFunction(() => document.querySelectorAll('.photo-tile').length === 1);
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 844 });
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      await page.screenshot({ path: `test-results/journey/direct-photo-grid-${width}.png`, fullPage: true });
    }
    await next.click(); await page.waitForURL('**/setup/introduction');
    await page.goto(base + '/setup/preferences');
    await page.getByRole('heading').first().waitFor();
    assert.equal(await page.getByLabel('Age preset (optional)', { exact: true }).count(), 0);
    // Theme selection is independent from matching preferences; no preset dialog remains.
    await patch('privacy', { discoverable: true });
    await page.goto(base + '/setup/review');
    await page.getByText('Your profile is live. You can edit it at any time.', { exact: true }).waitFor();
    assert.equal((await request()).published, true);
    await page.goto(base + '/discover');
    await page.locator(`[data-candidate-id="${fixtures.candidate.id}"]`).waitFor();
    await page.goto(base + '/setup/photos');
    await page.getByRole('button', { name: 'Remove photo 1', exact: true }).click();
    await page.waitForFunction(() => document.querySelectorAll('.photo-tile').length === 0);
    assert.equal(await next.isDisabled(), true);
    const removed = await request(); assert.equal(removed.published, false); assert.equal(removed.can_discover, false);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ directPhotoGrid: true, autoMultiUpload: true, reorder: true, remove: true, mandatoryFirstPhoto: true, lastRemovalBlocks: true, agePresetRemoved: true, newProfilePublishedAndDiscovers: true, widths: [320, 390, 1280], browserErrors: [] }));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
