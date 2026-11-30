import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { fetchFeed, submitSwipe } from '../src/api/discover.ts'
import { getVerificationStatus } from '../src/api/verification.ts'
import { clearAuthToken, setAuthToken } from '../src/api/client.ts'

type ContractEndpoint = {
  path: string
  methods: string[]
  kind: 'http' | 'websocket'
}

type Contract = {
  schema_version: string
  base_url_setting: string
  endpoints: ContractEndpoint[]
}

const contract = JSON.parse(
  readFileSync(new URL('../contracts/frontend_backend_contract.json', import.meta.url), 'utf8'),
) as Contract

const sourceFiles = [
  'src/api/accounts.ts',
  'src/api/auth.ts',
  'src/api/chat.ts',
  'src/api/client.ts',
  'src/api/datingProfile.ts',
  'src/api/discover.ts',
  'src/api/safety.ts',
  'src/api/verification.ts',
  'src/state/AuthContext.tsx',
]

const source = sourceFiles
  .map(file => readFileSync(new URL(`../${file}`, import.meta.url), 'utf8'))
  .join('\n')

function contractPrefix(path: string): string {
  const marker = path.indexOf('{')
  return marker === -1 ? path : path.slice(0, marker)
}

test('shared Phase 7 contract is well formed', () => {
  assert.equal(contract.schema_version, '1.0')
  assert.equal(contract.base_url_setting, 'VITE_API_BASE_URL')
  assert.ok(contract.endpoints.length > 30)

  const paths = contract.endpoints.map(endpoint => endpoint.path)
  assert.equal(new Set(paths).size, paths.length)
  for (const endpoint of contract.endpoints) {
    assert.ok(endpoint.path.startsWith('/'))
    assert.ok(endpoint.methods.length > 0)
  }
})

test('frontend source references every contracted backend endpoint', () => {
  const missing = contract.endpoints
    .map(endpoint => ({ endpoint, prefix: contractPrefix(endpoint.path) }))
    .filter(({ prefix }) => !source.includes(prefix))
    .map(({ endpoint }) => endpoint.path)

  assert.deepEqual(missing, [])
})

test('representative Phase 7 wrappers use the contracted URLs and request bodies', async () => {
  const storedValues = new Map<string, string>()
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (key: string) => storedValues.get(key) ?? null,
      setItem: (key: string, value: string) => { storedValues.set(key, value) },
      removeItem: (key: string) => { storedValues.delete(key) },
    },
  })
  setAuthToken('phase7-token')

  const originalFetch = globalThis.fetch
  const seen: Request[] = []
  globalThis.fetch = async (input, init) => {
    const request = new Request(input, init)
    seen.push(request)
    if (request.url.includes('/api/v1/feed')) {
      return Response.json({ profiles: [], total: 0, limit: 20, offset: 0, has_more: false })
    }
    if (request.url.includes('/api/v1/swipe')) {
      return Response.json({ id: 1, user_id: 1, target_user_id: 12, action: 'like', created_at: '2026-01-01T00:00:00Z' })
    }
    if (request.url.includes('/api/v1/verification/status')) {
      return Response.json({ verifications: [], current_status: null, is_face_verified: false, is_id_verified: false, verification_available: true })
    }
    return Response.json({})
  }

  try {
    await fetchFeed(20, 0)
    await submitSwipe(12, 'like')
    await getVerificationStatus()

    assert.equal(new URL(seen[0].url).pathname, '/api/v1/feed')
    assert.equal(new URL(seen[0].url).searchParams.get('limit'), '20')
    assert.equal(new URL(seen[1].url).pathname, '/api/v1/swipe')
    assert.equal(seen[1].method, 'POST')
    assert.deepEqual(await seen[1].clone().json(), { target_user_id: 12, action: 'like' })
    assert.equal(new URL(seen[2].url).pathname, '/api/v1/verification/status')
    assert.equal(new Headers(seen[2].headers).get('authorization'), 'Bearer phase7-token')
  } finally {
    globalThis.fetch = originalFetch
    clearAuthToken()
  }
})
