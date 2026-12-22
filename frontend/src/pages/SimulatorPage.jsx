import { useState } from 'react'
import {
  Calculator, Sparkles, CheckCircle, ChevronDown, ShieldCheck, Target,
} from 'lucide-react'
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend,
  LineChart, Line,
} from 'recharts'
import { decisionsAPI } from '../services/api'
import AlertBanner from '../components/AlertBanner'
import Spinner from '../components/Spinner'
import {
  fmt, Badge, RiskBadge, PageHeader, InfoRow, MethodologyNote, EmptyState,
} from '../components/ui'

const chartTooltip = {
  contentStyle: { background: '#0f1729', border: '1px solid rgba(255,255,255,0.15)', borderRadius: 12, color: '#fff' },
}

export default function SimulatorPage() {
  const [itemName, setItemName] = useState('')
  const [amount, setAmount] = useState('')
  const [type, setType] = useState('upfront')
  const [emiTenure, setEmiTenure] = useState('12')
  const [interestRate, setInterestRate] = useState('0')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [savingDecision, setSavingDecision] = useState(false)
  const [savedDecision, setSavedDecision] = useState('')
  const [decisionSaved, setDecisionSaved] = useState(false)

  const handleSimulate = async (e) => {
    e.preventDefault()
    setError(''); setResult(null); setDecisionSaved(false); setSavedDecision('')
    if (!itemName.trim()) return setError('Item name is required')
    if (!amount || isNaN(Number(amount)) || Number(amount) <= 0)
      return setError('Enter a valid purchase amount')
    if (type === 'emi' && (!emiTenure || Number(emiTenure) < 1))
      return setError('EMI tenure must be at least 1 month')

    setLoading(true)
    try {
      const payload = { item_name: itemName.trim(), purchase_amount: Number(amount), purchase_type: type }
      if (type === 'emi') {
        payload.emi_tenure = Number(emiTenure)
        payload.interest_rate = Number(interestRate)
      }
      setResult(await decisionsAPI.simulate(payload))
    } catch (e) {
      setError(e.message || 'Simulation failed. Make sure your financial profile is set up.')
    } finally { setLoading(false) }
  }

  const handleSaveDecision = async () => {
    if (!result || !savedDecision) return
    setSavingDecision(true)
    try {
      await decisionsAPI.logDecision({
        item_name: result.item_name,
        purchase_amount: result.purchase_amount,
        purchase_type: result.purchase_type,
        emi_tenure: result.emi_tenure,
        interest_rate: result.interest_rate,
        final_decision: savedDecision,
        ai_explanation: result.ai_explanation,
        simulation_result: JSON.stringify(result.scenarios),
      })
      setDecisionSaved(true)
    } catch (e) {
      setError('Failed to save decision: ' + e.message)
    } finally { setSavingDecision(false) }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Purchase Decision Intelligence"
        subtitle="Compare every payment strategy against your real finances before you spend"
        icon={Calculator}
      />

      {/* Form */}
      <div className="card p-6">
        <form onSubmit={handleSimulate} className="space-y-5">
          <AlertBanner type="error" message={error} onDismiss={() => setError('')} />

          <div className="grid sm:grid-cols-2 gap-5">
            <div>
              <label className="label">Item name</label>
              <input type="text" className="input-field" placeholder="e.g. iPhone 15, laptop, gym membership"
                value={itemName} onChange={e => setItemName(e.target.value)} />
            </div>
            <div>
              <label className="label">Purchase amount (₹)</label>
              <input type="number" className="input-field" placeholder="e.g. 50000" min="1"
                value={amount} onChange={e => setAmount(e.target.value)} />
            </div>
          </div>

          <div>
            <label className="label">Payment type</label>
            <div className="grid sm:grid-cols-3 gap-3">
              {[
                { val: 'upfront', label: 'Upfront payment', desc: 'Pay in full now' },
                { val: 'emi', label: 'EMI plan', desc: 'Monthly instalments' },
                { val: 'subscription', label: 'Subscription', desc: 'Recurring monthly' },
              ].map(opt => (
                <button key={opt.val} type="button" onClick={() => setType(opt.val)}
                  className={`p-4 rounded-xl border text-left transition-all ${
                    type === opt.val
                      ? 'border-accent-cyan bg-accent-cyan/10 text-white'
                      : 'border-white/10 bg-navy-850 text-white/60 hover:border-white/30'
                  }`}>
                  <p className="font-medium text-sm">{opt.label}</p>
                  <p className="text-xs opacity-60 mt-0.5">{opt.desc}</p>
                </button>
              ))}
            </div>
          </div>

          {type === 'emi' && (
            <div className="grid sm:grid-cols-2 gap-5 p-4 rounded-xl bg-navy-850">
              <div>
                <label className="label">EMI tenure (months)</label>
                <input type="number" className="input-field" value={emiTenure} min="1" max="84"
                  onChange={e => setEmiTenure(e.target.value)} />
              </div>
              <div>
                <label className="label">Annual interest rate (%)</label>
                <input type="number" className="input-field" value={interestRate} min="0" max="100" step="0.1"
                  placeholder="0 for no-cost EMI" onChange={e => setInterestRate(e.target.value)} />
              </div>
            </div>
          )}

          <button type="submit" disabled={loading} className="btn-primary flex items-center gap-2">
            {loading ? <><Spinner size="sm" /> Analysing scenarios…</> : <><Calculator className="w-4 h-4" /> Run simulation</>}
          </button>
        </form>
      </div>

      {result && (
        <SimulationResult
          result={result}
          savedDecision={savedDecision}
          setSavedDecision={setSavedDecision}
          onSave={handleSaveDecision}
          saving={savingDecision}
          saved={decisionSaved}
        />
      )}
    </div>
  )
}

function SimulationResult({ result, savedDecision, setSavedDecision, onSave, saving, saved }) {
  const [showProjection, setShowProjection] = useState(false)

  const comparison = result.scenarios.map(s => ({
    name: s.name.replace(' Purchase', '').replace('Lower-Cost Alternative', 'Cheaper Option'),
    surplus: s.monthly_surplus,
    buffer: s.cash_buffer_after,
    emi: s.monthly_emi,
    interest: s.total_interest,
  }))
  const projection = result.projection_months.map(p => ({
    m: `M${p.month}`, savings: p.cumulative_savings, surplus: p.monthly_surplus,
  }))

  return (
    <div className="space-y-6 animate-fade-up">
      {/* Summary bar */}
      <div className="card p-5 bg-gradient-to-r from-accent-blue/15 via-navy-800 to-accent-violet/15">
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div>
            <p className="text-xs text-white/50">Recommended</p>
            <p className="text-xl font-bold text-accent-cyan">{result.recommended_scenario}</p>
          </div>
          <div>
            <p className="text-xs text-white/50">Purchase</p>
            <p className="text-xl font-bold text-white">{fmt(result.purchase_amount)}</p>
          </div>
          <div>
            <p className="text-xs text-white/50">Base surplus</p>
            <p className="text-xl font-bold text-white">{fmt(result.base_surplus)}/mo</p>
          </div>
          <div>
            <p className="text-xs text-white/50">Scenarios compared</p>
            <p className="text-xl font-bold text-white">{result.scenarios.length}</p>
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card p-6">
          <h3 className="font-semibold text-white mb-1">Monthly surplus by scenario</h3>
          <p className="text-xs text-white/40 mb-3">What remains each month after the purchase strategy.</p>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={comparison}>
              <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
              <XAxis dataKey="name" stroke="rgba(255,255,255,0.4)" fontSize={10} interval={0} angle={-12} height={50} />
              <YAxis stroke="rgba(255,255,255,0.4)" fontSize={11} />
              <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
              <Bar dataKey="surplus" name="Surplus / mo" fill="#22d3ee" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="card p-6">
          <h3 className="font-semibold text-white mb-1">Cash buffer after purchase</h3>
          <p className="text-xs text-white/40 mb-3">Savings remaining immediately after the strategy is applied.</p>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={comparison}>
              <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
              <XAxis dataKey="name" stroke="rgba(255,255,255,0.4)" fontSize={10} interval={0} angle={-12} height={50} />
              <YAxis stroke="rgba(255,255,255,0.4)" fontSize={11} />
              <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
              <Bar dataKey="buffer" name="Cash buffer" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Scenario cards */}
      <div>
        <h2 className="text-xl font-bold text-white mb-4">Scenario comparison</h2>
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {result.scenarios.map((s, i) => (
            <ScenarioCard key={i} scenario={s} isRecommended={s.name === result.recommended_scenario} />
          ))}
        </div>
      </div>

      {/* AI explanation */}
      <div className="card p-6">
        <div className="flex items-center gap-2 mb-4">
          <Sparkles className="w-5 h-5 text-accent-cyan" />
          <h2 className="text-lg font-semibold text-white">Financial analysis</h2>
          <Badge kind={result.is_ai_generated ? 'ok' : 'info'}>
            {result.is_ai_generated ? 'Groq LLM explanation' : 'Offline engine explanation'}
          </Badge>
        </div>
        <div className="text-sm">
          {result.ai_explanation.split('\n').map((line, i) => (
            <p key={i} className={`text-white/80 leading-relaxed ${
              line.startsWith('**') || line.startsWith('✅') || line.startsWith('#') ? 'font-semibold text-white' : ''
            }`}>
              {line || '\u00A0'}
            </p>
          ))}
        </div>
      </div>

      {/* Projection */}
      <div className="card p-5">
        <button onClick={() => setShowProjection(!showProjection)}
          className="flex items-center justify-between w-full text-left">
          <span className="font-medium text-white">6-month savings projection (recommended path)</span>
          <ChevronDown className={`w-5 h-5 text-white/50 transition-transform ${showProjection ? 'rotate-180' : ''}`} />
        </button>
        {showProjection && (
          <div className="mt-4 grid lg:grid-cols-2 gap-6">
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={projection}>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="m" stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <YAxis stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line type="monotone" dataKey="savings" name="Cumulative savings" stroke="#22d3ee" dot={false} />
                <Line type="monotone" dataKey="surplus" name="Monthly surplus" stroke="#8b5cf6" strokeDasharray="5 4" dot={false} />
              </LineChart>
            </ResponsiveContainer>
            <div className="overflow-x-auto max-h-64 overflow-y-auto">
              <table className="table-base">
                <thead><tr><th>Month</th><th className="text-right">Surplus</th><th className="text-right">Savings</th></tr></thead>
                <tbody>
                  {result.projection_months.map((p, i) => (
                    <tr key={i}>
                      <td>Month {p.month}</td>
                      <td className={`text-right ${p.monthly_surplus < 0 ? 'text-red-400' : 'text-green-400'}`}>{fmt(p.monthly_surplus)}</td>
                      <td className="text-right">{fmt(p.cumulative_savings)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Decision */}
      {!saved ? (
        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-4">Record your decision</h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
            {[
              { val: 'proceed', label: 'Proceed' },
              { val: 'modify', label: 'Modify plan' },
              { val: 'delay', label: 'Delay' },
              { val: 'skip', label: 'Skip' },
            ].map(opt => (
              <button key={opt.val} type="button" onClick={() => setSavedDecision(opt.val)}
                className={`py-3 rounded-xl border text-sm font-medium transition-all ${
                  savedDecision === opt.val
                    ? 'border-accent-cyan bg-accent-cyan/15 text-accent-cyan'
                    : 'border-white/10 bg-navy-850 text-white/60 hover:border-white/30'
                }`}>
                {opt.label}
              </button>
            ))}
          </div>
          <button onClick={onSave} disabled={!savedDecision || saving} className="btn-primary flex items-center gap-2">
            {saving ? <><Spinner size="sm" /> Saving…</> : 'Save decision to history'}
          </button>
        </div>
      ) : (
        <div className="card p-5 bg-green-500/10 border-green-500/30 flex items-center gap-3">
          <CheckCircle className="w-5 h-5 text-green-400 flex-shrink-0" />
          <p className="text-green-300">Decision saved — review it any time in Decision History.</p>
        </div>
      )}

      <MethodologyNote title="How scenarios are computed">
        Every scenario is computed in Python with Decimal precision: EMI uses the reducing-balance formula,
        surplus is income minus fixed expenses minus commitments, and affordability requires the post-purchase
        buffer to stay at or above your minimum safety buffer. The AI layer only explains these numbers.
      </MethodologyNote>
    </div>
  )
}

function ScenarioCard({ scenario, isRecommended }) {
  return (
    <div className={`card card-hover p-5 relative ${isRecommended ? 'ring-2 ring-accent-cyan/70 bg-gradient-to-br from-accent-cyan/10 to-navy-800' : ''}`}>
      {isRecommended && (
        <div className="absolute -top-3 left-4">
          <span className="bg-gradient-to-r from-teal-500 to-accent-cyan text-navy-950 text-xs font-bold px-3 py-1 rounded-full">
            ✓ Recommended
          </span>
        </div>
      )}
      <div className="flex items-start justify-between gap-2 mb-4">
        <h3 className="font-semibold text-white leading-snug">{scenario.name}</h3>
        <RiskBadge risk={scenario.affordability_risk} />
      </div>
      <div className="space-y-2.5">
        <InfoRow label="Monthly surplus" value={fmt(scenario.monthly_surplus)}
          tone={scenario.monthly_surplus >= 0 ? 'good' : 'bad'} />
        {scenario.monthly_emi > 0 && <InfoRow label="Monthly EMI" value={fmt(scenario.monthly_emi)} />}
        <InfoRow label="Cash buffer after" value={fmt(scenario.cash_buffer_after)}
          tone={scenario.cash_buffer_after >= 0 ? 'good' : 'bad'} />
        {scenario.total_interest > 0 && <InfoRow label="Total interest" value={fmt(scenario.total_interest)} tone="bad" />}
        {scenario.goal_delay_days > 0 && (
          <InfoRow label="Goal delay" value={`${Math.round(scenario.goal_delay_days)} days`} tone="warn" />
        )}
        <div className="pt-3 border-t border-white/10">
          <span className={`text-xs font-semibold ${scenario.can_afford ? 'text-green-400' : 'text-red-400'}`}>
            {scenario.can_afford ? '✓ Affordable' : '✗ Not affordable'}
          </span>
          <p className="text-xs text-white/40 mt-1 leading-relaxed">{scenario.notes}</p>
        </div>
      </div>
    </div>
  )
}
