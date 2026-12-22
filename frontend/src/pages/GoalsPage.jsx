import { useEffect, useState } from 'react'
import { Target, Plus, Trash2, Pencil, ShieldCheck, PiggyBank } from 'lucide-react'
import { goalsAPI } from '../services/api'
import AlertBanner from '../components/AlertBanner'
import Spinner from '../components/Spinner'
import StatCard from '../components/StatCard'
import {
  fmt, fmtDate, Badge, CardSkeleton, EmptyState, ProgressBar, PageHeader, Modal, InfoRow, MethodologyNote,
} from '../components/ui'

export default function GoalsPage() {
  const [goals, setGoals] = useState([])
  const [ef, setEf] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [modal, setModal] = useState(null) // {mode:'create'|'edit'|'contribute', goal?}

  const load = async () => {
    try {
      const [g, e] = await Promise.all([
        goalsAPI.list(),
        goalsAPI.emergencyFund().catch(() => null),
      ])
      setGoals(g); setEf(e)
    } catch (e) { setError(e.message) } finally { setLoading(false) }
  }

  useEffect(() => { load() }, [])

  const openCreate = () => setModal({ mode: 'create' })
  const openEdit = (goal) => setModal({ mode: 'edit', goal })
  const openContribute = (goal) => setModal({ mode: 'contribute', goal })
  const close = () => setModal(null)

  const remove = async (id) => {
    if (!window.confirm('Delete this savings goal?')) return
    try { await goalsAPI.remove(id); setNotice('Goal deleted.'); load() }
    catch (e) { setError(e.message) }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Savings Goals & Emergency Fund"
        subtitle="Create goals, log contributions and see required monthly funding computed exactly"
        icon={Target}
        actions={
          <button onClick={openCreate} className="btn-primary text-sm flex items-center gap-2">
            <Plus className="w-4 h-4" /> New goal
          </button>
        }
      />

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />
      <AlertBanner type="success" message={notice} onDismiss={() => setNotice('')} />

      {ef && (
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
          <StatCard title="Emergency fund target" value={fmt(ef.target_amount)} icon={ShieldCheck} color="blue"
            subtitle="6 × essential monthly outflow" />
          <StatCard title="Current emergency fund" value={fmt(ef.current_amount)} icon={PiggyBank} color="green" />
          <StatCard title="Funding gap" value={fmt(ef.funding_gap)} icon={Target} color={ef.funding_gap > 0 ? 'orange' : 'green'} />
          <StatCard title="Required monthly contribution" value={`${fmt(ef.required_monthly_contribution)}/mo`}
            subtitle={ef.estimated_months_to_target == null ? 'Needs positive surplus'
              : ef.estimated_months_to_target === 0 ? 'Fully funded'
              : `≈ ${ef.estimated_months_to_target.toFixed(1)} months at full surplus`}
            icon={Target} color="violet" />
        </div>
      )}

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="space-y-4">
          <h2 className="text-lg font-semibold text-white">Your goals</h2>
          {loading ? (
            <>{[0, 1].map(i => <CardSkeleton key={i} />)}</>
          ) : goals.length === 0 ? (
            <div className="card p-10">
              <EmptyState icon={Target} title="No savings goals yet"
                message="Create your first goal to unlock completion timelines and delay analysis in the Digital Twin." />
            </div>
          ) : goals.map(g => (
            <div key={g.id} className="card p-5">
              <div className="flex items-start justify-between gap-3 mb-3">
                <div>
                  <h3 className="font-semibold text-white">{g.name}</h3>
                  <p className="text-xs text-white/40 mt-0.5">
                    Created {fmtDate(g.created_at)}
                    {g.target_date && ` · target by ${g.target_date}`}
                    {g.required_monthly != null && ` · needs ${fmt(g.required_monthly)}/mo to hit the date`}
                  </p>
                </div>
                <div className="flex gap-1">
                  <button onClick={() => openContribute(g)} className="btn-ghost !p-2" title="Add contribution">
                    <PiggyBank className="w-4 h-4" />
                  </button>
                  <button onClick={() => openEdit(g)} className="btn-ghost !p-2" title="Edit goal">
                    <Pencil className="w-4 h-4" />
                  </button>
                  <button onClick={() => remove(g.id)} className="btn-ghost !p-2 text-red-300/70 hover:text-red-300" title="Delete goal">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
              <ProgressBar pct={g.progress_pct} tone={g.progress_pct >= 75 ? 'green' : 'violet'} />
              <div className="flex justify-between text-xs text-white/50 mt-2">
                <span>{fmt(g.current_amount)} of {fmt(g.target_amount)} · {g.progress_pct.toFixed(0)}%</span>
                <span>
                  {g.months_to_complete != null
                    ? `~${g.months_to_complete.toFixed(1)} months at ${fmt(g.monthly_contribution)}/mo`
                    : g.projected_completion ? `Projected: ${g.projected_completion}`
                      : 'Set a monthly contribution for a timeline'}
                </span>
              </div>
              {!g.is_active && <Badge kind="medium">paused</Badge>}
            </div>
          ))}
        </div>

        <div className="space-y-6">
          <div className="card p-6">
            <h2 className="text-lg font-semibold text-white mb-3">Emergency fund calculator</h2>
            {ef ? (
              <>
                <div className="space-y-2">
                  <InfoRow label="Target (6 × essentials)" value={fmt(ef.target_amount)} />
                  <InfoRow label="Current fund" value={fmt(ef.current_amount)} tone="good" />
                  <InfoRow label="Funding gap" value={fmt(ef.funding_gap)} tone={ef.funding_gap > 0 ? 'warn' : 'good'} />
                  <InfoRow label="Required monthly (12-month plan)" value={`${fmt(ef.required_monthly_contribution)}/mo`} />
                  <InfoRow label="Months to target at full surplus"
                    value={ef.estimated_months_to_target == null ? 'needs a positive surplus'
                      : ef.estimated_months_to_target === 0 ? 'fully funded'
                      : ef.estimated_months_to_target.toFixed(1)} />
                </div>
                <ProgressBar pct={ef.target_amount ? (ef.current_amount / ef.target_amount) * 100 : 0} tone="blue" />
                <p className="text-[11px] text-white/40 mt-4 leading-relaxed">{ef.explanation}</p>
              </>
            ) : (
              <EmptyState icon={ShieldCheck} title="Set up your profile"
                message="The emergency fund calculator uses your stored essential expenses."
                action={{ label: 'Open Settings', to: '/settings' }} />
            )}
          </div>

          <MethodologyNote title="Required monthly contribution">
            For goals with a target date: (target − saved) ÷ months remaining. Without a date: months to complete =
            (target − saved) ÷ monthly contribution, so projected completion dates are derived from your own pace.
          </MethodologyNote>
        </div>
      </div>

      <GoalModal modal={modal} close={close} refresh={load}
        setBusy={setBusy} busy={busy} setError={setError} setNotice={setNotice} />
    </div>
  )
}

function GoalModal({ modal, close, refresh, setBusy, busy, setError, setNotice }) {
  const [form, setForm] = useState({})
  const [amount, setAmount] = useState('')
  const [note, setNote] = useState('')

  useEffect(() => {
    if (!modal) return
    if (modal.mode === 'contribute') { setAmount(''); setNote('') }
    else {
      const g = modal.goal || {}
      setForm({
        name: g.name || '',
        target_amount: g.target_amount ?? '',
        current_amount: g.current_amount ?? '',
        monthly_contribution: g.monthly_contribution ?? '',
        target_date: g.target_date || '',
      })
    }
  }, [modal])

  if (!modal) return null

  const submit = async (e) => {
    e.preventDefault(); setError(''); setNotice('')
    setBusy('modal')
    try {
      if (modal.mode === 'create') {
        await goalsAPI.create({
          name: form.name.trim(),
          target_amount: Number(form.target_amount),
          current_amount: Number(form.current_amount) || 0,
          monthly_contribution: Number(form.monthly_contribution) || 0,
          target_date: form.target_date || null,
        })
        setNotice('Goal created.')
      } else if (modal.mode === 'edit') {
        await goalsAPI.update(modal.goal.id, {
          name: form.name.trim(),
          target_amount: Number(form.target_amount),
          current_amount: Number(form.current_amount) || 0,
          monthly_contribution: Number(form.monthly_contribution) || 0,
          target_date: form.target_date || null,
        })
        setNotice('Goal updated.')
      } else {
        await goalsAPI.contribute(modal.goal.id, Number(amount), note || null)
        setNotice('Contribution recorded and goal balance updated.')
      }
      refresh(); close()
    } catch (err) { setError(err.message) } finally { setBusy('') }
  }

  const titles = { create: 'Create savings goal', edit: 'Edit goal', contribute: `Add contribution — ${modal.goal?.name}` }

  return (
    <Modal open onClose={close} title={titles[modal.mode]}
      footer={
        <>
          <button onClick={close} className="btn-secondary text-sm !px-4">Cancel</button>
          <button onClick={submit} disabled={busy === 'modal'} className="btn-primary text-sm !px-4 flex items-center gap-2">
            {busy === 'modal' ? <Spinner size="sm" /> : null}
            {modal.mode === 'contribute' ? 'Record contribution' : 'Save goal'}
          </button>
        </>
      }>
      {modal.mode === 'contribute' ? (
        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="label">Contribution amount (₹)</label>
            <input type="number" min="1" className="input-field" value={amount}
              onChange={e => setAmount(e.target.value)} required />
          </div>
          <div>
            <label className="label">Note (optional)</label>
            <input className="input-field" value={note} onChange={e => setNote(e.target.value)}
              placeholder="e.g. monthly auto-transfer" />
          </div>
          <p className="text-[11px] text-white/40">
            The amount is added to the goal balance immediately and stored in your contribution history.
          </p>
        </form>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="label">Goal name</label>
            <input className="input-field" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Target amount (₹)</label>
              <input type="number" min="1" className="input-field" value={form.target_amount}
                onChange={e => setForm(f => ({ ...f, target_amount: e.target.value }))} required />
            </div>
            <div>
              <label className="label">Saved so far (₹)</label>
              <input type="number" min="0" className="input-field" value={form.current_amount}
                onChange={e => setForm(f => ({ ...f, current_amount: e.target.value }))} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Monthly contribution (₹)</label>
              <input type="number" min="0" className="input-field" value={form.monthly_contribution}
                onChange={e => setForm(f => ({ ...f, monthly_contribution: e.target.value }))} />
            </div>
            <div>
              <label className="label">Target date (optional)</label>
              <input type="date" className="input-field" value={form.target_date}
                onChange={e => setForm(f => ({ ...f, target_date: e.target.value }))} />
            </div>
          </div>
        </form>
      )}
    </Modal>
  )
}
