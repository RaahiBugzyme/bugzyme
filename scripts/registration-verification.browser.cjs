const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const path = require('node:path');
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    const errors = []; page.on('pageerror', e => errors.push(e.message));
    await page.goto('http://127.0.0.1:4178/register');
    const username = 'upload_' + Date.now();
    await page.getByLabel('Name', { exact: true }).fill('Upload Signup');
    await page.getByLabel('Username', { exact: true }).fill(username);
    await page.getByLabel('Email', { exact: true }).fill(username + '@example.com');
    await page.getByLabel('Password', { exact: true }).fill('SignupUpload123!');
    await page.getByRole('button', { name: 'Create account', exact: true }).click();
    await page.waitForURL('**/setup/age');
    await page.getByRole('heading', { name: "Let's start with you." }).waitFor();
    await page.getByLabel('Date of birth', { exact: true }).fill('1995-01-01');
    await page.getByLabel('Gender', { exact: true }).selectOption('female');
    await page.getByRole('button', { name: 'Save age details' }).click();
    await page.waitForURL('**/setup/verification');
    assert.equal(await page.getByLabel('Date of birth', { exact: true }).count(), 0);
    const file = path.resolve(__dirname, '../test-results/journey/photo.png');
    await page.getByLabel(/Selfie.*Private/).setInputFiles(file);
    await page.getByRole('button', { name: 'Submit selfie', exact: true }).click();
    await page.getByText(/Selfie saved privately/).waitFor();
    assert.equal(await page.getByRole('button', { name: /I'm real, let me in/ }).isDisabled(), true);
    await page.getByLabel(/College ID.*Private/).setInputFiles(file);
    await page.getByRole('button', { name: 'Submit college / office ID', exact: true }).click();
    await page.getByText(/College \/ office ID saved privately/).waitFor();
    await page.reload();
    await page.getByRole('button', { name: /I'm real, let me in/ }).click();
    await page.waitForURL('**/onboarding/era');
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ realRegistration: true, verificationBeforeTheme: true, selfieAndCollegeWithoutGovernment: true, savedAfterReload: true, pageErrors: errors }));
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
