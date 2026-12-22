import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ListTree, Upload, Search, Filter, FlaskConical, Trash2, AlertTriangle, Repeat2, Download,
} from 'lucide-react'
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid,
} from 'recharts'
import { transactionsAPI, reportsAPI } from '../services/api'
import AlertBanner from '../components/AlertBanner'
import Spinner from '../components/Spinner'
import StatCard from '../components/StatCard'
import { fmt, Badge, CardSkeleton, EmptyState, PageHeader, MethodologyNote } from '../components/ui'

const chartTooltip = {
  contentStyle: { background: '#0f1729', border: '1px solid rgba(255,255,255,0.15)', borderRadius: 12, color: '#fff' },
}

export default function TransactionsPage() {
  const [summary, setSummary] = useState(null)
  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [filters, setFilters] = useState({ search: '', month: '', txn_type: '', category: '', flag: '' })
  const fileRef = useRef(null)

  const months = useMemo(() => {
    const s = new Set((summary?.monthly || []).map(m => m.month))
    return Array.from(s).sort().reverse()
  }, [summary])
  const categories = useMemo(
    () => Array.from(new Set(rows.map(r => r.category))).sort(), [rows])

  const load = async () => {
    setLoading(true)
    try {
      const [sum, list] = await Promise.all([
        transactionsAPI.summary(),
        transactionsAPI.list({ ...filters, page, page_size: 50 }),
      ])
      setSummary(sum)
      setRows(list.items)
      setTotal(list.total)
    } catch (e) {
      setError(e.message)
    } finally { setLoading(false) }
  }

  useEffect(() => { load() }, [page])
  useEffect(() => { if (page === 1) load(); else setPage(1) }, [filters])

  const onUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setBusy('upload'); setError(''); setNotice('')
    try {
      const report = await transactionsAPI.upload(file)
      if (report.ok) {
        setNotice(report.message)
        load()
      } else {
        setError(report.error || 'Upload failed.')
      }
    } catch (err) { setError(err.message) }
    finally { setBusy(''); if (fileRef.current) fileRef.current.value = '' }
  }

  const loadSample = async () => {
    setBusy('sample'); setError(''); setNotice('')
    try {
      const r = await transactionsAPI.loadSample()
      if (r.ok) { setNotice(r.message); load() } else setError(r.message)
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const clearAll = async () => {
    if (!window.confirm('Delete ALL your tracked transactions? Sample data can be regenerated, but imported rows will be lost.')) return
    setBusy('clear')
    try { await transactionsAPI.clearAll(); setNotice('All transactions removed.'); load() }
    catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const cats = (summary?.categories || []).slice(0, 8).map(c => ({
    category: c.category.replace('_', ' '), total: c.total,
  }))

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transaction Intelligence"
        subtitle="CSV pipeline: validation → duplicate detection → categorisation → anomaly & recurring detection"
        icon={ListTree}
        actions={
          <>
            <a href={reportsAPI.exportUrl('transactions')} className="btn-secondary text-sm flex items-center gap-2">
              <Download className="w-4 h-4" /> Export CSV
            </a>
            <button onClick={() => fileRef.current?.click()} disabled={busy === 'upload'}
              className="btn-primary text-sm flex items-center gap-2">
              {busy === 'upload' ? <><Spinner size="sm" /> Processing…</> : <><Upload className="w-4 h-4" /> Import CSV</>}
            </button>
          </>
        }
      />
      <input ref={fileRef} type="file" accept=".csv" className="hidden" onChange={onUpload} />

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />
      <AlertBanner type="success" message={notice} onDismiss={() => setNotice('')} />

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <StatCard title="Transactions tracked" value={summary?.count ?? '—'} icon={ListTree} color="blue" />
        <StatCard title="Total income" value={fmt(summary?.totals?.income)} icon={Download} color="green" />
        <StatCard title="Total expenses" value={fmt(summary?.totals?.expense)} icon={Filter} color="orange" />
        <StatCard title="Anomalies / recurring"
          value={`${summary?.anomalies?.length ?? 0} / ${summary?.recurring_suggestions?.length ?? 0}`}
          subtitle="Flagged by explainable rules" icon={AlertTriangle} color="violet" />
      </div>

      {/* Filters */}
      <div className="card p-4">
        <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative">
            <Search className="absolute left-3 top-3.5 w-4 h-4 text-white/30" />
            <input className="input-field !pl-9" placeholder="Search descriptions…"
              value={filters.search}
              onChange={e => setFilters(f => ({ ...f, search: e.target.value }))} />
          </div>
          <select className="input-field" value={filters.month}
            onChange={e => setFilters(f => ({ ...f, month: e.target.value }))}>
            <option value="">All months</option>
            {months.map(m => <option key={m} value={m}>{m}</option>)}
          </select>
          <select className="input-field" value={filters.txn_type}
            onChange={e => setFilters(f => ({ ...f, txn_type: e.target.value }))}>
            <option value="">Income & expenses</option>
            <option value="income">Income only</option>
            <option value="expense">Expenses only</option>
          </select>
          <select className="input-field" value={filters.category}
            onChange={e => setFilters(f => ({ ...f, category: e.target.value }))}>
            <option value="">All categories</option>
            {categories.map(c => <option key={c} value={c}>{c}</option>)}
          </select>
          <select className="input-field" value={filters.flag}
            onChange={e => setFilters(f => ({ ...f, flag: e.target.value }))}>
            <option value="">No flag filter</option>
            <option value="anomaly">Anomalies only</option>
            <option value="recurring">Recurring only</option>
          </select>
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Table */}
        <div className="card p-6 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-white">Transaction history</h2>
            <Badge kind="info">{total} record{total === 1 ? '' : 's'}</Badge>
          </div>
          {loading ? (
            <div className="space-y-2">{[0, 1, 2, 3, 4].map(i => <div key={i} className="skeleton h-10" />)}</div>
          ) : rows.length === 0 ? (
            <EmptyState icon={ListTree} title="No transactions tracked yet"
              message="Import a bank/statement CSV, or load the clearly-labelled sample dataset to explore the intelligence pipeline."
              action={{ label: 'Go to landing setup', to: '/dashboard' }} />
          ) : (
            <>
              <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
                <table className="table-base">
                  <thead className="sticky top-0 bg-navy-800">
                    <tr>
                      <th>Date</th><th>Description</th><th>Category</th>
                      <th className="text-right">Amount</th><th>Flags</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map(t => (
                      <tr key={t.id}>
                        <td className="whitespace-nowrap text-white/50">{t.txn_date}</td>
                        <td className="max-w-[220px] truncate" title={t.description}>{t.description}</td>
                        <td><span className="text-xs capitalize text-white/60">{t.category.replace('_', ' ')}</span></td>
                        <td className={`text-right font-semibold ${t.txn_type === 'income' ? 'text-green-400' : 'text-orange-300'}`}>
                          {t.txn_type === 'income' ? '+' : '−'}{fmt(t.amount)}
                        </td>
                        <td>
                          <div className="flex gap-1">
                            {t.is_anomaly && (
                              <span title={t.anomaly_reason} className="badge badge-warning !px-1.5">
                                <AlertTriangle className="w-3 h-3" />
                              </span>
                            )}
                            {t.is_recurring && (
                              <span className="badge badge-info !px-1.5"><Repeat2 className="w-3 h-3" /></span>
                            )}
                            {t.source === 'sample' && <span className="badge badge-medium !px-1.5 text-[10px]">sample</span>}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex items-center justify-between mt-4">
                <button className="btn-ghost text-xs" disabled={page <= 1}
                  onClick={() => setPage(p => Math.max(1, p - 1))}>← Previous</button>
                <span className="text-xs text-white/40">Page {page}</span>
                <button className="btn-ghost text-xs" disabled={page * 50 >= total}
                  onClick={() => setPage(p => p + 1)}>Next →</button>
              </div>
            </>
          )}
        </div>

        {/* Right rail */}
        <div className="space-y-6">
          <div className="card p-6">
            <h2 className="text-lg font-semibold text-white mb-3">Category totals</h2>
            {cats.length ? (
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={cats} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.06)" horizontal={false} />
                  <XAxis type="number" stroke="rgba(255,255,255,0.4)" fontSize={10} tickFormatter={v => `${Math.round(v / 1000)}k`} />
                  <YAxis type="category" dataKey="category" stroke="rgba(255,255,255,0.4)" fontSize={10} width={86} />
                  <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
                  <Bar dataKey="total" name="Spent" fill="#8b5cf6" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : <p className="text-xs text-white/40">Categorised totals appear once transactions exist.</p>}
          </div>

          <div className="card p-6">
            <h2 className="text-lg font-semibold text-white mb-3">Detected anomalies</h2>
            {(summary?.anomalies || []).length === 0 ? (
              <p className="text-xs text-white/40">No unusual transactions flagged.</p>
            ) : (
              <div className="space-y-3 max-h-64 overflow-y-auto">
                {summary.anomalies.slice(0, 8).map(a => (
                  <div key={a.id} className="rounded-xl bg-orange-500/10 border border-orange-500/20 p-3">
                    <p className="text-xs font-semibold text-white">{a.description} — {fmt(a.amount)}</p>
                    <p className="text-[11px] text-white/55 mt-1 leading-relaxed">{a.anomaly_reason}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card p-6">
            <h2 className="text-lg font-semibold text-white mb-3">Recurring expenses detected</h2>
            {(summary?.recurring_suggestions || []).length === 0 ? (
              <p className="text-xs text-white/40">Recurring merchants appear when the same description charges you across multiple months.</p>
            ) : (
              <div className="space-y-2">
                {summary.recurring_suggestions.slice(0, 6).map((s, i) => (
                  <div key={i} className="flex items-center justify-between rounded-lg bg-white/5 px-3 py-2">
                    <div>
                      <p className="text-xs text-white">{s.name}</p>
                      <p className="text-[10px] text-white/40">{s.months_seen} months · {s.occurrences} charges</p>
                    </div>
                    <span className="text-xs font-semibold text-accent-cyan">{fmt(s.avg_amount)}/mo</span>
                  </div>
                ))}
                <p className="text-[11px] text-white/40 pt-1">
                  Track these in Settings → commitments so projections stay accurate.
                </p>
              </div>
            )}
          </div>

          <div className="card p-6 space-y-3">
            <h2 className="text-lg font-semibold text-white">Sample data & maintenance</h2>
            <p className="text-xs text-white/50 leading-relaxed">
              Load a deterministic, clearly-labelled sample statement (seven months, recurring payments and one
              deliberate outlier) to demonstrate every pipeline stage.
            </p>
            <div className="flex flex-wrap gap-3">
              <button onClick={loadSample} disabled={busy === 'sample'} className="btn-secondary text-xs !px-4 !py-2 flex items-center gap-2">
                {busy === 'sample' ? <Spinner size="sm" /> : <FlaskConical className="w-4 h-4" />} Load sample data
              </button>
              <button onClick={clearAll} disabled={busy === 'clear'} className="btn-ghost text-xs !px-4 !py-2 flex items-center gap-2 text-red-300/80 hover:text-red-300">
                {busy === 'clear' ? <Spinner size="sm" /> : <Trash2 className="w-4 h-4" />} Clear all transactions
              </button>
            </div>
          </div>
        </div>
      </div>

      <MethodologyNote title="Anomaly & recurring detection methodology">
        An expense is flagged as unusual only when it exceeds its category's historical average by more than
        two standard deviations (minimum four samples) or exceeds five times your overall median expense —
        the reason shown on each flag states the exact comparison. Recurring detection groups normalised
        merchant descriptions and marks groups charged in two or more distinct months with amounts within a
        15% band. Unusual does not mean fraudulent; no fraud claims are made.
      </MethodologyNote>
    </div>
  )
}
