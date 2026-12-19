import assert from 'node:assert/strict'
import test from 'node:test'
import { waitForBackend } from '../src/api/backendReadiness.ts'

test('cold start retries health only until the backend is ready', async () => {
  const original = globalThis.fetch
  const calls: { url: string; method: string }[] = []
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), method: init?.method ?? 'GET' })
    if (calls.length === 1) throw new TypeError('connection reset')
    return new Response('', { status: calls.length === 2 ? 502 : 200 })
  }
  try {
    await waitForBackend('https://backend.example.test/health', { timeoutMs: 2_000, retryDelayMs: 1 })
    assert.equal(calls.length, 3)
    assert.ok(calls.every(call => call.url.endsWith('/health') && call.method === 'GET'))
  } finally { globalThis.fetch = original }
})

test('a sleeping backend has a bounded wait and a MaiBee error without provider HTML', async () => {
  const original = globalThis.fetch
  globalThis.fetch = async () => new Response('<html>Render gateway error</html>', { status: 503 })
  try {
    await assert.rejects(waitForBackend('https://backend.example.test/health', { timeoutMs: 15, retryDelayMs: 1 }), /MaiBee.*try signing in again/)
  } finally { globalThis.fetch = original }
})

test('a health request that hangs is aborted and does not hang login forever', async () => {
  const original = globalThis.fetch
  globalThis.fetch = async (_url, init) => new Promise((_resolve, reject) => {
    init?.signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
  })
  try {
    await assert.rejects(waitForBackend('https://backend.example.test/health', { timeoutMs: 20, attemptTimeoutMs: 5, retryDelayMs: 1 }), /MaiBee/)
  } finally { globalThis.fetch = original }
})

test('configuration failures are not retried as cold starts', async () => {
  const original = globalThis.fetch
  let attempts = 0
  globalThis.fetch = async () => { attempts++; return new Response('', { status: 404 }) }
  try {
    await assert.rejects(waitForBackend('https://backend.example.test/health'), /MaiBee/)
    assert.equal(attempts, 1)
  } finally { globalThis.fetch = original }
})
