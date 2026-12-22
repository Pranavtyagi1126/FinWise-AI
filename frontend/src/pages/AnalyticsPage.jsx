import { useEffect, useState } from 'react'
import { LineChart as LineChartIcon, Database, TrendingUp, Target } from 'lucide-react'
import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend,
  AreaChart, Area, BarChart, Bar,
} from 'recharts'
import { insightsAPI } from '../services/api'
import AlertBanner from '../components/AlertBanner'
import StatCard from '../components/StatCard'
import { fmt, Badge, CardSkeleton, EmptyState, PageHeader, MethodologyNote } from '../components/ui'

const chartTooltip = {
  contentStyle: { background: '#0f1729', border: '1px solid rgba(255,255,255,0.15)', borderRadius: 12, color: '#fff' },
}

export default function AnalyticsPage() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    insightsAPI.analytics()
      .then(setData)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="skeleton h-14 w-80" />
        <div className="grid sm:grid-cols-3 gap-5">{[0, 1, 2].map(i => <CardSkeleton key={i} />)}</div>
        <div className="card p-6 h-80"><div className="skeleton h-full w-full" /></div>
      </div>
    )
  }

  const hist = (data?.history || []).map(r => ({
    month: r.month.slice(2), income: r.income, expense: r.expense, net: r.net,
  }))
  const cf = (data?.cashflow_forecast || []).map(c => ({
    m: `+${c.month_offset}m`, income: c.forecast_income, expense: c.forecast_expense,
    net: c.forecast_net, savings: c.projected_savings,
  }))
  const ef = data?.emergency_fund || {}
  const goal = data?.goal_prediction
  const sufficient = data?.data_sufficiency

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Analytics"
        subtitle="Predictive baseline analytics: moving averages and clamped trends — honestly labelled"
        icon={LineChartIcon}
      />

      <AlertBanner type="error" message={error} onDismiss={() => setError('')} />

      <AlertBanner
        type={sufficient?.sufficient ? 'success' : 'warning'}
        message={sufficient?.message || ''} />

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <StatCard title="Months of history" value={sufficient?.months_of_history ?? 0} icon={Database} color="blue" />
        <StatCard title="Forecast horizon" value={`${cf.length} months`} icon={TrendingUp} color="teal"
          subtitle={data?.forecast_basis?.slice(0, 60) + '…'} />
        <StatCard title="Emergency fund target" value={fmt(ef.target_amount)}
          subtitle={`Gap: ${fmt(ef.funding_gap)}`} icon={Target} color="violet" />
        <StatCard title="Primary goal capacity"
          value={goal ? `${fmt(goal.forecast_monthly_capacity)}/mo` : '—'}
          subtitle={goal ? `“${goal.goal}”` : 'No active goal'} icon={Target} color="green" />
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-1">Historical income vs expenses</h2>
          <p className="text-xs text-white/40 mb-4">Monthly totals from your tracked transactions.</p>
          {hist.length ? (
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={hist}>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="month" stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <YAxis stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line type="monotone" dataKey="income" name="Income" stroke="#22d3ee" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="expense" name="Expenses" stroke="#f59e0b" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="net" name="Net" stroke="#8b5cf6" strokeWidth={2} strokeDasharray="5 4" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <EmptyState icon={Database} title="No historical months"
              message="Import transactions (or load the labelled sample data) to build history."
              action={{ label: 'Open Transactions', to: '/transactions' }} />
          )}
        </div>

        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-1">Cash-flow forecast</h2>
          <p className="text-xs text-white/40 mb-4">Projected income and expenses over the next six months.</p>
          {cf.length ? (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={cf}>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="m" stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <YAxis stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="income" name="Forecast income" fill="#22d3ee" radius={[4, 4, 0, 0]} />
                <Bar dataKey="expense" name="Forecast expenses" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <EmptyState icon={TrendingUp} title="Forecast unavailable" />
          )}
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="card p-6 lg:col-span-2">
          <h2 className="text-lg font-semibold text-white mb-1">Savings trajectory</h2>
          <p className="text-xs text-white/40 mb-4">Projected savings balance month by month.</p>
          {cf.length ? (
            <ResponsiveContainer width="100%" height={260}>
              <AreaChart data={cf}>
                <defs>
                  <linearGradient id="anGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#3b82f6" stopOpacity={0.55} />
                    <stop offset="100%" stopColor="#3b82f6" stopOpacity={0.04} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="m" stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <YAxis stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
                <Area type="monotone" dataKey="savings" name="Projected savings" stroke="#3b82f6" fill="url(#anGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <EmptyState icon={TrendingUp} title="No projection" />
          )}
        </div>

        <div className="card p-6 space-y-4">
          <h2 className="text-lg font-semibold text-white">Goal completion prediction</h2>
          {goal ? (
            <>
              <p className="text-sm text-white/70">Goal: <span className="text-white font-semibold">{goal.goal}</span></p>
              <p className="text-sm text-white/70">
                Forecast monthly capacity: <span className="text-accent-cyan font-semibold">{fmt(goal.forecast_monthly_capacity)}</span>
              </p>
              <p className="text-sm text-white/70">
                Predicted completion: <span className="text-white font-semibold">
                  {goal.predicted_months_to_complete == null ? 'not reachable at this pace'
                    : `${goal.predicted_months_to_complete.toFixed(1)} months`}
                </span>
              </p>
              <p className="text-[11px] text-white/40 leading-relaxed">{goal.note}</p>
            </>
          ) : (
            <EmptyState icon={Target} title="No goal prediction"
              message="Create an active savings goal to see its predicted completion." />
          )}

          <h3 className="text-sm font-semibold text-white pt-2 border-t border-white/10">Emergency fund planning</h3>
          <ul className="text-xs text-white/60 space-y-1">
            <li>Target (6× essentials): {fmt(ef.target_amount)}</li>
            <li>Current fund: {fmt(ef.current_amount)}</li>
            <li>Funding gap: {fmt(ef.funding_gap)}</li>
            <li>Required contribution: {fmt(ef.required_monthly_contribution)}/mo over 12 months</li>
            <li>
              Months to target:{' '}
              {ef.estimated_months_to_target == null ? 'needs a positive surplus'
                : ef.estimated_months_to_target === 0 ? 'fully funded' : ef.estimated_months_to_target.toFixed(1)}
            </li>
          </ul>
          <p className="text-[11px] text-white/40">{ef.explanation}</p>
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <MethodologyNote title="Forecasting method">
          {data?.methodology}
        </MethodologyNote>
        <div className="card p-6">
          <h3 className="text-sm font-semibold text-white mb-3">Assumptions</h3>
          <ul className="text-xs text-white/60 space-y-1.5 list-disc pl-4">
            {(data?.assumptions || []).map((a, i) => <li key={i}>{a}</li>)}
          </ul>
          <div className="mt-4">
            <Badge kind={sufficient?.sufficient ? 'ok' : 'warning'}>
              Forecast basis: {sufficient?.sufficient ? 'statistical (history-driven)' : 'profile assumption (flat)'}
            </Badge>
          </div>
          <p className="text-[11px] text-white/40 mt-3">{data?.forecast_basis}</p>
        </div>
      </div>
    </div>
  )
}
