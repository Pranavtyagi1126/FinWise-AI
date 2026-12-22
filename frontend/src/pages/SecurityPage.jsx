import { useEffect, useState } from 'react'
import { ShieldCheck, KeyRound, Lock, Database, ClipboardCheck, UserCheck } from 'lucide-react'
import { securityAPI } from '../services/api'
import AlertBanner from '../components/AlertBanner'
import Spinner from '../components/Spinner'
import { fmtDate, Badge, CardSkeleton, EmptyState, PageHeader, MethodologyNote } from '../components/ui'

export default function SecurityPage() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  useEffect(() => {
    securityAPI.overview().then(setData).catch(e => setError(e.message)).finally(() => setLoading(false))
  }, [])

  const changePassword = async (e) => {
    e.preventDefault(); setError(''); setNotice('')
    if (newPassword !== confirmPassword) return setError('New passwords do not match')
    setBusy(true)
    try {
      await securityAPI.changePassword(currentPassword, newPassword)
      setNotice('Password changed successfully. Use it the next time you sign in.')
      setCurrentPassword(''); setNewPassword(''); setConfirmPassword('')
      securityAPI.overview().then(setData).catch(() => {})
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  if (loading) {
    return <div className="space-y-6"><div className="skeleton h-14 w-72" /><CardSkeleton /><CardSkeleton /></div>
  }

  const acc = data?.account || {}
  const auth = data?.authentication || {}
  const iso = data?.data_isolation || {}

  return (
    <div className="space-y-6">
      <PageHeader
        title="Security Center"
        subtitle="Only controls that are actually implemented are listed — nothing is claimed that is not shipped"
        icon={ShieldCheck}
      />

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />
      <AlertBanner type="success" message={notice} onDismiss={() => setNotice('')} />

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="card p-6">
          <div className="flex items-center gap-2 mb-4">
            <UserCheck className="w-5 h-5 text-accent-cyan" />
            <h2 className="text-lg font-semibold text-white">Account</h2>
          </div>
          <div className="space-y-2 text-sm">
            <p className="text-white/70"><span className="text-white/40">Name:</span> {acc.name}</p>
            <p className="text-white/70 break-all"><span className="text-white/40">Email:</span> {acc.email}</p>
            <p className="text-white/70"><span className="text-white/40">Member since:</span> {fmtDate(acc.member_since)}</p>
          </div>
          <div className="mt-5 pt-4 border-t border-white/10 space-y-2 text-xs">
            <p className="text-white/40 uppercase tracking-wide text-[10px]">Authentication</p>
            <p className="text-white/70">Method: {auth.method}</p>
            <p className="text-white/70">Password storage: {auth.password_storage}</p>
            <p className="text-white/70">Token expiry: {auth.token_expiry_minutes} minutes</p>
            <p className="text-white/70">Rate limiting: {auth.rate_limiting}</p>
          </div>
        </div>

        <div className="card p-6">
          <div className="flex items-center gap-2 mb-4">
            <Lock className="w-5 h-5 text-accent-cyan" />
            <h2 className="text-lg font-semibold text-white">Change password</h2>
          </div>
          <form onSubmit={changePassword} className="space-y-4">
            <div>
              <label className="label">Current password</label>
              <input type="password" className="input-field" value={currentPassword}
                onChange={e => setCurrentPassword(e.target.value)} autoComplete="current-password" required />
            </div>
            <div>
              <label className="label">New password</label>
              <input type="password" className="input-field" value={newPassword}
                onChange={e => setNewPassword(e.target.value)} autoComplete="new-password" required />
              <p className="text-[11px] text-white/40 mt-1">Minimum 8 characters mixing letters and numbers.</p>
            </div>
            <div>
              <label className="label">Confirm new password</label>
              <input type="password" className="input-field" value={confirmPassword}
                onChange={e => setConfirmPassword(e.target.value)} autoComplete="new-password" required />
            </div>
            <button type="submit" disabled={busy} className="btn-primary w-full flex items-center justify-center gap-2">
              {busy ? <><Spinner size="sm" /> Updating…</> : <><KeyRound className="w-4 h-4" /> Update password</>}
            </button>
          </form>
        </div>

        <div className="card p-6">
          <div className="flex items-center gap-2 mb-4">
            <Database className="w-5 h-5 text-accent-violet" />
            <h2 className="text-lg font-semibold text-white">Data isolation</h2>
          </div>
          <p className="text-sm text-white/65 leading-relaxed">{iso.note}</p>
          <div className="mt-4 space-y-2">
            {Object.entries(iso.scoped_records || {}).map(([k, v]) => (
              <div key={k} className="flex justify-between text-xs">
                <span className="text-white/50 capitalize">{k.replace('_', ' ')}</span>
                <span className="text-white/70">{v}</span>
              </div>
            ))}
          </div>
          <Badge kind="ok">User-scoped queries enforced</Badge>
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-4">Recent login activity</h2>
          {(data?.recent_login_activity || []).length === 0 ? (
            <EmptyState icon={UserCheck} title="No login events recorded yet" />
          ) : (
            <div className="space-y-2">
              {data.recent_login_activity.map((e, i) => (
                <div key={i} className="flex items-center justify-between rounded-lg bg-white/5 px-3 py-2.5">
                  <div>
                    <p className={`text-xs font-semibold ${e.event === 'login_success' ? 'text-green-400' : 'text-red-400'}`}>
                      {e.event.replace('_', ' ')}
                    </p>
                    <p className="text-[11px] text-white/40">{e.detail}</p>
                  </div>
                  <div className="text-right">
                    <p className="text-[11px] text-white/50">{e.ip || '—'}</p>
                    <p className="text-[10px] text-white/30">{new Date(e.at).toLocaleString('en-IN')}</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-4">Security events (audit trail)</h2>
          {(data?.security_events || []).length === 0 ? (
            <EmptyState icon={ClipboardCheck} title="No security events yet" />
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {data.security_events.map((e, i) => (
                <div key={i} className="rounded-lg bg-white/5 px-3 py-2">
                  <p className="text-xs text-white/80">{e.event.replace('_', ' ')}</p>
                  <p className="text-[11px] text-white/40">{e.detail}</p>
                  <p className="text-[10px] text-white/30">{new Date(e.at).toLocaleString('en-IN')}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-3">Implemented controls</h2>
          <ul className="space-y-2 text-sm text-white/70">
            {(data?.controls_actually_implemented || []).map((c, i) => (
              <li key={i} className="flex gap-2"><span className="text-green-400">✓</span> {c}</li>
            ))}
          </ul>
        </div>
        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-3">Not implemented (stated honestly)</h2>
          <ul className="space-y-2 text-sm text-white/60">
            {(data?.not_implemented || []).map((c, i) => (
              <li key={i} className="flex gap-2"><span className="text-orange-400">•</span> {c}</li>
            ))}
          </ul>
          <div className="mt-4 pt-4 border-t border-white/10">
            <p className="text-xs font-semibold text-white/70 mb-2">Recommendations</p>
            <ul className="text-xs text-white/50 space-y-1 list-disc pl-4">
              {(data?.recommendations || []).map((r, i) => <li key={i}>{r}</li>)}
            </ul>
          </div>
        </div>
      </div>

      <MethodologyNote title="Security testing performed">
        The automated test suite verifies: unauthenticated requests to every personal endpoint return 401;
        a second registered user cannot list, read or mutate the first user's goals, transactions, scenarios,
        decisions, chat history or baseline; invalid JWTs are rejected; password changes require the current
        password and enforce strength rules; CSV uploads are validated for extension, size and encoding.
      </MethodologyNote>
    </div>
  )
}
