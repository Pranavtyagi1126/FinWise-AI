import { AlertCircle, CheckCircle, Info, XCircle, X } from 'lucide-react'

export default function AlertBanner({ type = 'info', message, onDismiss }) {
  if (!message) return null

  const styles = {
    info: { bg: 'bg-blue-500/15 border-blue-500/30', icon: Info, text: 'text-blue-300' },
    success: { bg: 'bg-green-500/15 border-green-500/30', icon: CheckCircle, text: 'text-green-300' },
    error: { bg: 'bg-red-500/15 border-red-500/30', icon: XCircle, text: 'text-red-300' },
    warning: { bg: 'bg-yellow-500/15 border-yellow-500/30', icon: AlertCircle, text: 'text-yellow-300' },
  }

  const { bg, icon: Icon, text } = styles[type] || styles.info

  return (
    <div className={`flex items-start gap-3 p-4 rounded-xl border ${bg} ${text}`}>
      <Icon className="w-5 h-5 flex-shrink-0 mt-0.5" />
      <p className="text-sm flex-1">{message}</p>
      {onDismiss && (
        <button onClick={onDismiss} className="flex-shrink-0 hover:opacity-70">
          <X className="w-4 h-4" />
        </button>
      )}
    </div>
  )
}
