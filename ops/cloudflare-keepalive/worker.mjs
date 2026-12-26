// Scheduled, read-only probes. No credentials, storage bindings, or public trigger.
export const BACKEND = 'https://maibeewe.onrender.com'
const RETRYABLE = new Set([408, 429, 502, 503, 504])
const REQUEST_TIMEOUT_MS = 15000
const STARTUP_BUDGET_MS = 110000
const MAX_ATTEMPTS = 6

function dependencies(overrides) {
  return {
    fetch: globalThis.fetch.bind(globalThis),
    now: Date.now,
    sleep: ms => new Promise(resolve => setTimeout(resolve, ms)),
    ...overrides,
  }
}

async function probe(path, deps, timeoutMs = REQUEST_TIMEOUT_MS) {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await deps.fetch(BACKEND + path, {
      method: 'GET', redirect: 'error', signal: controller.signal,
      headers: { 'User-Agent': 'MaiBee-Cloudflare-Monitor/1.0', 'Cache-Control': 'no-cache' },
    })
    let healthy = false
    if (path === '/health' && response.status === 200) {
      try { healthy = (await response.json())?.status === 'ok' } catch { /* Retry an invalid startup response. */ }
    }
    await response.body?.cancel().catch(() => {})
    return { status: response.status, healthy }
  } finally { clearTimeout(timeout) }
}

export async function checkAvailability(overrides = {}) {
  const deps = dependencies(overrides)
  const deadline = deps.now() + STARTUP_BUDGET_MS
  let attempts = 0
  let healthy = false
  while (attempts < MAX_ATTEMPTS && deps.now() < deadline) {
    attempts++
    try {
      const result = await probe('/health', deps, Math.min(REQUEST_TIMEOUT_MS, deadline - deps.now()))
      if (result.healthy) { healthy = true; break }
      if (result.status !== 200 && !RETRYABLE.has(result.status)) {
        throw new ConfigurationError('Backend health returned HTTP ' + result.status)
      }
    } catch (error) {
      if (error instanceof ConfigurationError) throw error
      // Transient network failures and request timeouts retry only this GET.
    }
    if (attempts < MAX_ATTEMPTS && deps.now() < deadline) await deps.sleep(Math.min(4000, deadline - deps.now()))
  }
  if (!healthy) throw new Error('Backend did not become ready within the bounded startup checks')
  const paths = ['/api/v1/journey', '/api/v1/journey/connections', '/api/v1/verification/status']
  await Promise.all(paths.map(async path => {
    const result = await probe(path, deps)
    if (result.status !== 401) throw new Error('Authentication gate failed for ' + path + ': HTTP ' + result.status)
  }))
  return { status: 'ok', health_attempts: attempts, protected_routes: paths.length }
}

class ConfigurationError extends Error {}

export default {
  async scheduled(controller, env) {
    if (env.ENABLED === 'false') { console.log(JSON.stringify({ status: 'disabled' })); return }
    try {
      const result = await checkAvailability()
      console.log(JSON.stringify({ ...result, scheduled_time: controller.scheduledTime }))
      return result
    } catch (error) {
      console.error(JSON.stringify({ status: 'failed', scheduled_time: controller.scheduledTime, message: error.message }))
      throw error
    }
  },
  fetch() {
    // An HTTP request must never become a public, on-demand probing proxy.
    return new Response('Not found', { status: 404 })
  },
}
