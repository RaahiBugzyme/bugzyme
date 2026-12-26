import { checkAvailability } from './worker.mjs'

// Public GETs only. This validates the probes, not Cloudflare deployment or cron.
try {
  console.log(JSON.stringify({ source: 'local-live-probe', ...await checkAvailability() }))
} catch (error) {
  console.error(JSON.stringify({ source: 'local-live-probe', status: 'failed', message: error.message }))
  process.exitCode = 1
}
