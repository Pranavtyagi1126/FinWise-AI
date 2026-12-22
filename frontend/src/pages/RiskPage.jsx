import { useEffect, useState } from 'react'
import { ShieldAlert, Activity, ListChecks, Lightbulb } from 'lucide-react'
import { insightsAPI } from '../services/api'
import AlertBanner from '../components/AlertBanner'
import HealthOrb from '../components/HealthOrb'
import Spinner from '../components/Spinner'
import {
  fmt, Badge, CardSkeleton, EmptyState, ProgressBar, PageHeader, RiskBadge, MethodologyNote,
} from '../components/ui'

export default function RiskPage() {
  const [health, setHealth] = useState(null)
  const [risk, setRisk] = useState(null)
  const [recs, setRecs] = useState([])
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([
      insightsAPI.healthScore(), insightsAPI.risk(),
      insightsAPI.recommendations().catch(() => []),
      insightsAPI.healthHistory().catch(() => []),
    ])
      .then(([h, r, recs, hist]) => {
        setHealth(h); setRisk(r); setRecs(recs || []); setHistory(hist || [])
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="skeleton h-14 w-80" />
        <div className="grid lg:grid-cols-3 gap-6">
          {[0, 1, 2].map(i => <CardSkeleton key={i} />)}
        </div>
      </div>
    )
  }

  const detected = (risk?.indicators || []).filter(i => i.status !== 'ok')

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Risk Intelligence"
        subtitle="Explainable, threshold-based risk assessment — every finding states why it fired"
        icon={ShieldAlert}
      />

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="card p-6 flex flex-col items-center">
          <h2 className="text-lg font-semibold text-white mb-4 self-start">Health Score</h2>
          {health?.score == null ? (
            <EmptyState icon={Activity} title="Profile required"
              message="Set up your profile to compute a score." />
          ) : (
            <>
              <HealthOrb score={health.score} classification={health.classification} />
              <div className="w-full mt-5 space-y-3">
                {health.factors.map(f => (
                  <div key={f.code}>
                    <div className="flex justify-between text-xs mb-1">
                      <span className="text-white/70">{f.name}</span>
                      <span className="text-white/40">{f.points}/{f.weight}</span>
                    </div>
                    <ProgressBar pct={(f.points / f.weight) * 100}
                      tone={f.status === 'good' ? 'green' : f.status === 'fair' ? 'teal' : 'orange'} />
                    <p className="text-[11px] text-white/40 mt-1">{f.measured}</p>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>

        <div className="card p-6 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <h2 className="text-lg font-semibold text-white">Risk indicators</h2>
            <div className="flex items-center gap-2">
              <span className="text-xs text-white/50">Overall classification</span>
              <RiskBadge risk={risk?.classification} />
            </div>
          </div>

          {detected.length === 0 ? (
            <EmptyState icon={ListChecks} title="No threshold breaches detected"
              message="All monitored rules — cash flow, expense ratio, EMI burden, emergency coverage, buffer and savings rate — are currently inside healthy limits." />
          ) : (
            <div className="space-y-4">
              {detected.map(ind => (
                <div key={ind.code} className="rounded-xl bg-white/5 border border-white/10 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                    <h3 className="font-semibold text-white text-sm">{ind.title}</h3>
                    <Badge kind={ind.severity === 'critical' ? 'critical' : ind.severity === 'high' ? 'warning' : 'medium'}>
                      {ind.severity} priority
                    </Badge>
                  </div>
                  <p className="text-sm text-white/70 leading-relaxed">{ind.reason}</p>
                  {ind.estimated_impact && (
                    <p className="text-xs text-orange-300/90 mt-2">Estimated impact: {ind.estimated_impact}</p>
                  )}
                  {ind.recommended_action && (
                    <p className="text-xs text-accent-cyan/90 mt-1.5">Corrective action: {ind.recommended_action}</p>
                  )}
                </div>
              ))}
            </div>
          )}

          <MethodologyNote title="Risk engine methodology">
            {risk?.methodology}
          </MethodologyNote>
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card p-6">
          <div className="flex items-center gap-2 mb-4">
            <Lightbulb className="w-5 h-5 text-accent-violet" />
            <h2 className="text-lg font-semibold text-white">Personalised strategy</h2>
          </div>
          {recs.length === 0 ? (
            <EmptyState icon={Lightbulb} title="No recommendations"
              message="Nothing urgent is detected for your current profile." />
          ) : (
            <div className="space-y-4">
              {recs.map((r, i) => (
                <div key={i} className="rounded-xl bg-white/5 p-4">
                  <div className="flex items-start justify-between gap-3 mb-2">
                    <h3 className="font-semibold text-white text-sm leading-snug">{r.title}</h3>
                    <Badge kind={r.priority === 'critical' ? 'critical' : r.priority === 'high' ? 'warning' : 'info'}>
                      {r.priority}
                    </Badge>
                  </div>
                  <p className="text-sm text-white/70">{r.reason}</p>
                  <div className="grid sm:grid-cols-2 gap-3 mt-3 text-xs">
                    <div>
                      <p className="text-white/40 uppercase tracking-wide text-[10px] mb-1">Supporting data</p>
                      <ul className="space-y-0.5 text-white/60">
                        {r.supporting_data.map((d, j) => <li key={j}>• {d}</li>)}
                      </ul>
                    </div>
                    <div className="space-y-2">
                      <div>
                        <p className="text-white/40 uppercase tracking-wide text-[10px] mb-1">Estimated impact</p>
                        <p className="text-accent-cyan/90">{r.estimated_impact}</p>
                      </div>
                      <div>
                        <p className="text-white/40 uppercase tracking-wide text-[10px] mb-1">Next action</p>
                        <p className="text-white/70">{r.next_action}</p>
                      </div>
                    </div>
                  </div>
                  <details className="mt-2">
                    <summary className="text-[11px] text-white/40 cursor-pointer hover:text-white/60">
                      Assumptions & expected benefit
                    </summary>
                    <p className="text-[11px] text-white/50 mt-1">Benefit: {r.expected_benefit}</p>
                    <ul className="text-[11px] text-white/40 mt-1 list-disc pl-4">
                      {r.assumptions.map((a, j) => <li key={j}>{a}</li>)}
                    </ul>
                  </details>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-4">Health score history</h2>
          {history.length === 0 ? (
            <EmptyState icon={Activity} title="No snapshots yet"
              message="A snapshot is stored whenever your score is recomputed, enabling change tracking over time." />
          ) : (
            <div className="space-y-3">
              {history.slice().reverse().map(h => (
                <div key={h.id} className="flex items-center justify-between rounded-xl bg-white/5 px-4 py-2.5">
                  <div>
                    <p className="text-sm font-semibold text-white">{h.score}/100 · {h.classification}</p>
                    <p className="text-[11px] text-white/40">{new Date(h.created_at).toLocaleString('en-IN')}</p>
                  </div>
                  <ProgressBar pct={h.score} tone={h.score >= 65 ? 'green' : h.score >= 50 ? 'teal' : 'orange'} />
                </div>
              ))}
              <p className="text-[11px] text-white/40">
                Older snapshots at the bottom. Score changes feed the health-change alerts in the Automation Center.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
