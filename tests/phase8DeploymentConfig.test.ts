import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

const readJson = (path: string) => JSON.parse(readFileSync(new URL(`../${path}`, import.meta.url), 'utf8'))
const readText = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8')

test('frontend SPA rewrite is configured for Vercel-style static hosting', () => {
  const vercel = readJson('vercel.json')
  assert.deepEqual(vercel.rewrites, [{ source: '/(.*)', destination: '/index.html' }])
})

test('frontend build and test scripts are deployment-ready', () => {
  const pkg = readJson('package.json')
  assert.equal(pkg.name, 'raahi-frontend')
  assert.equal(pkg.type, 'module')
  assert.equal(pkg.scripts.build, 'tsc -b && vite build')
  assert.match(pkg.scripts.test, /phase7BackendContract\.test\.ts/)
  assert.match(pkg.scripts.test, /phase8DeploymentConfig\.test\.ts/)
})

test('frontend reads the contracted deployment environment variables', () => {
  const client = readText('src/api/client.ts')
  const demoEnvironment = readText('src/utils/demoEnvironment.ts')
  const contract = readJson('contracts/frontend_backend_contract.json')

  assert.equal(contract.base_url_setting, 'VITE_API_BASE_URL')
  assert.match(client, /VITE_API_BASE_URL/)
  assert.match(demoEnvironment, /VITE_ENABLE_DEMO_MODE/)
})
