/**
 * Financial Health Orb — lightweight CSS visualisation bound to the real
 * Financial Health Score (0–100). Colour and pulse intensity change with the
 * score. This is deliberately a CSS-only 2D implementation (with graceful
 * behaviour everywhere) to keep the bundle small and the app stable.
 */
export default function HealthOrb({ score = 0, classification = '—', size = 168 }) {
  const s = Math.max(0, Math.min(100, Number(score) || 0))
  let palette
  if (s >= 80) palette = { a: '#14b8a6', b: '#2dd4bf', glow: 'rgba(45,212,191,0.55)' }
  else if (s >= 65) palette = { a: '#22d3ee', b: '#3b82f6', glow: 'rgba(34,211,238,0.5)' }
  else if (s >= 50) palette = { a: '#3b82f6', b: '#8b5cf6', glow: 'rgba(59,130,246,0.5)' }
  else if (s >= 35) palette = { a: '#f59e0b', b: '#8b5cf6', glow: 'rgba(245,158,11,0.45)' }
  else palette = { a: '#ef4444', b: '#f59e0b', glow: 'rgba(239,68,68,0.5)' }

  const scale = size / 168
  return (
    <div className="flex flex-col items-center gap-3">
      <div className="orb-wrap" style={{ width: size, height: size, transform: `scale(${scale})`, transformOrigin: 'center' }}>
        <div className="orb-ring" />
        <div className="orb-pulse" style={{ '--orb-glow': palette.glow }} />
        <div className="orb-core" style={{ '--orb-a': palette.a, '--orb-b': palette.b, '--orb-glow': palette.glow }} />
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-4xl font-black text-white drop-shadow">{s}</span>
          <span className="text-[10px] uppercase tracking-widest text-white/60">Health Score</span>
        </div>
      </div>
      <p className="text-sm font-semibold" style={{ color: palette.b }}>{classification}</p>
    </div>
  )
}
