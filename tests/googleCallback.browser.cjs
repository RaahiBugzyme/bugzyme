// Run with PLAYWRIGHT_CORE_PATH pointing to an installed playwright-core package.
// AUTH_TEST_BASE_URL defaults to the live static frontend; backend requests are mocked.
const assert = require('node:assert/strict')
const { chromium } = require(process.env.PLAYWRIGHT_CORE_PATH || 'playwright-core')
const base = process.env.AUTH_TEST_BASE_URL || 'https://maibee-web.onrender.com'
const api = process.env.AUTH_TEST_API_BASE || 'https://maibeewe.onrender.com'

;(async () => {
  const browser = await chromium.launch({ channel: process.env.AUTH_TEST_BROWSER || 'msedge', headless: true })
  try {
    for (const mode of ['existing', 'new', 'expired-state']) {
      const context = await browser.newContext()
      const page = await context.newPage()
      let exchanges = 0
      const errors = []
      page.on('pageerror', error => errors.push(error.message))
      await context.route('**/*', async route => {
        const request = route.request()
        const url = new URL(request.url())
        const path = url.pathname
        if (url.origin === new URL(api).origin || path.startsWith('/api/') || path === '/me') {
          let body = {}, status = 200
          if (path === '/api/v1/auth/google/callback') {
            exchanges++
            if (mode === 'expired-state') { status = 400; body = { detail: 'Invalid or expired OAuth state parameter' } }
            else body = { access_token: 'synthetic-browser-token', token_type: 'bearer', is_new_user: mode === 'new', user: { id: 999 } }
          } else if (path === '/me') body = { id: 999, username: 'synthetic', email: 'synthetic@example.test', full_name: 'Synthetic Browser Test', activity_status_enabled: true, ai_memory_enabled: false, ai_provider_processing_enabled: false }
          else if (path === '/api/v1/profile/me') {
            // Ensure the auth context publishes its user before profile resolution finishes.
            await new Promise(resolve => setTimeout(resolve, 300))
            if (mode === 'new') { status = 404; body = { detail: 'Profile not found' } }
            else body = { id: 999, user_id: 999, date_of_birth: '1995-01-01', gender: 'other', city: 'Synthetic', era: 'millennial', verification_status: 'unverified', is_face_verified: false, is_id_verified: false }
          } else if (path.endsWith('/photos')) body = []
          else body = { profiles: [], total: 0, has_more: false }
          return route.fulfill({ status, contentType: 'application/json', headers: { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': 'GET,POST,OPTIONS' }, body: JSON.stringify(body) })
        }
        if (url.origin !== new URL(base).origin) return route.abort()
        return route.continue()
      })
      await page.goto(base + '/auth/google/callback?code=synthetic-code&state=synthetic-state', { waitUntil: 'domcontentloaded' })
      if (mode === 'expired-state') {
        await page.getByRole('alert').filter({ hasText: 'Invalid or expired OAuth state parameter' }).waitFor()
        assert.equal(await page.getByRole('button', { name: 'Continue with Google', exact: true }).isEnabled(), true)
      } else {
        const expected = mode === 'existing' ? '/discover' : '/onboarding/era'
        await page.waitForURL(url => url.pathname === expected, { timeout: 15000, waitUntil: 'domcontentloaded' })
        assert.equal((await page.locator('body').innerText()).includes('Signing in with Google'), false)
        assert.equal(await page.evaluate(() => Boolean(localStorage.getItem('raahi.authToken.v1'))), true)
      }
      assert.equal(exchanges, 1, 'Google code must be exchanged once')
      assert.deepEqual(errors, [])
      console.log(JSON.stringify({ mode, passed: true, exchanges, realBackendRequests: 0 }))
      await context.close()
    }
  } finally { await browser.close() }
})().catch(error => { console.error(error.message); process.exitCode = 1 })
