import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Settings, Save, Plus, Trash2, DollarSign, Shield, Target, KeyRound, ShieldCheck, Sparkles,
} from 'lucide-react'
import { baselineAPI, securityAPI } from '../services/api'
import { useAuth } from '../contexts/AuthContext'
import AlertBanner from '../components/AlertBanner'
import Spinner from '../components/Spinner'
import { fmt, Badge, PageHeader, MethodologyNote } from '../components/ui'

export default function SettingsPage() {
  const { user } = useAuth()
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const [income, setIncome] = useState('')
  const [fixedExpenses, setFixedExpenses] = useState('')
  const [currentSavings, setCurrentSavings] = useState('')
  const [minimumBuffer, setMinimumBuffer] = useState('')
  const [commitments, setCommitments] = useState([])
  const [goals, setGoals] = useState([])

  useEffect(() => {
    baselineAPI.get()
      .then(data => {
        setIncome(String(data.monthly_income))
        setFixedExpenses(String(data.fixed_expenses))
        setCurrentSavings(String(data.current_savings))
        setMinimumBuffer(String(data.minimum_buffer))
        setCommitments(data.commitments || [])
        setGoals((data.savings_goals || []).map(g => ({ ...g, target_date: g.target_date || '' })))
      })
      .catch(() => {/* no profile yet */})
      .finally(() => setLoading(false))
  }, [])

  const addCommitment = () => setCommitments([...commitments, { name: '', amount: '', category: 'other' }])
  const removeCommitment = i => setCommitments(commitments.filter((_, idx) => idx !== i))
  const updateCommitment = (i, field, value) => {
    const updated = [...commitments]; updated[i] = { ...updated[i], [field]: value }; setCommitments(updated)
  }
  const addGoal = () => setGoals([...goals, { name: '', target_amount: '', current_amount: '', monthly_contribution: '', target_date: '' }])
  const removeGoal = i => setGoals(goals.filter((_, idx) => idx !== i))
  const updateGoal = (i, field, value) => {
    const updated = [...goals]; updated[i] = { ...updated[i], [field]: value }; setGoals(updated)
  }

  const handleSave = async () => {
    setError(''); setSuccess('')
    if (income === '' || isNaN(Number(income)) || Number(income) < 0)
      return setError('Enter a valid monthly income')
    if (isNaN(Number(fixedExpenses)) || Number(fixedExpenses) < 0)
      return setError('Fixed expenses must be a non-negative number')
    for (const c of commitments) {
      if (!c.name?.trim()) return setError('All commitment names are required')
      if (!c.amount || isNaN(Number(c.amount)) || Number(c.amount) <= 0)
        return setError(`Enter a valid amount for commitment: ${c.name || 'unnamed'}`)
    }
    for (const g of goals) {
      if (!g.name?.trim()) return setError('All goal names are required')
      if (!g.target_amount || isNaN(Number(g.target_amount)) || Number(g.target_amount) <= 0)
        return setError(`Enter a valid target for goal: ${g.name || 'unnamed'}`)
    }
    setSaving(true)
    try {
      await baselineAPI.save({
        monthly_income: Number(income),
        fixed_expenses: Number(fixedExpenses) || 0,
        current_savings: Number(currentSavings) || 0,
        minimum_buffer: Number(minimumBuffer) || 0,
        commitments: commitments.map(c => ({
          name: c.name, amount: Number(c.amount), category: c.category || 'other',
        })),
        savings_goals: goals.map(g => ({
          name: g.name, target_amount: Number(g.target_amount),
          current_amount: Number(g.current_amount) || 0,
          monthly_contribution: Number(g.monthly_contribution) || 0,
          target_date: g.target_date || null,
        })),
      })
      setSuccess('Financial profile saved — dashboards, twin and risk engines now use the new figures.')
    } catch (e) {
      setError(e.message || 'Failed to save profile')
    } finally { setSaving(false) }
  }

  if (loading) {
    return <div className="flex items-center justify-center h-64"><Spinner size="lg" /></div>
  }

  const totalExpenses = (Number(fixedExpenses) || 0) + commitments.reduce((s, c) => s + (Number(c.amount) || 0), 0)
  const surplus = (Number(income) || 0) - totalExpenses

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        subtitle="Financial profile, commitments and account preferences"
        icon={Settings}
        actions={
          <button onClick={handleSave} disabled={saving} className="btn-primary text-sm flex items-center gap-2">
            {saving ? <><Spinner size="sm" /> Saving…</> : <><Save className="w-4 h-4" /> Save profile</>}
          </button>
        }
      />

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />
      <AlertBanner type="success" message={success} onDismiss={() => setSuccess('')} />

      {/* Account */}
      <div className="card p-6 grid sm:grid-cols-3 gap-5">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-accent-blue/20 flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-accent-cyan" />
          </div>
          <div>
            <p className="text-sm text-white font-medium">{user?.name}</p>
            <p className="text-xs text-white/40 break-all">{user?.email}</p>
          </div>
        </div>
        <div>
          <p className="text-xs text-white/40 uppercase tracking-wide mb-1">Password</p>
          <Link to="/security" className="btn-ghost text-xs !px-2 !py-1.5 flex items-center gap-1.5 w-fit">
            <KeyRound className="w-3.5 h-3.5" /> Change in Security Center
          </Link>
        </div>
        <div>
          <p className="text-xs text-white/40 uppercase tracking-wide mb-1">AI mode</p>
          <Badge kind="info">
            <Sparkles className="w-3 h-3" /> Groq when key present · offline engine otherwise
          </Badge>
        </div>
      </div>

      {/* Live preview */}
      {income !== '' && (
        <div className="card p-5 bg-gradient-to-r from-accent-blue/10 via-navy-800 to-accent-violet/10">
          <div className="flex flex-wrap gap-8">
            <PreviewStat label="Income" value={fmt(income)} />
            <PreviewStat label="Total monthly expenses" value={fmt(totalExpenses)} />
            <PreviewStat label="Monthly surplus" value={fmt(surplus)} highlight={surplus >= 0 ? 'green' : 'red'} />
            <PreviewStat label="Commitments tracked" value={String(commitments.length)} />
          </div>
        </div>
      )}

      <Section title="Income & fixed expenses" icon={DollarSign}>
        <div className="grid sm:grid-cols-2 gap-5">
          <FormField label="Monthly income (₹)" required>
            <input type="number" min="0" className="input-field" placeholder="e.g. 52000"
              value={income} onChange={e => setIncome(e.target.value)} />
          </FormField>
          <FormField label="Fixed expenses (₹)" hint="rent, utilities, food">
            <input type="number" min="0" className="input-field" placeholder="e.g. 16500"
              value={fixedExpenses} onChange={e => setFixedExpenses(e.target.value)} />
          </FormField>
        </div>
      </Section>

      <Section title="Savings & safety buffer" icon={Shield}>
        <div className="grid sm:grid-cols-2 gap-5">
          <FormField label="Current savings (₹)">
            <input type="number" min="0" className="input-field" placeholder="e.g. 84000"
              value={currentSavings} onChange={e => setCurrentSavings(e.target.value)} />
          </FormField>
          <FormField label="Minimum safety buffer (₹)" hint="never drop below this">
            <input type="number" min="0" className="input-field" placeholder="e.g. 25000"
              value={minimumBuffer} onChange={e => setMinimumBuffer(e.target.value)} />
          </FormField>
        </div>
      </Section>

      <Section title="Recurring commitments" icon={Shield} subtitle="EMIs, subscriptions and other monthly outflows">
        <div className="space-y-3 mb-4">
          {commitments.map((c, i) => (
            <div key={i} className="flex gap-3 items-start bg-navy-850 rounded-xl p-4">
              <div className="flex-1 grid sm:grid-cols-3 gap-3">
                <input className="input-field" placeholder="Name (e.g. Phone EMI)"
                  value={c.name} onChange={e => updateCommitment(i, 'name', e.target.value)} />
                <input type="number" min="0" className="input-field" placeholder="₹ Amount"
                  value={c.amount} onChange={e => updateCommitment(i, 'amount', e.target.value)} />
                <select className="input-field" value={c.category}
                  onChange={e => updateCommitment(i, 'category', e.target.value)}>
                  <option value="emi">EMI</option>
                  <option value="subscription">Subscription</option>
                  <option value="other">Other</option>
                </select>
              </div>
              <button onClick={() => removeCommitment(i)} className="text-red-400/60 hover:text-red-400 mt-2 flex-shrink-0">
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>
        <button onClick={addCommitment} className="btn-ghost flex items-center gap-1.5 text-sm">
          <Plus className="w-4 h-4" /> Add commitment
        </button>
        <p className="text-[11px] text-white/40 mt-3">
          Tip: the Transactions page lists recurring merchants detected from your statements — mirror them here
          so projections and the Digital Twin stay accurate.
        </p>
      </Section>

      <Section title="Savings goals" icon={Target} subtitle="You can also manage goals with contributions on the Savings Goals page">
        <div className="space-y-3 mb-4">
          {goals.map((g, i) => (
            <div key={i} className="bg-navy-850 rounded-xl p-4">
              <div className="flex items-start justify-between gap-3 mb-3">
                <input className="input-field flex-1" placeholder="Goal name (e.g. Emergency Fund)"
                  value={g.name} onChange={e => updateGoal(i, 'name', e.target.value)} />
                <button onClick={() => removeGoal(i)} className="text-red-400/60 hover:text-red-400 mt-3 flex-shrink-0">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
              <div className="grid sm:grid-cols-4 gap-3">
                <FormField label="Target (₹)">
                  <input type="number" min="0" className="input-field" value={g.target_amount}
                    onChange={e => updateGoal(i, 'target_amount', e.target.value)} />
                </FormField>
                <FormField label="Saved so far (₹)">
                  <input type="number" min="0" className="input-field" value={g.current_amount}
                    onChange={e => updateGoal(i, 'current_amount', e.target.value)} />
                </FormField>
                <FormField label="Monthly (₹)">
                  <input type="number" min="0" className="input-field" value={g.monthly_contribution}
                    onChange={e => updateGoal(i, 'monthly_contribution', e.target.value)} />
                </FormField>
                <FormField label="Target date">
                  <input type="date" className="input-field" value={g.target_date || ''}
                    onChange={e => updateGoal(i, 'target_date', e.target.value)} />
                </FormField>
              </div>
            </div>
          ))}
        </div>
        <button onClick={addGoal} className="btn-ghost flex items-center gap-1.5 text-sm">
          <Plus className="w-4 h-4" /> Add goal
        </button>
      </Section>

      <div className="flex justify-end">
        <button onClick={handleSave} disabled={saving} className="btn-primary flex items-center gap-2">
          {saving ? <><Spinner size="sm" /> Saving…</> : <><Save className="w-4 h-4" /> Save all changes</>}
        </button>
      </div>

      <MethodologyNote title="Where this data is used">
        The profile feeds every engine: surplus math, the Financial Health Score, risk rules, purchase
        affordability, Digital Twin baselines, forecasting fallbacks and Copilot context. Saving here
        immediately changes every downstream calculation.
      </MethodologyNote>
    </div>
  )
}

function Section({ title, icon: Icon, subtitle, children }) {
  return (
    <div className="card p-6">
      <div className="flex items-center gap-2 mb-5">
        <div className="w-8 h-8 rounded-lg bg-accent-blue/20 flex items-center justify-center">
          <Icon className="w-4 h-4 text-accent-cyan" />
        </div>
        <div>
          <h2 className="font-semibold text-white">{title}</h2>
          {subtitle && <p className="text-xs text-white/40">{subtitle}</p>}
        </div>
      </div>
      {children}
    </div>
  )
}

function FormField({ label, hint, required, children }) {
  return (
    <div>
      <label className="label">
        {label} {required && <span className="text-red-400">*</span>}
        {hint && <span className="font-normal text-white/30 ml-1">— {hint}</span>}
      </label>
      {children}
    </div>
  )
}

function PreviewStat({ label, value, highlight }) {
  const color = highlight === 'green' ? 'text-green-400' : highlight === 'red' ? 'text-red-400' : 'text-white'
  return (
    <div>
      <p className="text-xs text-white/40">{label}</p>
      <p className={`text-lg font-bold ${color}`}>{value}</p>
    </div>
  )
}
