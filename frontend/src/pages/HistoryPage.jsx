import { useEffect, useState } from 'react'
import { Clock, ChevronDown, ChevronUp, Calendar, DollarSign } from 'lucide-react'
import { decisionsAPI } from '../services/api'
import Spinner from '../components/Spinner'
import AlertBanner from '../components/AlertBanner'

function fmt(n) {
  return `₹${Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  })
}

const DECISION_STYLES = {
  proceed: { label: 'Proceeded', cls: 'bg-green-500/20 text-green-400 border-green-500/30' },
  delay: { label: 'Delayed', cls: 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30' },
  modify: { label: 'Modified', cls: 'bg-blue-500/20 text-blue-400 border-blue-500/30' },
  skip: { label: 'Skipped', cls: 'bg-red-500/20 text-red-400 border-red-500/30' },
}

export default function HistoryPage() {
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [expanded, setExpanded] = useState(null)

  useEffect(() => {
    decisionsAPI.getHistory()
      .then(setHistory)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return <div className="flex items-center justify-center h-64"><Spinner size="lg" /></div>
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-white">Decision History</h1>
        <p className="text-white/50 mt-1">Review your past purchase decisions</p>
      </div>

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />

      {history.length === 0 ? (
        <div className="card p-16 text-center">
          <Clock className="w-12 h-12 text-white/20 mx-auto mb-4" />
          <h2 className="text-lg font-semibold text-white mb-2">No decisions yet</h2>
          <p className="text-white/40 text-sm">Run a simulation and record your decision to see it here.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {history.map((h) => {
            const isOpen = expanded === h.id
            const dStyle = DECISION_STYLES[h.final_decision] || { label: h.final_decision || 'Pending', cls: 'bg-white/10 text-white/50 border-white/20' }

            return (
              <div key={h.id} className="card overflow-hidden">
                {/* Header row */}
                <button
                  className="w-full text-left p-5 flex items-center gap-4 hover:bg-white/5 transition-colors"
                  onClick={() => setExpanded(isOpen ? null : h.id)}
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-3 mb-1">
                      <h3 className="font-semibold text-white">{h.item_name}</h3>
                      <span className={`text-xs font-semibold px-2.5 py-1 rounded-full border ${dStyle.cls}`}>
                        {dStyle.label}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-4 text-xs text-white/40">
                      <span className="flex items-center gap-1">
                        <DollarSign className="w-3 h-3" /> {fmt(h.purchase_amount)}
                      </span>
                      <span className="capitalize">{h.purchase_type}</span>
                      {h.emi_tenure && <span>{h.emi_tenure} months @ {h.interest_rate}%</span>}
                      <span className="flex items-center gap-1">
                        <Calendar className="w-3 h-3" /> {formatDate(h.created_at)}
                      </span>
                    </div>
                  </div>
                  {isOpen ? (
                    <ChevronUp className="w-5 h-5 text-white/30 flex-shrink-0" />
                  ) : (
                    <ChevronDown className="w-5 h-5 text-white/30 flex-shrink-0" />
                  )}
                </button>

                {/* Expanded details */}
                {isOpen && (
                  <div className="px-5 pb-5 border-t border-white/10 pt-4 space-y-4">
                    {h.ai_explanation && (
                      <div>
                        <p className="text-sm font-medium text-white/60 mb-2">Financial Analysis</p>
                        <div className="bg-navy-800 rounded-xl p-4">
                          {h.ai_explanation.split('\n').map((line, i) => (
                            <p key={i} className="text-sm text-white/70 leading-relaxed">
                              {line || <br />}
                            </p>
                          ))}
                        </div>
                      </div>
                    )}

                    {h.simulation_result && (() => {
                      try {
                        const scenarios = JSON.parse(h.simulation_result)
                        return (
                          <div>
                            <p className="text-sm font-medium text-white/60 mb-2">Scenario Summary</p>
                            <div className="overflow-x-auto">
                              <table className="w-full text-xs">
                                <thead>
                                  <tr className="text-white/40 border-b border-white/10">
                                    <th className="text-left py-2 pr-4">Scenario</th>
                                    <th className="text-right py-2 pr-4">Surplus/mo</th>
                                    <th className="text-right py-2 pr-4">EMI</th>
                                    <th className="text-right py-2">Risk</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {scenarios.map((s, i) => (
                                    <tr key={i} className="border-b border-white/5 text-white/70">
                                      <td className="py-1.5 pr-4">{s.name}</td>
                                      <td className={`text-right py-1.5 pr-4 ${s.monthly_surplus < 0 ? 'text-red-400' : 'text-green-400'}`}>
                                        {fmt(s.monthly_surplus)}
                                      </td>
                                      <td className="text-right py-1.5 pr-4">{s.monthly_emi > 0 ? fmt(s.monthly_emi) : '—'}</td>
                                      <td className={`text-right py-1.5 capitalize ${
                                        s.affordability_risk === 'low' ? 'text-green-400'
                                        : s.affordability_risk === 'medium' ? 'text-yellow-400'
                                        : s.affordability_risk === 'high' ? 'text-orange-400'
                                        : 'text-red-400'
                                      }`}>
                                        {s.affordability_risk?.replace('_', ' ')}
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        )
                      } catch {
                        return null
                      }
                    })()}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
