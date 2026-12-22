import { useEffect, useMemo, useState } from 'react'
import {
  BellRing, RefreshCw, CheckCheck, Play, Pause, Pencil, Trash2, Plus,
  Zap, Repeat2, ShieldCheck, Clock, FileText, ArrowRight, Bot, Power,
} from 'lucide-react'
import { automationAPI, alertsAPI, goalsAPI } from '../services/api'
import AlertBanner from '../components/AlertBanner'
import Spinner from '../components/Spinner'
import StatCard from '../components/StatCard'
import {
  fmt, fmtDate, Badge, CardSkeleton, EmptyState, PageHeader, Modal, MethodologyNote,
} from '../components/ui'

const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'rules', label: 'Rules' },
  { key: 'subscriptions', label: 'Subscriptions' },
  { key: 'executions', label: 'Executions' },
  { key: 'reports', label: 'Reports' },
  { key: 'alerts', label: 'Alerts' },
]

const SEVERITY_BADGE = { critical: 'critical', warning: 'warning', info: 'info' }
const STATUS_BADGE = { success: 'ok', skipped: 'medium', failed: 'critical' }

export default function AutomationPage() {
  const [tab, setTab] = useState('overview')
  const [overview, setOverview] = useState(null)
  const [rules, setRules] = useState([])
  const [catalog, setCatalog] = useState({ conditions: [], actions: [], events: [], schedules: [] })
  const [executions, setExecutions] = useState([])
  const [subscriptions, setSubscriptions] = useState([])
  const [reports, setReports] = useState([])
  const [alerts, setAlerts] = useState([])
  const [goals, setGoals] = useState([])
  const [templates, setTemplates] = useState([])
  const [simResult, setSimResult] = useState(null)
  const [ruleSearch, setRuleSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [ruleModal, setRuleModal] = useState(null)   // {mode:'create'|'edit', rule?}
  const [reportModal, setReportModal] = useState(null)

  const loadAll = async () => {
    try {
      const [ov, ru, cat, ex, subs, reps, al, gl, tpl] = await Promise.all([
        automationAPI.overview(),
        automationAPI.rules(),
        automationAPI.catalog(),
        automationAPI.executions(50),
        automationAPI.subscriptions(),
        automationAPI.reports(),
        alertsAPI.list(false, true),
        goalsAPI.list().catch(() => []),
        automationAPI.templates().catch(() => []),
      ])
      setOverview(ov); setRules(ru); setCatalog(cat); setExecutions(ex)
      setSubscriptions(subs); setReports(reps); setAlerts(al); setGoals(gl)
      setTemplates(tpl)
    } catch (e) { setError(e.message) } finally { setLoading(false) }
  }

  useEffect(() => { loadAll() }, [])

  const refreshCore = async (message) => {
    try {
      const [ov, ex, al] = await Promise.all([
        automationAPI.overview(), automationAPI.executions(50), alertsAPI.list(false, true),
      ])
      setOverview(ov); setExecutions(ex); setAlerts(al)
      if (message) setNotice(message)
    } catch (e) { setError(e.message) }
  }

  const runEvaluate = async () => {
    setBusy('evaluate'); setError(''); setNotice('')
    try {
      const res = await automationAPI.evaluate()
      setNotice(`Scheduled evaluation completed: ${res.rules_executed} rule run(s), `
        + `${res.reports_generated} report(s) generated, ${res.new_alerts} new alert(s).`)
      await loadAll()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const runRule = async (id, name) => {
    setBusy(`run-${id}`); setError(''); setNotice('')
    try {
      const res = await automationAPI.runRule(id)
      setNotice(`“${name}” run → ${res.status}`
        + (res.status === 'failed' ? ` (${res.error || 'error'})` : ''))
      await loadAll()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const setStatus = async (id, name, status) => {
    setBusy(`status-${id}`); setError('')
    try {
      await automationAPI.updateRule(id, { status })
      setNotice(`“${name}” is now ${status}.`)
      await loadAll()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const deleteRule = async (id, name) => {
    if (!window.confirm(`Delete automation rule “${name}”? Its execution history is removed too.`)) return
    setBusy(`delete-${id}`); setError('')
    try {
      await automationAPI.deleteRule(id)
      setNotice(`Rule “${name}” deleted.`)
      await loadAll()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const syncSubs = async () => {
    setBusy('sync'); setError(''); setNotice('')
    try {
      const res = await automationAPI.syncSubscriptions()
      setNotice(`Recomputed recurring-payment predictions: ${res.count} detected payment(s).`)
      await loadAll()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const reviewSub = async (id, name, confirmValue) => {
    setBusy(`sub-${id}`); setError('')
    try {
      await automationAPI.reviewSubscription(id, confirmValue)
      setNotice(confirmValue === true
        ? `“${name}” marked reviewed and confirmed as an active subscription.`
        : confirmValue === false
          ? `“${name}” marked reviewed and not a confirmed subscription.`
          : `“${name}” marked reviewed.`)
      await loadAll()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const generateReport = async (periodType, force = false) => {
    setBusy(`report-${periodType}`); setError(''); setNotice('')
    try {
      const res = await automationAPI.generateReport(periodType, force)
      setNotice(res.created
        ? `${periodType === 'weekly' ? 'Weekly' : 'Monthly'} report generated for ${res.report.period_key}.`
        : `The ${periodType} report for ${res.report.period_key} already exists — use “Regenerate” to recompute it.`)
      await loadAll()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const openReport = async (id) => {
    setBusy(`report-view-${id}`); setError('')
    try { setReportModal(await automationAPI.reportDetail(id)) }
    catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const testRule = async (payload, label = 'Rule') => {
    setBusy('simulate'); setError(''); setSimResult(null)
    try {
      setSimResult({ label, ...(await automationAPI.simulateRule(payload)) })
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const createFromTemplate = async (code) => {
    if (!code) return
    setBusy('template'); setError(''); setNotice('')
    try {
      const res = await automationAPI.createFromTemplate(code)
      setNotice(res.message)
      await loadAll()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const visibleRules = rules.filter(r => {
    const q = ruleSearch.trim().toLowerCase()
    const matchesQ = !q || r.name.toLowerCase().includes(q)
      || (r.description || '').toLowerCase().includes(q)
      || conditionLabel(r.condition_type).toLowerCase().includes(q)
    const matchesStatus = !statusFilter || r.status === statusFilter
    return matchesQ && matchesStatus
  })

  const resolveAlert = async (id) => {
    try {
      await alertsAPI.resolve(id)
      setAlerts(a => a.filter(x => x.id !== id))
      setOverview(o => o ? { ...o, unresolved_alerts: Math.max(0, o.unresolved_alerts - 1) } : o)
    } catch (e) { setError(e.message) }
  }

  const markAllAlertsRead = async () => {
    setBusy('readall')
    try {
      await alertsAPI.markAllRead()
      setNotice('All alerts marked read.')
      await refreshCore()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const conditionLabel = (code) => (catalog.conditions.find(c => c.code === code) || {}).label || code
  const actionLabel = (code) => (catalog.actions.find(a => a.code === code) || {}).label || code

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="skeleton h-14 w-80" />
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">{[0, 1, 2, 3].map(i => <CardSkeleton key={i} />)}</div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Automation Center"
        subtitle="Event-driven and scheduled financial automation with persistent execution history"
        icon={BellRing}
        actions={
          <>
            <button onClick={markAllAlertsRead} disabled={busy === 'readall'} className="btn-secondary text-sm flex items-center gap-2">
              {busy === 'readall' ? <Spinner size="sm" /> : <CheckCheck className="w-4 h-4" />} Mark alerts read
            </button>
            <button onClick={runEvaluate} disabled={busy === 'evaluate'} className="btn-primary text-sm flex items-center gap-2">
              {busy === 'evaluate' ? <><Spinner size="sm" /> Evaluating…</> : <><RefreshCw className="w-4 h-4" /> Run automation now</>}
            </button>
          </>
        }
      />

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />
      <AlertBanner type="success" message={notice} onDismiss={() => setNotice('')} />

      {/* Tabs */}
      <div className="card p-2 flex flex-wrap gap-1">
        {TABS.map(t => (
          <button key={t.key} onClick={() => setTab(t.key)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
              tab === t.key ? 'bg-gradient-to-r from-accent-blue/30 to-accent-cyan/10 text-accent-cyan'
                : 'text-white/55 hover:text-white hover:bg-white/5'
            }`}>
            {t.label}
            {t.key === 'alerts' && overview?.unresolved_alerts > 0 && (
              <span className="ml-1.5 text-[10px] bg-red-500/30 text-red-300 rounded-full px-1.5 py-0.5">
                {overview.unresolved_alerts}
              </span>
            )}
          </button>
        ))}
      </div>

      {tab === 'overview' && (
        <div className="space-y-6">
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
            <StatCard title="Active rules" value={`${overview.rules_active}/${overview.rules_total}`}
              subtitle={`${overview.rules_paused} paused · ${overview.rules_disabled} disabled`}
              icon={Zap} color="blue" />
            <StatCard title="Executions (30 days)"
              value={overview.executions_30d.total}
              subtitle={`${overview.executions_30d.success} success · ${overview.executions_30d.skipped} skipped · ${overview.executions_30d.failed} failed`}
              icon={Clock} color={overview.executions_30d.failed ? 'orange' : 'teal'} />
            <StatCard title="Unresolved alerts" value={overview.unresolved_alerts}
              subtitle="Resolve them once acted on" icon={BellRing} color="violet" />
            <StatCard title="Payments due ≤ 7 days"
              value={overview.payments_due_within_7_days}
              subtitle={`${overview.subscriptions_detected} detected · ${overview.subscriptions_confirmed} confirmed`}
              icon={Repeat2} color="green" />
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
            <StatCard title="Executions (all time)"
              value={overview.executions_total.total}
              subtitle={`${overview.executions_total.success} success · ${overview.executions_total.skipped} skipped · ${overview.executions_total.failed} failed`}
              icon={Clock} color={overview.executions_total.failed ? 'orange' : 'teal'} />
            <StatCard title="Alerts generated by automation"
              value={overview.impact.alerts_generated_by_automation}
              subtitle="Stored notifications from rule actions" icon={BellRing} color="violet" />
            <StatCard title="Goal warnings"
              value={overview.impact.goal_warnings}
              subtitle="Goal alerts + recalculations" icon={Zap} color="blue" />
            <StatCard title="Cash-flow warnings"
              value={overview.impact.cashflow_warnings}
              subtitle="Shortage + budget threshold alerts" icon={ShieldCheck} color="orange" />
          </div>

          <div className="grid lg:grid-cols-3 gap-6">
            <div className="card p-6">
              <h2 className="text-lg font-semibold text-white mb-4">Most frequently triggered rules</h2>
              {overview.impact.top_triggered_rules.length === 0 ? (
                <p className="text-xs text-white/40">No successful executions recorded yet.</p>
              ) : (
                <div className="space-y-2">
                  {overview.impact.top_triggered_rules.map(t => (
                    <div key={t.rule_id} className="flex items-center justify-between rounded-lg bg-white/5 px-3 py-2">
                      <span className="text-xs text-white/75 truncate">{t.rule_name}</span>
                      <Badge kind="ok">{t.successful_executions}×</Badge>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div className="card p-6">
              <h2 className="text-lg font-semibold text-white mb-4">Recent automation activity</h2>
              {overview.impact.recent_activity.length === 0 ? (
                <p className="text-xs text-white/40">No executions yet.</p>
              ) : (
                <div className="space-y-2 max-h-56 overflow-y-auto">
                  {overview.impact.recent_activity.map((a, i) => (
                    <div key={i} className="rounded-lg bg-white/5 px-3 py-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs text-white/75 truncate">{a.rule_name}</span>
                        <Badge kind={STATUS_BADGE[a.status] || 'info'}>{a.status}</Badge>
                      </div>
                      <p className="text-[10px] text-white/35 mt-0.5">
                        {a.triggered_by} · {a.created_at ? new Date(a.created_at).toLocaleString('en-IN') : ''}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div className="card p-6">
              <h2 className="text-lg font-semibold text-white mb-4">Subscription payments approaching</h2>
              {overview.impact.subscription_payments_approaching.length === 0 ? (
                <p className="text-xs text-white/40">No predicted payments within the next 7 days.</p>
              ) : (
                <div className="space-y-2">
                  {overview.impact.subscription_payments_approaching.map((s, i) => (
                    <div key={i} className="flex items-center justify-between rounded-lg bg-white/5 px-3 py-2">
                      <span className="text-xs text-white/75 truncate">{s.name}</span>
                      <span className="text-xs text-accent-cyan">{s.next_due} · {fmt(s.avg_amount)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="grid lg:grid-cols-2 gap-6">
            <div className="card p-6">
              <div className="flex items-center gap-2 mb-4">
                <ShieldCheck className="w-5 h-5 text-accent-cyan" />
                <h2 className="text-lg font-semibold text-white">Execution engine status</h2>
              </div>
              <div className="space-y-2 text-sm">
                <Row label="Scheduler thread" value={overview.scheduler.running ? 'Running' : 'Stopped'}
                  tone={overview.scheduler.running ? 'good' : 'warn'} />
                <Row label="Enabled in config" value={String(overview.scheduler.enabled)} />
                <Row label="Tick interval" value={`${overview.scheduler.interval_minutes} minutes`} />
                <Row label="Ticks completed" value={String(overview.scheduler.ticks)} />
                <Row label="Last tick" value={overview.scheduler.last_tick ? new Date(overview.scheduler.last_tick).toLocaleString('en-IN') : '—'} />
                <Row label="Last error" value={overview.scheduler.last_error || '—'}
                  tone={overview.scheduler.last_error ? 'bad' : undefined} />
              </div>
              <p className="text-[11px] text-white/40 mt-4 leading-relaxed">{overview.scheduler.note}</p>
            </div>

            <div className="card p-6">
              <h2 className="text-lg font-semibold text-white mb-3">Latest automated reports</h2>
              <div className="space-y-2 text-sm">
                <Row label="Weekly report saved" value={overview.latest_report_periods.weekly || 'not generated yet'} />
                <Row label="Monthly report saved" value={overview.latest_report_periods.monthly || 'not generated yet'} />
                <Row label="Reports stored" value={String(overview.reports_saved)} />
              </div>
              <div className="flex flex-wrap gap-3 mt-4">
                <button onClick={() => generateReport('weekly')} disabled={busy === 'report-weekly'}
                  className="btn-secondary text-xs !px-4 !py-2">
                  {busy === 'report-weekly' ? <Spinner size="sm" /> : <FileText className="w-4 h-4 inline mr-1" />} Generate weekly
                </button>
                <button onClick={() => generateReport('monthly')} disabled={busy === 'report-monthly'}
                  className="btn-secondary text-xs !px-4 !py-2">
                  {busy === 'report-monthly' ? <Spinner size="sm" /> : <FileText className="w-4 h-4 inline mr-1" />} Generate monthly
                </button>
                <button onClick={() => setTab('reports')} className="btn-ghost text-xs">View all reports <ArrowRight className="w-3 h-3 inline" /></button>
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'rules' && (
        <div className="space-y-4">
          <div className="card p-4 grid sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
            <div>
              <label className="label">Search rules</label>
              <input className="input-field" placeholder="Name, description or condition…"
                value={ruleSearch} onChange={e => setRuleSearch(e.target.value)} />
            </div>
            <div>
              <label className="label">Status</label>
              <select className="input-field" value={statusFilter}
                onChange={e => setStatusFilter(e.target.value)}>
                <option value="">All statuses</option>
                <option value="active">Active</option>
                <option value="paused">Paused</option>
                <option value="disabled">Disabled</option>
              </select>
            </div>
            <div>
              <label className="label">Add from template</label>
              <select className="input-field" value="" disabled={busy === 'template'}
                onChange={e => createFromTemplate(e.target.value)}>
                <option value="">{busy === 'template' ? 'Creating…' : 'Choose a template…'}</option>
                {templates.map(t => <option key={t.code} value={t.code}>{t.name}</option>)}
              </select>
            </div>
            <button onClick={() => setRuleModal({ mode: 'create' })} className="btn-primary text-sm flex items-center gap-2 justify-center">
              <Plus className="w-4 h-4" /> New custom rule
            </button>
          </div>

          {simResult && (
            <div className="card p-5 bg-gradient-to-r from-accent-blue/10 to-accent-violet/10 animate-fade-up">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <h3 className="text-sm font-semibold text-white">Dry-run result — {simResult.label}</h3>
                <div className="flex items-center gap-2">
                  <Badge kind={simResult.would_execute ? 'ok' : 'medium'}>
                    {simResult.would_execute ? 'Would trigger' : 'Would not trigger'}
                  </Badge>
                  <button onClick={() => setSimResult(null)} className="btn-ghost !px-2 !py-1 text-xs">×</button>
                </div>
              </div>
              <p className="text-sm text-white/70">{simResult.condition_label}
                {simResult.comparison && <span className="text-white/40"> ({simResult.comparison})</span>}</p>
              <div className="grid sm:grid-cols-3 gap-3 mt-3 text-sm">
                <div className="rounded-lg bg-white/5 px-3 py-2">
                  <p className="text-[10px] text-white/40 uppercase">Observed value</p>
                  <p className="text-white font-semibold">{String(simResult.observed_value)}</p>
                </div>
                <div className="rounded-lg bg-white/5 px-3 py-2">
                  <p className="text-[10px] text-white/40 uppercase">Threshold</p>
                  <p className="text-white font-semibold">{String(simResult.threshold)}</p>
                </div>
                <div className="rounded-lg bg-white/5 px-3 py-2">
                  <p className="text-[10px] text-white/40 uppercase">Expected action</p>
                  <p className="text-white font-semibold">{simResult.action_label}</p>
                </div>
              </div>
              <p className="text-[11px] text-white/45 mt-2">{simResult.action_explanation}</p>
              {simResult.reason && <p className="text-[11px] text-orange-300/90 mt-1">{simResult.reason}</p>}
              <p className="text-[10px] text-white/30 mt-1">{simResult.note}</p>
            </div>
          )}

          {rules.length === 0 ? (
            <div className="card p-10">
              <EmptyState icon={Zap} title="No automation rules yet"
                message="Create an IF/THEN rule yourself, or add one of the ready-made templates above — templates create real database-backed rules." />
            </div>
          ) : visibleRules.length === 0 ? (
            <div className="card p-10">
              <EmptyState icon={Zap} title="No rules match your filters"
                message="Adjust the search text or status filter." />
            </div>
          ) : visibleRules.map(r => (
            <div key={r.id} className="card p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-semibold text-white">{r.name}</h3>
                    <Badge kind={r.status === 'active' ? 'ok' : r.status === 'paused' ? 'medium' : 'info'}>{r.status}</Badge>
                    <Badge kind="info">{r.trigger_type === 'event' ? `on ${r.event_type?.replace('_', ' ')}` : `${r.schedule} schedule`}</Badge>
                  </div>
                  {r.description && <p className="text-xs text-white/40 mt-1 max-w-xl">{r.description}</p>}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button onClick={() => testRule({ rule_id: r.id }, r.name)} disabled={busy === 'simulate'}
                    className="btn-ghost !p-2" title="Test rule (dry run)">
                    {busy === 'simulate' ? <Spinner size="sm" /> : <Bot className="w-4 h-4" />}
                  </button>
                  <button onClick={() => runRule(r.id, r.name)} disabled={busy === `run-${r.id}`}
                    className="btn-ghost !p-2" title="Run now">
                    {busy === `run-${r.id}` ? <Spinner size="sm" /> : <Play className="w-4 h-4" />}
                  </button>
                  <button onClick={() => setStatus(r.id, r.name, r.status === 'paused' ? 'active' : 'paused')}
                    disabled={busy === `status-${r.id}`} className="btn-ghost !p-2"
                    title={r.status === 'paused' ? 'Resume' : 'Pause'}>
                    {r.status === 'paused' ? <Play className="w-4 h-4" /> : <Pause className="w-4 h-4" />}
                  </button>
                  <button onClick={() => setStatus(r.id, r.name, r.status === 'disabled' ? 'active' : 'disabled')}
                    disabled={busy === `status-${r.id}`} className="btn-ghost !p-2"
                    title={r.status === 'disabled' ? 'Enable' : 'Disable'}>
                    <Power className="w-4 h-4" />
                  </button>
                  <button onClick={() => setRuleModal({ mode: 'edit', rule: r })} className="btn-ghost !p-2" title="Edit">
                    <Pencil className="w-4 h-4" />
                  </button>
                  <button onClick={() => deleteRule(r.id, r.name)} disabled={busy === `delete-${r.id}`}
                    className="btn-ghost !p-2 text-red-300/70 hover:text-red-300" title="Delete">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>

              <div className="mt-4 grid md:grid-cols-[1fr_auto_1fr] gap-3 items-stretch">
                <div className="rounded-xl bg-accent-blue/10 border border-accent-blue/20 p-3">
                  <p className="text-[10px] uppercase tracking-wide text-accent-cyan font-semibold">If</p>
                  <p className="text-sm text-white/85 mt-1">
                    {conditionLabel(r.condition_type)}
                    {r.threshold != null && (
                      <span className="text-accent-cyan font-semibold"> {fmt(r.threshold)}</span>
                    )}
                    {r.condition_type === 'goal_behind_schedule' && r.goal_id && (
                      <span className="text-white/40"> (goal #{r.goal_id})</span>
                    )}
                  </p>
                </div>
                <ArrowRight className="w-5 h-5 text-white/30 self-center hidden md:block" />
                <div className="rounded-xl bg-accent-violet/10 border border-accent-violet/20 p-3">
                  <p className="text-[10px] uppercase tracking-wide text-accent-violet font-semibold">Then</p>
                  <p className="text-sm text-white/85 mt-1">{actionLabel(r.action_type)}</p>
                </div>
              </div>

              <div className="flex flex-wrap gap-4 mt-3 text-[11px] text-white/40">
                <span>Executions: {r.execution_count}</span>
                <span>Last status: {r.last_execution_status || 'never run'}</span>
                <span>Last run: {r.last_run_at ? new Date(r.last_run_at).toLocaleString('en-IN') : '—'}</span>
                <button className="underline hover:text-white/70"
                  onClick={() => automationAPI.ruleExecutions(r.id).then(setExecutions).then(() => setTab('executions'))}>
                  View this rule's history
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'subscriptions' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-white">Recurring payment intelligence</h2>
              <p className="text-xs text-white/40 mt-0.5">
                Detected = statistical detection from transactions. Confirmed = you verified it as an active subscription.
              </p>
            </div>
            <button onClick={syncSubs} disabled={busy === 'sync'} className="btn-secondary text-sm flex items-center gap-2">
              {busy === 'sync' ? <><Spinner size="sm" /> Recomputing…</> : <><RefreshCw className="w-4 h-4" /> Recompute predictions</>}
            </button>
          </div>
          {subscriptions.length === 0 ? (
            <div className="card p-10">
              <EmptyState icon={Repeat2} title="No recurring payments detected yet"
                message="Import transactions (or load sample data), then recompute predictions to estimate next payment dates and costs." />
            </div>
          ) : (
            <div className="grid md:grid-cols-2 gap-4">
              {subscriptions.map(s => (
                <div key={s.id} className={`card p-5 ${s.potential_duplicate_of ? 'border-orange-500/30' : ''}`}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="font-semibold text-white truncate">{s.display_name}</h3>
                      <p className="text-[11px] text-white/40 mt-0.5">
                        Seen in {s.months_seen} month(s) · {s.occurrences} charge(s) · every ~{s.interval_days} days
                      </p>
                    </div>
                    <div className="flex flex-col items-end gap-1">
                      {s.is_confirmed
                        ? <Badge kind="ok">confirmed subscription</Badge>
                        : <Badge kind="info">detected</Badge>}
                      {s.is_reviewed && !s.is_confirmed && <Badge kind="medium">reviewed</Badge>}
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-2 mt-4 text-center">
                    <MiniStat label="Average" value={fmt(s.avg_amount)} />
                    <MiniStat label="Monthly" value={fmt(s.monthly_cost)} />
                    <MiniStat label="Annual" value={fmt(s.annual_cost)} />
                  </div>
                  <div className="mt-3 text-xs text-white/55 flex flex-wrap gap-3">
                    <span>Last charge: {s.last_seen || '—'}</span>
                    <span className="text-accent-cyan">Next predicted: {s.next_due || '—'}</span>
                  </div>
                  {s.potential_duplicate_of && (
                    <p className="text-[11px] text-orange-300/90 mt-2">
                      Possible duplicate of “{s.potential_duplicate_of}” — review both before renewing.
                    </p>
                  )}
                  <div className="flex flex-wrap gap-2 mt-4">
                    <button onClick={() => reviewSub(s.id, s.display_name, true)} disabled={busy === `sub-${s.id}`}
                      className="btn-secondary text-xs !px-3 !py-1.5">
                      {busy === `sub-${s.id}` ? <Spinner size="sm" /> : 'Mark reviewed & confirm'}
                    </button>
                    <button onClick={() => reviewSub(s.id, s.display_name, false)} disabled={busy === `sub-${s.id}`}
                      className="btn-ghost text-xs !px-3 !py-1.5">
                      Not a subscription
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'executions' && (
        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-4">Execution history</h2>
          {executions.length === 0 ? (
            <EmptyState icon={Clock} title="No executions recorded yet"
              message="Run a rule manually, import transactions, or use “Run automation now”." />
          ) : (
            <div className="overflow-x-auto max-h-[520px] overflow-y-auto">
              <table className="table-base">
                <thead className="sticky top-0 bg-navy-800"><tr>
                  <th>When</th><th>Rule</th><th>Trigger</th><th>Status</th><th>Outcome</th>
                </tr></thead>
                <tbody>
                  {executions.map(e => (
                    <tr key={e.id}>
                      <td className="whitespace-nowrap text-white/50">{new Date(e.created_at).toLocaleString('en-IN')}</td>
                      <td className="max-w-[160px] truncate">{e.rule_name}</td>
                      <td className="capitalize">{e.triggered_by}</td>
                      <td><Badge kind={STATUS_BADGE[e.status] || 'info'}>{e.status}</Badge></td>
                      <td className="max-w-[380px]">
                        {e.error
                          ? <span className="text-red-300">{e.error}</span>
                          : <span title={e.detail}>{e.detail}</span>}
                        {e.details && (
                          <details className="mt-1">
                            <summary className="text-[10px] text-accent-cyan cursor-pointer">
                              Why: {e.details.condition_label || e.details.condition || '—'}
                            </summary>
                            <div className="mt-1 space-y-0.5 text-[11px] text-white/60">
                              <p>Trigger source: {e.details.trigger_source}</p>
                              <p>Condition: {e.details.condition_label || e.details.condition}</p>
                              <p>Observed value: {String(e.details.observed_value)} · Threshold: {String(e.details.threshold)}</p>
                              <p>Condition passed: {String(e.details.condition_passed)}</p>
                              <p>Action attempted: {e.details.action_attempted}</p>
                              <p>Action result: {e.details.action_result}</p>
                              <p>Executed at: {e.details.executed_at}</p>
                            </div>
                          </details>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'reports' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold text-white">Automated reports</h2>
            <div className="flex gap-2">
              <button onClick={() => generateReport('weekly')} disabled={busy === 'report-weekly'} className="btn-secondary text-xs !px-4 !py-2">
                Generate weekly
              </button>
              <button onClick={() => generateReport('monthly')} disabled={busy === 'report-monthly'} className="btn-secondary text-xs !px-4 !py-2">
                Generate monthly
              </button>
            </div>
          </div>
          {reports.length === 0 ? (
            <div className="card p-10">
              <EmptyState icon={FileText} title="No automated reports stored yet"
                message="Weekly and monthly summaries are generated by the scheduler (or on demand) and saved here with diffs against the previous period." />
            </div>
          ) : (
            <div className="space-y-3">
              {reports.map(r => (
                <div key={r.id} className="card p-5 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="font-semibold text-white">
                      {r.period_type === 'weekly' ? 'Weekly' : 'Monthly'} summary · {r.period_key}
                    </p>
                    <p className="text-[11px] text-white/40 mt-0.5">
                      Saved {r.created_at ? new Date(r.created_at).toLocaleString('en-IN') : '—'}
                      {r.payload?.expenses != null && ` · expenses ${fmt(r.payload.expenses)}`}
                      {r.payload?.net != null && ` · net ${fmt(r.payload.net)}`}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button onClick={() => openReport(r.id)} disabled={busy === `report-view-${r.id}`}
                      className="btn-secondary text-xs !px-4 !py-2">
                      {busy === `report-view-${r.id}` ? <Spinner size="sm" /> : 'View report'}
                    </button>
                    <button onClick={() => generateReport(r.period_type, true)} disabled={busy === `report-${r.period_type}`}
                      className="btn-ghost text-xs !px-3 !py-2">Regenerate</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'alerts' && (
        <div className="space-y-3">
          <h2 className="text-lg font-semibold text-white">Unresolved alerts</h2>
          {alerts.length === 0 ? (
            <div className="card p-10">
              <EmptyState icon={BellRing} title="Nothing unresolved"
                message="Detected alerts either do not exist or have already been resolved." />
            </div>
          ) : alerts.map(a => (
            <div key={a.id} className="card p-4 flex items-start gap-4">
              <div className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${
                a.priority === 'critical' ? 'bg-red-500/15' : a.priority === 'warning' ? 'bg-orange-500/15' : 'bg-accent-blue/15'
              }`}>
                <Bot className={`w-5 h-5 ${a.priority === 'critical' ? 'text-red-400' : a.priority === 'warning' ? 'text-orange-400' : 'text-accent-cyan'}`} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <h3 className="text-sm font-semibold text-white">{a.title}</h3>
                  <Badge kind={SEVERITY_BADGE[a.priority] || 'info'}>{a.priority}</Badge>
                  <span className="text-[10px] text-white/30 uppercase">{a.type.replace(/_/g, ' ')}</span>
                  <span className="text-[11px] text-white/30">{new Date(a.created_at).toLocaleString('en-IN')}</span>
                </div>
                <p className="text-sm text-white/65 leading-relaxed">{a.message}</p>
                {a.figures && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {Object.entries(a.figures).map(([k, v]) => (
                      <span key={k} className="text-[10px] rounded-full bg-white/5 px-2 py-0.5 text-white/60">
                        {k.replace(/_/g, ' ')}: {typeof v === 'number' ? fmt(v) : String(v).slice(0, 40)}
                      </span>
                    ))}
                  </div>
                )}
                {a.recommended_action && (
                  <p className="text-[11px] text-accent-cyan/90 mt-2">Recommended action: {a.recommended_action}</p>
                )}
              </div>
              <button onClick={() => resolveAlert(a.id)} className="btn-ghost text-xs flex-shrink-0 !px-3 !py-1.5">
                Resolve
              </button>
            </div>
          ))}
        </div>
      )}

      <RuleModal modal={ruleModal} catalog={catalog} goals={goals} close={() => setRuleModal(null)}
        onSaved={async (message) => { setRuleModal(null); setNotice(message); await loadAll() }}
        onSimulate={() => {}} />

      <ReportModal report={reportModal} close={() => setReportModal(null)} />

      <MethodologyNote title="How automation executes">
        Rules evaluate against your live financial context (tracked spending, savings rate, EMI burden,
        emergency coverage, forecast balance, goal pace, anomaly flags). Event rules fire immediately after
        relevant data changes (CSV import, sample load, profile save, goal changes); scheduled rules and
        weekly/monthly reports are evaluated by an in-process scheduler while the backend is running —
        nothing executes when the application is stopped. Every evaluation is persisted with a dedupe key,
        so the same event never executes twice. Actions only create alerts/recommendations: automation
        never transfers money or edits your goals without you.
      </MethodologyNote>
    </div>
  )
}

function Row({ label, value, tone }) {
  const color = tone === 'good' ? 'text-green-400' : tone === 'bad' ? 'text-red-400'
    : tone === 'warn' ? 'text-orange-400' : 'text-white'
  return (
    <div className="flex justify-between gap-4">
      <span className="text-white/50">{label}</span>
      <span className={`font-semibold ${color}`}>{value}</span>
    </div>
  )
}

function MiniStat({ label, value }) {
  return (
    <div className="rounded-lg bg-white/5 py-2">
      <p className="text-[10px] text-white/40 uppercase">{label}</p>
      <p className="text-sm font-semibold text-white">{value}</p>
    </div>
  )
}

function RuleModal({ modal, catalog, goals, close, onSaved, onSimulate }) {
  const [form, setForm] = useState({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [sim, setSim] = useState(null)

  useEffect(() => {
    if (!modal) return
    const r = modal.rule || {}
      setForm({
      name: r.name || '',
      description: r.description || '',
      trigger_type: r.trigger_type || 'scheduled',
      event_type: r.event_type || 'transaction_imported',
      schedule: r.schedule || 'weekly',
      condition_type: r.condition_type || 'monthly_spending_over',
      threshold: r.threshold != null ? String(r.threshold) : '',
      goal_id: r.goal_id != null ? String(r.goal_id) : '',
      action_type: r.action_type || 'generate_alert',
      status: r.status || 'active',
    })
    setError('')
    setSim(null)
  }, [modal])

  const conditionSpec = useMemo(
    () => catalog.conditions.find(c => c.code === form.condition_type) || {},
    [catalog, form.condition_type])
  const compatibleActions = useMemo(() => {
    // mirror backend pairing constraints
    const map = {
      monthly_spending_over: ['generate_alert', 'generate_recommendation'],
      savings_rate_below: ['generate_recommendation', 'generate_alert'],
      goal_behind_schedule: ['recalculate_goal_contribution', 'generate_alert'],
      unusual_transaction_detected: ['flag_for_review', 'generate_alert'],
      predicted_balance_below: ['warn_cash_shortage', 'generate_alert'],
      emi_burden_over: ['generate_alert', 'generate_recommendation'],
      emergency_coverage_below: ['generate_recommendation', 'generate_alert'],
      expense_increase_over: ['generate_alert', 'generate_recommendation'],
    }
    return map[form.condition_type] || catalog.actions.map(a => a.code)
  }, [catalog, form.condition_type])

  if (!modal) return null

  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  const submit = async (e) => {
    e.preventDefault(); setError(''); setBusy(true)
    try {
      const payload = {
        name: form.name.trim(),
        description: form.description.trim() || null,
        trigger_type: form.trigger_type,
        event_type: form.trigger_type === 'event' ? form.event_type : null,
        schedule: form.trigger_type === 'scheduled' ? form.schedule : null,
        condition_type: form.condition_type,
        threshold: conditionSpec.needs_threshold && form.threshold !== '' ? Number(form.threshold) : null,
        goal_id: form.goal_id ? Number(form.goal_id) : null,
        action_type: form.action_type,
      }
      if (modal.mode === 'create') {
        await automationAPI.createRule(payload)
        onSaved(`Rule “${payload.name}” created and active.`)
      } else {
        await automationAPI.updateRule(modal.rule.id, {
          name: payload.name, description: payload.description,
          threshold: payload.threshold, schedule: payload.schedule,
          event_type: payload.event_type, goal_id: payload.goal_id,
        })
        onSaved(`Rule “${payload.name}” updated.`)
      }
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <Modal open onClose={close}
      title={modal.mode === 'create' ? 'Create automation rule' : `Edit rule — ${modal.rule.name}`}
      footer={
        <>
          <button onClick={async () => {
            setError(''); setSim(null); setBusy(true)
            try {
              setSim(await automationAPI.simulateRule({
                condition_type: form.condition_type,
                action_type: form.action_type,
                threshold: conditionSpec.needs_threshold && form.threshold !== '' ? Number(form.threshold) : null,
                goal_id: form.goal_id ? Number(form.goal_id) : null,
              }))
            } catch (err) { setError(err.message) } finally { setBusy(false) }
          }} disabled={busy} className="btn-secondary text-sm !px-4 flex items-center gap-2">
            {busy ? <Spinner size="sm" /> : <Bot className="w-4 h-4" />} Test configuration
          </button>
          <button onClick={close} className="btn-secondary text-sm !px-4">Cancel</button>
          <button onClick={submit} disabled={busy} className="btn-primary text-sm !px-4 flex items-center gap-2">
            {busy ? <Spinner size="sm" /> : null} {modal.mode === 'create' ? 'Create rule' : 'Save changes'}
          </button>
        </>
      }>
      <form onSubmit={submit} className="space-y-4">
        <AlertBanner type="error" message={error} onDismiss={() => setError('')} />
        {sim && (
          <div className="rounded-xl bg-white/5 p-3 text-xs space-y-1">
            <div className="flex items-center gap-2">
              <Badge kind={sim.would_execute ? 'ok' : 'medium'}>
                {sim.would_execute ? 'Would trigger now' : 'Would not trigger now'}
              </Badge>
              <span className="text-white/50">{sim.condition_label}</span>
            </div>
            <p className="text-white/60">Observed {String(sim.observed_value)} · threshold {String(sim.threshold)}</p>
            <p className="text-white/60">{sim.action_explanation}</p>
            <p className="text-white/35">{sim.note}</p>
          </div>
        )}
        <div>
          <label className="label">Rule name</label>
          <input className="input-field" value={form.name} onChange={e => set('name', e.target.value)} required />
        </div>
        <div>
          <label className="label">Description (optional)</label>
          <input className="input-field" value={form.description} onChange={e => set('description', e.target.value)} />
        </div>
        <div className="grid sm:grid-cols-2 gap-3">
          <div>
            <label className="label">Trigger</label>
            <select className="input-field" value={form.trigger_type} onChange={e => set('trigger_type', e.target.value)}>
              <option value="scheduled">Scheduled</option>
              <option value="event">Event-driven</option>
            </select>
          </div>
          {form.trigger_type === 'event' ? (
            <div>
              <label className="label">Event</label>
              <select className="input-field" value={form.event_type} onChange={e => set('event_type', e.target.value)}>
                {(catalog.events || ['transaction_imported', 'goal_updated', 'profile_updated', 'transactions_cleared'])
                  .map(ev => <option key={ev} value={ev}>{ev.replace(/_/g, ' ')}</option>)}
              </select>
            </div>
          ) : (
            <div>
              <label className="label">Schedule</label>
              <select className="input-field" value={form.schedule} onChange={e => set('schedule', e.target.value)}>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </div>
          )}
        </div>
        <div>
          <label className="label">IF — condition</label>
          <select className="input-field" value={form.condition_type} onChange={e => set('condition_type', e.target.value)}>
            {catalog.conditions.map(c => <option key={c.code} value={c.code}>{c.label}</option>)}
          </select>
        </div>
        {conditionSpec.needs_threshold && (
          <div>
            <label className="label">{conditionSpec.threshold_label || 'Threshold'}</label>
            <input type="number" step="any" className="input-field" value={form.threshold}
              onChange={e => set('threshold', e.target.value)} required />
          </div>
        )}
        {form.condition_type === 'goal_behind_schedule' && goals.length > 0 && (
          <div>
            <label className="label">Goal to watch (optional)</label>
            <select className="input-field" value={form.goal_id} onChange={e => set('goal_id', e.target.value)}>
              <option value="">Any goal behind schedule</option>
              {goals.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
            </select>
          </div>
        )}
        <div>
          <label className="label">THEN — action</label>
          <select className="input-field" value={form.action_type} onChange={e => set('action_type', e.target.value)}>
            {(catalog.actions || []).filter(a => compatibleActions.includes(a.code))
              .map(a => <option key={a.code} value={a.code}>{a.label}</option>)}
          </select>
          <p className="text-[11px] text-white/40 mt-1">
            Actions create alerts or recommendations only — automation never moves money or edits goals.
          </p>
        </div>
      </form>
    </Modal>
  )
}

function ReportModal({ report, close }) {
  if (!report) return null
  const p = report.payload || {}
  const changes = p.changes_vs_previous_period
  return (
    <Modal open onClose={close} title={`${report.period_type === 'weekly' ? 'Weekly' : 'Monthly'} report · ${report.period_key}`}
      footer={<button onClick={close} className="btn-primary text-sm !px-4">Close</button>}>
      <div className="space-y-4 text-sm">
        <div className="grid grid-cols-3 gap-3">
          <MiniStat label="Income" value={fmt(p.income)} />
          <MiniStat label="Expenses" value={fmt(p.expenses)} />
          <MiniStat label="Net" value={fmt(p.net)} />
        </div>
        <div className="rounded-xl bg-white/5 p-3 space-y-1.5">
          <p className="text-xs text-white/50">Savings progress</p>
          <Row label="Contributions in period" value={fmt(p.savings_progress?.contributions_in_period)} />
          <Row label="Monthly surplus" value={fmt(p.savings_progress?.monthly_surplus)} />
          <Row label="Goals tracked" value={String(p.savings_progress?.goals?.length || 0)} />
        </div>
        <div className="rounded-xl bg-white/5 p-3 space-y-1.5">
          <p className="text-xs text-white/50">Health & risk</p>
          <Row label="Health score" value={`${p.health?.score ?? '—'} (${p.health?.classification ?? ''})`} />
          <Row label="Risk classification" value={p.risk?.classification || '—'} />
          <Row label="Risk indicators" value={String(p.risk?.indicator_count ?? 0)} />
        </div>
        {(p.top_categories || []).length > 0 && (
          <div className="rounded-xl bg-white/5 p-3">
            <p className="text-xs text-white/50 mb-2">Category-wise spending</p>
            <div className="space-y-1">
              {p.top_categories.map(c => (
                <Row key={c.category} label={c.category.replace(/_/g, ' ')} value={fmt(c.total)} />
              ))}
            </div>
          </div>
        )}
        {changes ? (
          <div className="rounded-xl bg-accent-violet/10 border border-accent-violet/20 p-3 space-y-1.5">
            <p className="text-xs text-white/50">Changes vs {changes.previous_period}</p>
            <Row label="Income change" value={fmt(changes.income_change)} tone={changes.income_change >= 0 ? 'good' : 'bad'} />
            <Row label="Expense change" value={fmt(changes.expense_change)} tone={changes.expense_change <= 0 ? 'good' : 'bad'} />
            <Row label="Net change" value={fmt(changes.net_change)} tone={changes.net_change >= 0 ? 'good' : 'bad'} />
            {changes.health_score_change != null && (
              <Row label="Health score change" value={`${changes.health_score_change > 0 ? '+' : ''}${changes.health_score_change}`}
                tone={changes.health_score_change >= 0 ? 'good' : 'bad'} />
            )}
          </div>
        ) : (
          <p className="text-[11px] text-white/40">
            No previous {report.period_type} report stored yet — diffs appear from the second period onward.
          </p>
        )}
        {(p.recommendations || []).length > 0 && (
          <div className="rounded-xl bg-white/5 p-3">
            <p className="text-xs text-white/50 mb-2">Top recommendations</p>
            <ul className="space-y-1.5 text-xs text-white/70">
              {p.recommendations.map((r, i) => <li key={i}>• [{r.priority}] {r.title}</li>)}
            </ul>
          </div>
        )}
        <p className="text-[11px] text-white/40">Generated {p.generated_at ? new Date(p.generated_at).toLocaleString('en-IN') : '—'} from your stored data.</p>
      </div>
    </Modal>
  )
}
