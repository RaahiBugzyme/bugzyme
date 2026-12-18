/** Wait for a sleeping backend before sending credentials; never replay a login POST. */
export async function waitForBackend(
  healthUrl: string,
  { timeoutMs = 90_000, attemptTimeoutMs = 10_000, retryDelayMs = 2_000 } = {},
): Promise<void> {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), Math.min(attemptTimeoutMs, deadline - Date.now()))
    let retry = true
    try {
      const response = await fetch(healthUrl, { signal: controller.signal, cache: 'no-store' })
      if (response.ok) return
      retry = [502, 503, 504].includes(response.status)
    } catch {
      // Render may reset a connection while the Free instance starts.
    } finally {
      clearTimeout(timer)
    }
    if (!retry) break
    const remaining = deadline - Date.now()
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, Math.min(retryDelayMs, remaining)))
  }
  throw new Error('MaiBee is taking longer than usual to start. Please wait a moment and try signing in again.')
}
