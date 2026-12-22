import { useEffect, useMemo, useState } from 'react'
import {
  GitBranch, Play, Save, Trash2, TrendingDown, Wallet, ShieldAlert, Target, Landmark,
} from 'lucide-react'
import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend,
} from 'recharts'
import { twinAPI } from '../services/api'
import AlertBanner from '../components/AlertBanner'
import Spinner from '../components/Spinner'
import StatCard from '../components/StatCard'
import {
  fmt, Badge, EmptyState, ProgressBar, PageHeader, RiskBadge, InfoRow, MethodologyNote,
} from '../components/ui'

const chartTooltip = {
  contentStyle: { background: '#0f1729', border: '1px solid rgba(255,255,255,0.15)', borderRadius: 12, color: '#fff' },
}

const DEFAULTS = {
  months: 12,
  income_change_pct: '',
  additional_income: '',
  additional_expense: '',
  extra_recurring: '',
  additional_emi_amount: '',
  additional_emi_tenure: 12,
  additional_emi_rate: 12,
  emergency_expense: '',
  purchase_amount: '',
  purchase_mode: 'upfront',
  purchase_emi_tenure: 12,
  purchase_emi_rate: 12,
}

function num(v) {
  const n = Number(v)
  return Number.isFinite(n) && v !== '' && v !== null ? n : undefined
}

export default function TwinPage() {
  const [form, setForm] = useState(DEFAULTS)
  const [name, setName] = useState('')
  const [result, setResult] = useState(null)
  const [saved, setSaved] = useState([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [needsProfile, setNeedsProfile] = useState(false)

  const loadSaved = () => twinAPI.listScenarios().then(setSaved).catch(() => {})

  useEffect(() => { loadSaved() }, [])

  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  const payload = useMemo(() => ({
    months: Number(form.months),
    income_change_pct: num(form.income_change_pct),
    additional_income: num(form.additional_income) ?? 0,
    additional_expense: num(form.additional_expense) ?? 0,
    extra_recurring: num(form.extra_recurring) ?? 0,
    additional_emi_amount: num(form.additional_emi_amount) ?? 0,
    additional_emi_tenure: Number(form.additional_emi_tenure) || 12,
    additional_emi_rate: Number(form.additional_emi_rate) || 0,
    emergency_expense: num(form.emergency_expense) ?? 0,
    purchase_amount: num(form.purchase_amount) ?? 0,
    purchase_mode: form.purchase_mode,
    purchase_emi_tenure: Number(form.purchase_emi_tenure) || 12,
    purchase_emi_rate: Number(form.purchase_emi_rate) || 0,
  }), [form])

  const simulate = async () => {
    setLoading(true); setError(''); setResult(null); setNotice('')
    try {
      setResult(await twinAPI.simulate(payload))
    } catch (e) {
      if (String(e.message).toLowerCase().includes('profile')) setNeedsProfile(true)
      setError(e.message)
    } finally { setLoading(false) }
  }

  const saveScenario = async () => {
    setSaving(true); setError(''); setNotice('')
    try {
      await twinAPI.saveScenario({ ...payload, name: name.trim() || 'Untitled scenario' })
      setNotice('Scenario saved — compare it any time from the list below.')
      setName('')
      loadSaved()
    } catch (e) { setError(e.message) } finally { setSaving(false) }
  }

  const removeSaved = async (id) => {
    try { await twinAPI.deleteScenario(id); loadSaved() } catch (e) { setError(e.message) }
  }

  const chartData = result
    ? result.baseline.rows.map((b, i) => ({
        m: `M${b.month}`,
        baseline: b.savings,
        scenario: result.scenario.rows[i].savings,
        baselineNet: b.net_cash_flow,
        scenarioNet: result.scenario.rows[i].net_cash_flow,
      }))
    : []

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Digital Twin"
        subtitle="Simulate decisions against your real finances — your stored profile is never modified"
        icon={GitBranch}
        actions={
          <select className="input-field !py-2 !w-auto" value={form.months}
            onChange={e => set('months', Number(e.target.value))}>
            <option value={3}>3-month horizon</option>
            <option value={6}>6-month horizon</option>
            <option value={12}>12-month horizon</option>
            <option value={24}>24-month horizon</option>
            <option value={36}>36-month horizon</option>
          </select>
        }
      />

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />
      <AlertBanner type="success" message={notice} onDismiss={() => setNotice('')} />

      {needsProfile && (
        <EmptyState icon={Target} title="Profile required"
          message="Set up income and expenses in Settings first — the twin needs a real baseline to simulate from."
          action={{ label: 'Open Settings', to: '/settings' }} />
      )}

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Controls */}
        <div className="card p-6 space-y-5 lg:col-span-1">
          <h2 className="font-semibold text-white">Scenario assumptions</h2>

          <div>
            <label className="label">Employment income change (%)</label>
            <input type="number" className="input-field" placeholder="-10 for a 10% cut"
              value={form.income_change_pct} onChange={e => set('income_change_pct', e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Extra income (₹/mo)</label>
              <input type="number" className="input-field" value={form.additional_income}
                onChange={e => set('additional_income', e.target.value)} />
            </div>
            <div>
              <label className="label">Extra expenses (₹/mo)</label>
              <input type="number" className="input-field" value={form.additional_expense}
                onChange={e => set('additional_expense', e.target.value)} />
            </div>
          </div>
          <div>
            <label className="label">Additional recurring rent/obligation (₹/mo)</label>
            <input type="number" className="input-field" value={form.extra_recurring}
              onChange={e => set('extra_recurring', e.target.value)} />
          </div>

          <div className="rounded-xl bg-white/5 p-4 space-y-3">
            <p className="text-xs font-semibold text-white/70 uppercase tracking-wide">New financed EMI</p>
            <div className="grid grid-cols-3 gap-2">
              <input type="number" className="input-field" placeholder="Amount ₹" value={form.additional_emi_amount}
                onChange={e => set('additional_emi_amount', e.target.value)} />
              <input type="number" className="input-field" placeholder="Months" value={form.additional_emi_tenure}
                onChange={e => set('additional_emi_tenure', e.target.value)} />
              <input type="number" className="input-field" placeholder="Rate %" value={form.additional_emi_rate}
                onChange={e => set('additional_emi_rate', e.target.value)} />
            </div>
          </div>

          <div className="rounded-xl bg-white/5 p-4 space-y-3">
            <p className="text-xs font-semibold text-white/70 uppercase tracking-wide">One-off events</p>
            <div>
              <label className="label">Sudden emergency expense (₹, month 1)</label>
              <input type="number" className="input-field" value={form.emergency_expense}
                onChange={e => set('emergency_expense', e.target.value)} />
            </div>
            <div>
              <label className="label">Planned purchase (₹)</label>
              <input type="number" className="input-field" value={form.purchase_amount}
                onChange={e => set('purchase_amount', e.target.value)} />
            </div>
            <div className="flex gap-2">
              {['upfront', 'emi'].map(m => (
                <button key={m} type="button" onClick={() => set('purchase_mode', m)}
                  className={`flex-1 py-2 rounded-lg text-xs font-semibold border transition-colors ${
                    form.purchase_mode === m
                      ? 'border-accent-cyan bg-accent-cyan/15 text-accent-cyan'
                      : 'border-white/10 text-white/50 hover:text-white'
                  }`}>
                  {m === 'upfront' ? 'Pay upfront' : 'Finance via EMI'}
                </button>
              ))}
            </div>
            {form.purchase_mode === 'emi' && (
              <div className="grid grid-cols-2 gap-2">
                <input type="number" className="input-field" placeholder="Tenure (mo)" value={form.purchase_emi_tenure}
                  onChange={e => set('purchase_emi_tenure', e.target.value)} />
                <input type="number" className="input-field" placeholder="Rate %" value={form.purchase_emi_rate}
                  onChange={e => set('purchase_emi_rate', e.target.value)} />
              </div>
            )}
          </div>

          <div className="flex gap-3 pt-1">
            <button onClick={simulate} disabled={loading}
              className="btn-primary flex-1 flex items-center justify-center gap-2 !py-2.5 text-sm">
              {loading ? <><Spinner size="sm" /> Simulating…</> : <><Play className="w-4 h-4" /> Run simulation</>}
            </button>
            <button onClick={() => { setForm(DEFAULTS); setResult(null) }} className="btn-secondary text-sm !px-4">
              Reset
            </button>
          </div>

          <div className="pt-3 border-t border-white/10">
            <label className="label">Scenario name (to save & compare)</label>
            <div className="flex gap-2">
              <input className="input-field" placeholder="e.g. Job change + new bike"
                value={name} onChange={e => setName(e.target.value)} />
              <button onClick={saveScenario} disabled={saving || !result}
                className="btn-secondary !px-3" title={result ? 'Save scenario' : 'Run a simulation first'}>
                {saving ? <Spinner size="sm" /> : <Save className="w-4 h-4" />}
              </button>
            </div>
          </div>
        </div>

        {/* Results */}
        <div className="lg:col-span-2 space-y-6">
          {!result && !loading && (
            <div className="card p-12">
              <EmptyState icon={GitBranch} title="No active simulation"
                message="Adjust the assumptions and run the twin. You will see your baseline trajectory versus the scenario month by month — savings, surplus, risk and goal delays are all recomputed in Python."
                action={{ label: 'Set up your profile', to: '/settings' }} />
            </div>
          )}

          {result && (
            <>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <StatCard title="Surplus — baseline" value={`${fmt(result.baseline.monthly_surplus)}/mo`}
                  icon={Wallet} color="blue" />
                <StatCard title="Surplus — scenario" value={`${fmt(result.scenario.monthly_surplus)}/mo`}
                  icon={TrendingDown}
                  color={result.scenario.monthly_surplus < result.baseline.monthly_surplus ? 'red' : 'green'} />
                <StatCard title="Savings at horizon — scenario"
                  value={fmt(result.scenario.end_savings)}
                  subtitle={`Δ ${fmt(result.scenario.savings_delta_vs_baseline)} vs baseline`}
                  icon={Landmark} color="violet" />
                <StatCard title="Health score impact"
                  value={`${result.baseline.health_score} → ${result.scenario.health_score}`}
                  subtitle={`${result.baseline.health_classification} → ${result.scenario.health_classification}`}
                  icon={ShieldAlert}
                  color={result.scenario.health_score < result.baseline.health_score ? 'red' : 'green'} />
              </div>

              <div className="card p-6">
                <div className="flex items-center justify-between mb-1">
                  <h2 className="text-lg font-semibold text-white">Baseline vs scenario savings</h2>
                  <Badge kind="info">{result.months} months</Badge>
                </div>
                <p className="text-xs text-white/40 mb-4">Solid line: your real profile. Dashed line: the simulated assumptions.</p>
                <ResponsiveContainer width="100%" height={320}>
                  <LineChart data={chartData}>
                    <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                    <XAxis dataKey="m" stroke="rgba(255,255,255,0.4)" fontSize={11} />
                    <YAxis stroke="rgba(255,255,255,0.4)" fontSize={11} tickFormatter={v => `${Math.round(v / 1000)}k`} />
                    <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line type="monotone" dataKey="baseline" name="Baseline savings" stroke="#22d3ee" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="scenario" name="Scenario savings" stroke="#8b5cf6" strokeWidth={2}
                      strokeDasharray="6 4" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>

              <div className="grid md:grid-cols-2 gap-6">
                <div className="card p-6 space-y-2">
                  <h3 className="font-semibold text-white mb-2">Scenario consequences</h3>
                  <InfoRow label="End savings (baseline)" value={fmt(result.baseline.end_savings)} tone="good" />
                  <InfoRow label="End savings (scenario)" value={fmt(result.scenario.end_savings)}
                    tone={result.scenario.savings_delta_vs_baseline < 0 ? 'bad' : 'good'} />
                  <InfoRow label="Emergency coverage (baseline)"
                    value={`${result.baseline.emergency_coverage_months} months`} />
                  <InfoRow label="Emergency coverage (scenario)"
                    value={`${result.scenario.emergency_coverage_months} months`}
                    tone={result.scenario.emergency_coverage_months < 3 ? 'warn' : 'good'} />
                  <InfoRow label="New EMI added" value={result.scenario.new_emi_total ? `${fmt(result.scenario.new_emi_total)}/mo` : '—'} />
                  <InfoRow label="Interest cost of financing" value={result.scenario.total_new_interest ? fmt(result.scenario.total_new_interest) : '—'}
                    tone={result.scenario.total_new_interest > 0 ? 'bad' : 'good'} />
                  <div className="flex justify-between items-center pt-2">
                    <span className="text-xs text-white/50">Risk — baseline → scenario</span>
                    <span className="flex items-center gap-1.5">
                      <RiskBadge risk={result.baseline.risk_classification} />
                      <span className="text-white/40">→</span>
                      <RiskBadge risk={result.scenario.risk_classification} />
                    </span>
                  </div>
                  {result.scenario.buffer_breach_month && (
                    <p className="text-xs text-red-300 pt-2">
                      Savings fall below your safety buffer in month {result.scenario.buffer_breach_month} under this scenario.
                    </p>
                  )}
                </div>

                <div className="card p-6">
                  <h3 className="font-semibold text-white mb-3">Goal timeline impact</h3>
                  {result.goal_impacts.length === 0 ? (
                    <EmptyState icon={Target} title="No active goals"
                      action={{ label: 'Create a goal', to: '/goals' }} />
                  ) : (
                    <div className="space-y-4">
                      {result.goal_impacts.map((g, i) => (
                        <div key={i}>
                          <div className="flex justify-between text-xs mb-1">
                            <span className="text-white/70">{g.goal}</span>
                            <span className={g.delay_days > 0 ? 'text-orange-300' : 'text-green-400'}>
                              {g.delay_days >= 999 ? 'no funding path' : `+${Math.round(g.delay_days)} days delay`}
                            </span>
                          </div>
                          <ProgressBar
                            pct={g.scenario_months ? Math.max(4, 100 - Math.min(100, g.scenario_months)) : 4}
                            tone={g.delay_days > 0 ? 'orange' : 'green'} />
                          <p className="text-[11px] text-white/40 mt-1">
                            Completion: {g.baseline_months ?? '—'} → {g.scenario_months ?? 'unreachable'} months
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                  <h4 className="text-sm font-semibold text-white mt-5 mb-2">Health factor deltas</h4>
                  <div className="space-y-1.5">
                    {result.health_factor_deltas.map(f => (
                      <div key={f.code} className="flex justify-between text-xs">
                        <span className="text-white/55">{f.name}</span>
                        <span className={f.delta < 0 ? 'text-red-400' : f.delta > 0 ? 'text-green-400' : 'text-white/40'}>
                          {f.delta > 0 ? '+' : ''}{f.delta} pts
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <MethodologyNote title="What these figures mean">
                {result.notes}
              </MethodologyNote>
            </>
          )}

          {/* Saved scenarios */}
          <div className="card p-6">
            <h2 className="text-lg font-semibold text-white mb-4">Saved scenarios</h2>
            {saved.length === 0 ? (
              <EmptyState icon={Save} title="No saved scenarios"
                message="Save a simulation to compare multiple futures side by side later." />
            ) : (
              <div className="space-y-3">
                {saved.map(s => (
                  <div key={s.id} className="rounded-xl bg-white/5 p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="font-semibold text-white">{s.name}</p>
                        <p className="text-xs text-white/40 mt-0.5">
                          {s.months}-month horizon · saved {new Date(s.created_at).toLocaleDateString('en-IN')}
                        </p>
                        <div className="flex flex-wrap gap-4 mt-2 text-xs text-white/60">
                          <span>Surplus: {fmt(s.result?.scenario?.monthly_surplus)}/mo</span>
                          <span>End savings: {fmt(s.result?.scenario?.end_savings)}</span>
                          <span>Health: {s.result?.scenario?.health_score}/100</span>
                          <span>Risk: {String(s.result?.scenario?.risk_classification || '').replace('_', ' ')}</span>
                        </div>
                      </div>
                      <button onClick={() => removeSaved(s.id)}
                        className="text-red-400/60 hover:text-red-400 flex-shrink-0">
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
