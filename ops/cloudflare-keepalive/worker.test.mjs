import test from 'node:test'
import assert from 'node:assert/strict'
import worker, { BACKEND, checkAvailability } from './worker.mjs'
import { readFileSync } from 'node:fs'

function fixture(health = [200]) {
  const calls = [], sleeps = []
  let clock = 0
  return {
    calls, sleeps,
    deps: {
      now: () => clock,
      sleep: async ms => { sleeps.push(ms); clock += ms },
      fetch: async (url, options) => {
        calls.push({ url, options })
        const status = url.endsWith('/health') ? health.length > 1 ? health.shift() : health[0] : 401
        if (status === 'network') throw new TypeError('Network unavailable')
        return new Response(url.endsWith('/health') ? JSON.stringify({ status: 'ok' }) : '', { status })
      },
    },
  }
}

test('successful checks use fixed anonymous GETs and retain authentication gates', async () => {
  const f = fixture()
  assert.deepEqual(await checkAvailability(f.deps), { status: 'ok', health_attempts: 1, protected_routes: 3 })
  assert.equal(f.calls.length, 4)
  for (const { url, options } of f.calls) {
    assert.equal(new URL(url).origin, BACKEND)
    assert.equal(options.method, 'GET')
    assert.equal(options.redirect, 'error')
    assert.equal(options.headers.Authorization, undefined)
    assert.ok(options.signal instanceof AbortSignal)
  }
})

test('cold starts and network failures retry health without replaying other routes', async () => {
  const f = fixture([502, 'network', 503, 200])
  assert.equal((await checkAvailability(f.deps)).health_attempts, 4)
  assert.equal(f.sleeps.length, 3)
  assert.ok(f.calls.slice(0, 4).every(call => call.url.endsWith('/health')))
  assert.equal(f.calls.length, 7)
})

test('persistent failure stops after six requests', async () => {
  const f = fixture([503])
  await assert.rejects(checkAvailability(f.deps), /bounded startup/)
  assert.equal(f.calls.length, 6)
  assert.equal(f.sleeps.length, 5)
})

test('wall clock budget stops slow requests before retry count is exhausted', async () => {
  let clock = 0, calls = 0
  await assert.rejects(checkAvailability({ now: () => clock, sleep: async ms => { clock += ms }, fetch: async () => { calls++; clock += 110000; throw new TypeError('timeout') } }), /bounded startup/)
  assert.equal(calls, 1)
})

test('a missing health route fails immediately', async () => {
  const f = fixture([404])
  await assert.rejects(checkAvailability(f.deps), /HTTP 404/)
  assert.equal(f.calls.length, 1)
})

test('HTML or unhealthy JSON is not accepted as backend readiness', async () => {
  const f = fixture()
  f.deps.fetch = async () => new Response('<html>Loading</html>', { status: 200 })
  await assert.rejects(checkAvailability(f.deps), /bounded startup/)
})

test('an anonymous data leak fails the availability check', async () => {
  const f = fixture(), original = f.deps.fetch
  f.deps.fetch = (url, options) => url.endsWith('/connections') ? Promise.resolve(new Response('[]', { status: 200 })) : original(url, options)
  await assert.rejects(checkAvailability(f.deps), /Authentication gate failed.*connections/)
})

test('HTTP requests cannot trigger outbound probes', async () => {
  const response = worker.fetch(new Request('https://worker.invalid/?url=https://example.com'))
  assert.equal(response.status, 404)
})

test('the independent schedule uses no public route or paid resource bindings', () => {
  const config = JSON.parse(readFileSync(new URL('./wrangler.json', import.meta.url)))
  assert.deepEqual(config.triggers.crons, ['4-59/5 * * * *'])
  assert.equal(config.workers_dev, false)
  assert.equal(config.preview_urls, false)
  assert.equal(config.vars.ENABLED, 'true')
  for (const resource of ['kv_namespaces', 'd1_databases', 'r2_buckets', 'durable_objects', 'containers']) assert.equal(config[resource], undefined)
})
