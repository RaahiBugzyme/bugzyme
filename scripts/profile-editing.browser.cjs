const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const fixtures = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../test-results/journey/fixtures.json')));
const token = fixtures.candidate.token;
const base = 'http://127.0.0.1:4178';
const api = 'http://127.0.0.1:5257/api/v1/journey';
const image = fs.readFileSync(path.resolve(__dirname, '../test-results/journey/photo.png'));
async function state() {
  const response = await fetch(api, { headers: { Authorization: 'Bearer ' + token } });
  assert.equal(response.status, 200); return response.json();
}
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    await context.addInitScript(value => localStorage.setItem('raahi.authToken.v1', value), token);
    const page = await context.newPage(); const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', dialog => dialog.accept());
    await page.goto(base + '/profile');
    await page.getByRole('link', { name: 'Edit photos', exact: true }).click();
    const upload = page.getByLabel('Choose photos', { exact: true });
    await upload.setInputFiles([{ name: 'second.png', mimeType: 'image/png', buffer: image }]);
    await page.getByText('Photo changes saved.', { exact: true }).waitFor();
    assert.equal((await state()).photos.length, 2);
    assert.equal(await page.getByLabel('Photo action', { exact: true }).count(), 0);
    await page.getByRole('button', { name: 'Select photo 2', exact: true }).click();
    await page.getByRole('button', { name: 'Move photo earlier', exact: true }).click();
    await page.getByText('Photo changes saved.', { exact: true }).waitFor();
    await page.goto(base + '/profile');
    await page.getByRole('link', { name: 'Edit education & work', exact: true }).click();
    await page.getByLabel('Education', { exact: true }).fill('Bachelor of Science');
    await page.getByLabel('Work / job title', { exact: true }).fill('Product designer');
    await page.getByLabel('Company', { exact: true }).fill('Example Studio');
    await page.getByLabel('College / institute', { exact: true }).fill('Example College');
    await page.getByRole('button', { name: 'Save & continue', exact: false }).click();
    await page.waitForURL('**/setup/lifestyle');
    saved = await state();
    assert.equal(saved.data.lifestyle.education, 'Bachelor of Science');
    assert.equal(saved.data.lifestyle.work, 'Product designer'); assert.equal(saved.published, true);
    await page.goto(base + '/setup/education_work');
    assert.equal(await page.getByLabel('Education', { exact: true }).inputValue(), 'Bachelor of Science');
    assert.equal(await page.getByLabel('Company', { exact: true }).inputValue(), 'Example Studio');
    await page.goto(base + '/profile');
    await page.getByRole('link', { name: 'Edit era / theme', exact: true }).click();
    await page.locator('[data-era="millennial"]').click();
    await page.getByRole('button', { name: 'Save era / theme', exact: true }).click();
    await page.waitForURL('**/profile');
    assert.equal((await state()).data.welcome.theme, 'millennial');
    await page.reload(); assert.equal((await state()).published, true);
    await page.getByRole('link', { name: 'Edit photos', exact: true }).click();
    while ((await state()).photos.length) {
      await page.getByRole('button', { name: 'Remove photo 1', exact: true }).click();
      await page.getByText('Photo changes saved.', { exact: true }).waitFor();
    }
    saved = await state(); assert.equal(saved.published, false); assert.equal(saved.can_discover, false);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ publishedProfileEdits: true, directPhotoGrid: true, careerAndEraPersisted: true, mandatoryPhotoAfterRemoval: true, browserErrors: errors }));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
