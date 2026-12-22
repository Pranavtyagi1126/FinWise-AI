import { Link } from 'react-router-dom'

export function fmt(n) {
  return `₹${Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function fmtDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function Badge({ kind = 'info', children }) {
  return <span className={`badge badge-${kind}`}>{children}</span>
}

export function RiskBadge({ risk }) {
  const label = String(risk || '—').replace('_', ' ').replace(/\b\w/g, c => c.toUpperCase())
  return <Badge kind={risk || 'info'}>{label}</Badge>
}

export function Skeleton({ className = 'h-4 w-full' }) {
  return <div className={`skeleton ${className}`} />
}

export function CardSkeleton() {
  return (
    <div className="card p-5 space-y-3">
      <Skeleton className="h-3 w-24" />
      <Skeleton className="h-7 w-36" />
      <Skeleton className="h-3 w-20" />
    </div>
  )
}

export function EmptyState({ icon: Icon, title, message, action }) {
  return (
    <div className="text-center py-10">
      {Icon && <Icon className="w-10 h-10 text-white/20 mx-auto mb-3" />}
      <p className="text-white/70 font-medium">{title}</p>
      {message && <p className="text-white/40 text-sm mt-1 max-w-md mx-auto">{message}</p>}
      {action && (
        <Link to={action.to} className="btn-secondary inline-block mt-4 text-sm px-4 py-2">
          {action.label}
        </Link>
      )}
    </div>
  )
}

export function ProgressBar({ pct, tone = 'teal' }) {
  const tones = {
    teal: 'from-teal-500 to-accent-cyan',
    blue: 'from-accent-blue to-accent-cyan',
    violet: 'from-accent-violet to-accent-blue',
    green: 'from-green-500 to-teal-400',
    orange: 'from-orange-500 to-yellow-400',
    red: 'from-red-500 to-orange-500',
  }
  return (
    <div className="h-2 bg-white/10 rounded-full overflow-hidden">
      <div
        className={`h-full bg-gradient-to-r ${tones[tone] || tones.teal} rounded-full transition-all duration-500`}
        style={{ width: `${Math.max(0, Math.min(100, pct))}%` }}
      />
    </div>
  )
}

export function PageHeader({ title, subtitle, icon: Icon, actions }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 animate-fade-up">
      <div className="flex items-start gap-3">
        {Icon && (
          <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-accent-blue/30 to-accent-violet/30 border border-white/10 flex items-center justify-center flex-shrink-0">
            <Icon className="w-5 h-5 text-accent-cyan" />
          </div>
        )}
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-white">{title}</h1>
          {subtitle && <p className="text-white/50 text-sm mt-1">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap gap-3">{actions}</div>}
    </div>
  )
}

export function Modal({ open, onClose, title, children, footer }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-navy-950/80 backdrop-blur-sm" onClick={onClose} />
      <div className="relative card w-full max-w-lg p-6 animate-fade-up">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold text-white">{title}</h3>
          <button onClick={onClose} className="text-white/50 hover:text-white text-xl leading-none">×</button>
        </div>
        <div className="space-y-4">{children}</div>
        {footer && <div className="mt-6 flex justify-end gap-3">{footer}</div>}
      </div>
    </div>
  )
}

export function InfoRow({ label, value, tone }) {
  const color = tone === 'good' ? 'text-green-400' : tone === 'bad' ? 'text-red-400'
    : tone === 'warn' ? 'text-orange-400' : 'text-white'
  return (
    <div className="flex justify-between items-center gap-4">
      <span className="text-xs text-white/50">{label}</span>
      <span className={`text-sm font-semibold ${color}`}>{value}</span>
    </div>
  )
}

export function MethodologyNote({ children, title = 'How this is calculated' }) {
  return (
    <details className="card p-4 text-sm">
      <summary className="cursor-pointer text-white/70 font-medium">{title}</summary>
      <p className="text-white/50 mt-2 leading-relaxed">{children}</p>
    </details>
  )
}
