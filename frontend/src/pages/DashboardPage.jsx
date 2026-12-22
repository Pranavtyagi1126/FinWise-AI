import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  LayoutDashboard, Wallet, TrendingUp, PiggyBank, CalendarClock, ShieldCheck,
  Sparkles, ArrowRight, ListTree, Target,
} from 'lucide-react'
import {
  ResponsiveContainer, AreaChart, Area, BarChart, Bar, XAxis, YAxis, Tooltip,
  CartesianGrid, Legend, LineChart, Line,
} from 'recharts'
import { useAuth } from '../contexts/AuthContext'
import { insightsAPI } from '../services/api'
import StatCard from '../components/StatCard'
import AlertBanner from '../components/AlertBanner'
import HealthOrb from '../components/HealthOrb'
import {
  fmt, Badge, CardSkeleton, EmptyState, ProgressBar, PageHeader,
  RiskBadge, MethodologyNote, InfoRow,
} from '../components/ui'

const chartTooltip = {
  contentStyle: { background: '#0f1729', border: '1px solid rgba(255,255,255,0.15)', borderRadius: 12, color: '#fff' },
  labelStyle: { color: 'rgba(255,255,255,0.6)' },
}

export default function DashboardPage() {
  const { user } = useAuth()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    insightsAPI.summary()
      .then(setData)
      .catch(e => setError(e.message || 'Failed to load dashboard data.'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="skeleton h-16 w-72" />
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {[0, 1, 2, 3].map(i => <CardSkeleton key={i} />)}
        </div>
        <div className="grid lg:grid-cols-3 gap-6">
          <div className="card p-6 h-72"><div className="skeleton h-full w-full" /></div>
          <div className="card p-6 h-72 lg:col-span-2"><div className="skeleton h-full w-full" /></div>
        </div>
      </div>
    )
  }

  if (error && !data) {
    return (
      <div className="space-y-6">
        <PageHeader title="Dashboard" icon={LayoutDashboard} subtitle="Your financial command center" />
        <AlertBanner type="error" message={error} onDismiss={() => setError('')} />
      </div>
    )
  }

  if (!data.profile_ready) {
    return (
      <div className="space-y-6">
        <PageHeader title="Dashboard" icon={LayoutDashboard} subtitle="Your financial command center" />
        <div className="card p-10 text-center bg-gradient-to-br from-accent-blue/10 to-navy-800">
          <Target className="w-12 h-12 text-accent-cyan mx-auto mb-4" />
          <h2 className="text-xl font-bold text-white mb-2">Set up your financial profile</h2>
          <p className="text-white/60 mb-6 max-w-lg mx-auto">
            Enter your income, expenses and commitments to unlock your Financial Health Score,
            the Digital Twin and every intelligence module.
          </p>
          <Link to="/settings" className="btn-primary inline-block">Set Up Profile</Link>
        </div>
      </div>
    )
  }

  const monthly = (data.analytics?.history || data.transaction_summary?.monthly || []).map(r => ({
    month: r.month.slice(2), income: r.income, expense: r.expense,
  }))
  const forecast = (data.analytics?.cashflow_forecast || []).map(c => ({
    m: `+${c.month_offset}m`, savings: c.projected_savings, net: c.forecast_net,
  }))
  const cats = Object.entries(data.transaction_summary?.top_categories || {}).map(([k, v]) => ({
    category: k.replace('_', ' '), amount: v,
  }))
  const ef = data.emergency_fund || {}
  const efPct = ef.target_amount > 0 ? (ef.current_amount / ef.target_amount) * 100 : 0
  const surplusTone = data.monthly_surplus < 0 ? 'red' : data.monthly_surplus < 5000 ? 'orange' : 'teal'

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Welcome back, ${user?.name?.split(' ')[0]}`}
        icon={LayoutDashboard}
        subtitle="Financial command center — every number below is computed from your stored data"
        actions={
          <>
            <Link to="/twin" className="btn-secondary text-sm">Open Digital Twin</Link>
            <Link to="/simulator" className="btn-primary text-sm">New Simulation</Link>
          </>
        }
      />

      <AlertBanner type={error ? 'error' : 'info'}
        message={error || (data.unread_alerts > 0
          ? `${data.unread_alerts} unread smart alert(s) — open the Automation Center.`
          : '')}
        onDismiss={() => setError('')} />

      {/* Stat row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 animate-fade-up">
        <StatCard title="Monthly Income" value={fmt(data.monthly_income)} icon={Wallet} color="blue" />
        <StatCard title="Monthly Expenses" value={fmt(data.monthly_expenses)}
          subtitle={`Commitments: ${fmt(data.total_commitments)}`} icon={Wallet} color="orange" />
        <StatCard title="Monthly Surplus" value={fmt(data.monthly_surplus)}
          subtitle={`Savings rate: ${data.savings_rate_pct}%`} icon={TrendingUp} color={surplusTone} />
        <StatCard title="Current Savings" value={fmt(data.current_savings)}
          subtitle={`Safety buffer target: ${fmt(data.goals && data.monthly_expenses ? data.monthly_expenses * 6 : 0)}`} icon={PiggyBank} color="green" />
      </div>

      {/* Health + obligations + emergency fund */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="card p-6 flex flex-col items-center justify-center">
          <h2 className="text-lg font-semibold text-white mb-3 self-start">Financial Health Score</h2>
          <HealthOrb score={data.health.score} classification={data.health.classification} />
          <div className="w-full mt-4 space-y-2">
            {data.health.factors?.map(f => (
              <div key={f.code}>
                <div className="flex justify-between text-xs mb-1">
                  <span className="text-white/60">{f.name}</span>
                  <span className="text-white/40">{f.points}/{f.weight}</span>
                </div>
                <ProgressBar pct={(f.points / f.weight) * 100}
                  tone={f.status === 'good' ? 'green' : f.status === 'fair' ? 'teal' : 'orange'} />
              </div>
            ))}
          </div>
          <Link to="/risk" className="btn-ghost mt-4 text-xs flex items-center gap-1">
            Full risk breakdown <ArrowRight className="w-3 h-3" />
          </Link>
        </div>

        <div className="card p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-white">Upcoming Obligations</h2>
            <Badge kind="info">{data.upcoming_obligations.length} recurring</Badge>
          </div>
          {data.upcoming_obligations.length === 0 ? (
            <EmptyState icon={CalendarClock} title="No commitments tracked"
              message="Add EMIs and subscriptions in Settings so projections cover your real obligations."
              action={{ label: 'Add commitments', to: '/settings' }} />
          ) : (
            <div className="space-y-2.5">
              {data.upcoming_obligations.map((o, i) => (
                <div key={i} className="flex items-center justify-between rounded-xl bg-white/5 px-3 py-2.5">
                  <div>
                    <p className="text-sm text-white font-medium">{o.name}</p>
                    <p className="text-[11px] text-white/40 capitalize">{o.category}</p>
                  </div>
                  <span className="text-sm font-semibold text-orange-300">{fmt(o.amount)}/mo</span>
                </div>
              ))}
            </div>
          )}
          <div className="mt-5 pt-4 border-t border-white/10 space-y-2">
            <InfoRow label="Risk classification" value="" tone="none" />
            <div className="flex justify-between items-center">
              <span className="text-xs text-white/50">Overall risk</span>
              <RiskBadge risk={data.risk.classification} />
            </div>
            <div className="flex justify-between items-center">
              <span className="text-xs text-white/50">Indicators detected</span>
              <span className={`text-sm font-semibold ${data.risk.indicator_count ? 'text-orange-300' : 'text-green-400'}`}>
                {data.risk.indicator_count}
              </span>
            </div>
          </div>
        </div>

        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-4">Emergency Fund</h2>
          <div className="space-y-2">
            <InfoRow label="6-month target" value={fmt(ef.target_amount)} />
            <InfoRow label="Current fund" value={fmt(ef.current_amount)} tone="good" />
            <InfoRow label="Funding gap" value={fmt(ef.funding_gap)} tone={ef.funding_gap > 0 ? 'warn' : 'good'} />
            <InfoRow label="Required contribution" value={`${fmt(ef.required_monthly_contribution)}/mo`} />
            <InfoRow label="Months to target"
              value={ef.estimated_months_to_target == null ? 'Needs positive surplus'
                : ef.estimated_months_to_target === 0 ? 'Fully funded'
                : `${ef.estimated_months_to_target.toFixed(1)} mo`} />
          </div>
          <div className="mt-4">
            <div className="flex justify-between text-xs text-white/50 mb-1.5">
              <span>Coverage progress</span>
              <span>{efPct.toFixed(0)}%</span>
            </div>
            <ProgressBar pct={efPct} tone={efPct >= 100 ? 'green' : 'blue'} />
          </div>
          <p className="text-[11px] text-white/40 mt-4 leading-relaxed">{ef.explanation}</p>
        </div>
      </div>

      {/* Charts */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="card p-6 lg:col-span-2">
          <h2 className="text-lg font-semibold text-white mb-1">Income vs Expenses (tracked months)</h2>
          <p className="text-xs text-white/40 mb-4">
            {monthly.length
              ? 'From your imported transactions.'
              : 'No transactions yet — import a statement CSV or load sample data to enable trends.'}
          </p>
          {monthly.length ? (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={monthly}>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="month" stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <YAxis stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="income" name="Income" fill="#22d3ee" radius={[4, 4, 0, 0]} />
                <Bar dataKey="expense" name="Expenses" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <EmptyState icon={ListTree} title="No transaction history yet"
              action={{ label: 'Open Transactions', to: '/transactions' }} />
          )}
        </div>

        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-1">Savings Forecast</h2>
          <p className="text-xs text-white/40 mb-4">Six-month projection from the analytics engine.</p>
          {forecast.length ? (
            <ResponsiveContainer width="100%" height={280}>
              <AreaChart data={forecast}>
                <defs>
                  <linearGradient id="savGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#8b5cf6" stopOpacity={0.6} />
                    <stop offset="100%" stopColor="#8b5cf6" stopOpacity={0.05} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="m" stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <YAxis stroke="rgba(255,255,255,0.4)" fontSize={11} />
                <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
                <Area type="monotone" dataKey="savings" name="Projected savings" stroke="#8b5cf6" fill="url(#savGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <EmptyState icon={TrendingUp} title="Forecast unavailable"
              message="Set a profile with income and expenses to generate the baseline projection." />
          )}
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-4">Category-wise Spending</h2>
          {cats.length ? (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={cats} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" horizontal={false} />
                <XAxis type="number" stroke="rgba(255,255,255,0.4)" fontSize={11} tickFormatter={v => `${Math.round(v / 1000)}k`} />
                <YAxis type="category" dataKey="category" stroke="rgba(255,255,255,0.4)" fontSize={11} width={90} />
                <Tooltip {...chartTooltip} formatter={v => fmt(v)} />
                <Bar dataKey="amount" name="Spent" fill="#3b82f6" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <EmptyState icon={ListTree} title="No categories yet"
              message="Categorised spending appears after transactions are imported."
              action={{ label: 'Import transactions', to: '/transactions' }} />
          )}
        </div>

        <div className="card p-6">
          <h2 className="text-lg font-semibold text-white mb-4">Goal Completion</h2>
          {data.goals.length === 0 ? (
            <EmptyState icon={Target} title="No savings goals"
              action={{ label: 'Create a goal', to: '/goals' }} />
          ) : (
            <div className="space-y-5">
              {data.goals.map(g => (
                <div key={g.id}>
                  <div className="flex justify-between items-center mb-1.5">
                    <span className="text-sm font-medium text-white">{g.name}</span>
                    <span className="text-xs text-white/50">{fmt(g.current_amount)} / {fmt(g.target_amount)}</span>
                  </div>
                  <ProgressBar pct={g.progress_pct} tone="violet" />
                  <p className="text-[11px] text-white/40 mt-1">
                    {g.progress_pct.toFixed(0)}% complete
                    {g.months_to_complete != null && ` · ~${g.months_to_complete.toFixed(1)} months to finish at current pace`}
                  </p>
                </div>
              ))}
            </div>
          )}
          <Link to="/goals" className="btn-ghost mt-4 text-xs flex items-center gap-1">
            Manage goals & contributions <ArrowRight className="w-3 h-3" />
          </Link>
        </div>

        <div className="card p-6">
          <div className="flex items-center gap-2 mb-4">
            <Sparkles className="w-5 h-5 text-accent-violet" />
            <h2 className="text-lg font-semibold text-white">Top Recommendations</h2>
          </div>
          {data.recommendations.length === 0 ? (
            <EmptyState icon={ShieldCheck} title="No recommendations"
              message="Nothing urgent detected — your profile sits inside healthy thresholds." />
          ) : (
            <div className="space-y-3">
              {data.recommendations.slice(0, 3).map((r, i) => (
                <div key={i} className="rounded-xl bg-white/5 p-3">
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <p className="text-sm font-semibold text-white leading-snug">{r.title}</p>
                    <Badge kind={r.priority === 'critical' || r.priority === 'high' ? 'critical' : r.priority === 'medium' ? 'warning' : 'info'}>
                      {r.priority}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-white/50 leading-relaxed">{r.estimated_impact}</p>
                </div>
              ))}
            </div>
          )}
          <Link to="/risk" className="btn-ghost mt-4 text-xs flex items-center gap-1">
            All recommendations <ArrowRight className="w-3 h-3" />
          </Link>
        </div>
      </div>

      <MethodologyNote title="Health Score methodology">
        {data.health.methodology}
      </MethodologyNote>
    </div>
  )
}
