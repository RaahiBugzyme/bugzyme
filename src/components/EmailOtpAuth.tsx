import { useEffect, useState, type FormEvent } from 'react'
import { sendEmailLoginOtp, verifyEmailLoginOtp, sendEmailVerification, verifyEmail } from '../api/auth'
import { useAuth } from '../state/AuthContext'

export function EmailOtpAuth({ verification = false, onSignedIn }: { verification?: boolean; onSignedIn?: () => void | Promise<void> }) {
  const { user, loginWithToken, refreshUser } = useAuth()
  const [email, setEmail] = useState('')
  const [otp, setOtp] = useState('')
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [countdown, setCountdown] = useState(0)
  const [error, setError] = useState('')
  useEffect(() => {
    if (countdown <= 0) return
    const timer = setTimeout(() => setCountdown(value => value - 1), 1000)
    return () => clearTimeout(timer)
  }, [countdown])
  if (verification && user?.email_verified_at) return <p>Email verified.</p>
  if (verification && user?.email.endsWith('@raahi.internal')) return null
  async function send(event?: FormEvent) {
    event?.preventDefault()
    if (busy || countdown > 0) return
    setBusy(true); setError('')
    try {
      if (verification) await sendEmailVerification()
      else await sendEmailLoginOtp(email.trim())
      setSent(true); setCountdown(60)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not send email. Please try later.') }
    finally { setBusy(false) }
  }
  async function check(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      if (verification) { await verifyEmail(otp); await refreshUser() }
      else { const result = await verifyEmailLoginOtp(email.trim(), otp); await loginWithToken(result.access_token); await onSignedIn?.() }
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Verification failed.') }
    finally { setBusy(false) }
  }
  return <div className="account-login-form">
    {verification && <p>Verify your email: {user?.email}</p>}
    {!sent ? <form className="account-login-form" onSubmit={send}>
      {!verification && <label>Email address<input type="email" autoComplete="email" maxLength={254} value={email} onChange={event => setEmail(event.currentTarget.value)} required /></label>}
      <button type="submit" className="matches-primary-button" disabled={busy || countdown > 0}>{busy ? 'Sending code...' : verification ? 'Verify email address' : 'Send email sign-in code'}</button>
    </form> : <form className="account-login-form" onSubmit={check}>
      <p>{verification ? 'Enter the code sent to your email.' : 'If this email is registered, a sign-in code has been sent.'}</p>
      <label>6-digit email code<input inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={otp} onChange={event => setOtp(event.currentTarget.value)} required /></label>
      <button className="matches-primary-button" type="submit" disabled={busy}>{busy ? 'Checking...' : verification ? 'Confirm email' : 'Sign in'}</button>
      <button className="matches-outline-button" type="button" disabled={busy || countdown > 0} onClick={() => void send()}>{countdown > 0 ? `Resend code (${countdown}s)` : 'Resend code'}</button>
      {!verification && <button type="button" onClick={() => { setSent(false); setOtp('') }} disabled={busy}>Change email</button>}
    </form>}
    {error && <p className="chat-error" role="alert">{error}</p>}
  </div>
}
