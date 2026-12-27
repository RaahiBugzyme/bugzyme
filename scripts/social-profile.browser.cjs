const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const identities = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../test-results/journey/fixtures.json')));
const api = 'http://127.0.0.1:5257/api/v1/journey';
async function request(role, route = '', method = 'GET', body) {
  const response = await fetch(api + route, { method, headers: { Authorization: 'Bearer ' + identities[role].token, 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  assert.ok(response.ok, `${method} ${route}: ${response.status} ${await response.clone().text()}`);
  return response.json();
}
async function visibility(value) {
  const owner = await request('candidate');
  await request('candidate', '/social-profile', 'PUT', { revision: owner.revision, platform: 'linkedin', url: 'https://www.linkedin.com/in/maibee-test-profile', visibility: value });
}
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    await context.addInitScript(token => localStorage.setItem('raahi.authToken.v1', token), identities.super_candidate.token);
    const page = await context.newPage();
    const errors = []; page.on('pageerror', error => errors.push(error.message));
    const target = `http://127.0.0.1:4178/discover/${identities.candidate.id}?purpose=dating`;
    const socialLink = page.getByRole('link', { name: 'LinkedIn profile' });
    async function expectLink(expected) {
      await page.goto(target);
      await page.getByRole('heading', { name: /Mira Test/ }).waitFor();
      assert.equal(await socialLink.count(), expected ? 1 : 0);
      if (expected) {
        assert.equal(await socialLink.getAttribute('href'), 'https://www.linkedin.com/in/maibee-test-profile');
        assert.match(await socialLink.getAttribute('rel'), /noopener/);
      }
    }
    await visibility('private'); await expectLink(false);
    await visibility('public'); await expectLink(true);
    await visibility('connections'); await expectLink(false);
    const connection = await request('super_candidate', '/connections', 'POST', { request_id: randomUUID().replaceAll('-', ''), candidate_id: identities.candidate.id, purpose: 'dating', priority: 1 });
    await expectLink(false);
    await request('candidate', `/connections/${connection.id}/respond`, 'POST', { action: 'accept' });
    await expectLink(true);
    await page.goto('http://127.0.0.1:4178/matches');
    await page.getByRole('button', { name: 'Connected', exact: true }).click();
    await socialLink.waitFor();
    await request('super_candidate', `/connections/${connection.id}/respond`, 'POST', { action: 'revoke' });
    await expectLink(false);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ privateHidden: true, publicShown: true, pendingHidden: true, acceptedShownInProfileAndConnections: true, revokedHidden: true, browserErrors: errors }));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
