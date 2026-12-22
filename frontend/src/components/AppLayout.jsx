import { useEffect, useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import {
  TrendingUp, LogOut, LayoutDashboard, Calculator, Sparkles, GitBranch,
  ShieldAlert, LineChart, ListTree, BellRing, Target, ShieldCheck,
  FileBarChart, Settings, History, Bell, Menu, X, ChevronRight,
} from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { alertsAPI, insightsAPI } from '../services/api'

const NAV = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/copilot', label: 'AI Copilot', icon: Sparkles },
  { to: '/twin', label: 'Digital Twin', icon: GitBranch },
  { to: '/simulator', label: 'Purchase Simulator', icon: Calculator },
  { to: '/risk', label: 'Risk Intelligence', icon: ShieldAlert },
  { to: '/analytics', label: 'Financial Analytics', icon: LineChart },
  { to: '/transactions', label: 'Transactions', icon: ListTree },
  { to: '/automation', label: 'Automation', icon: BellRing },
  { to: '/goals', label: 'Savings Goals', icon: Target },
  { to: '/security', label: 'Security Center', icon: ShieldCheck },
  { to: '/reports', label: 'Reports', icon: FileBarChart },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export default function AppLayout({ children }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [unread, setUnread] = useState(0)
  const [bellOpen, setBellOpen] = useState(false)
  const [alerts, setAlerts] = useState([])

  useEffect(() => {
    let active = true
    insightsAPI.summary()
      .then(data => { if (active) setUnread(data.unread_alerts || 0) })
      .catch(() => { /* dashboard surfaces errors; the bell simply hides */ })
    return () => { active = false }
  }, [])

  const openBell = async () => {
    setBellOpen(v => !v)
    if (!bellOpen) {
      try {
        const list = await alertsAPI.list(true)
        setAlerts(list)
      } catch { setAlerts([]) }
    }
  }

  const handleLogout = () => {
    logout()
    navigate('/')
  }

  return (
    <div className="min-h-screen flex">
      {/* Sidebar */}
      <aside className={`fixed lg:static z-50 inset-y-0 left-0 w-64 bg-navy-950/95 lg:bg-transparent border-r border-white/10 flex flex-col transform transition-transform duration-200 ${mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}`}>
        <div className="h-16 flex items-center gap-2 px-5 border-b border-white/10">
          <div className="w-8 h-8 bg-gradient-to-br from-teal-400 to-accent-cyan rounded-lg flex items-center justify-center">
            <TrendingUp className="w-4 h-4 text-navy-950" />
          </div>
          <span className="font-bold text-white">FinWise <span className="text-accent-cyan">AI</span></span>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-0.5">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-gradient-to-r from-accent-blue/25 to-accent-cyan/10 text-accent-cyan border border-accent-cyan/20'
                    : 'text-white/55 hover:text-white hover:bg-white/5'
                }`
              }
            >
              <Icon className="w-4 h-4 flex-shrink-0" />
              <span className="truncate">{label}</span>
            </NavLink>
          ))}
          <NavLink
            to="/history"
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive ? 'bg-white/10 text-accent-cyan' : 'text-white/40 hover:text-white/70 hover:bg-white/5'
              }`
            }
          >
            <History className="w-4 h-4 flex-shrink-0" />
            Decision History
            <ChevronRight className="w-3 h-3 ml-auto opacity-40" />
          </NavLink>
        </nav>
        <div className="p-4 border-t border-white/10">
          <div className="text-xs text-white/40 truncate">{user?.email}</div>
          <button onClick={handleLogout} className="btn-ghost mt-2 flex items-center gap-1.5 text-white/60 hover:text-red-400 !px-2 !py-1.5">
            <LogOut className="w-4 h-4" /> Sign out
          </button>
        </div>
      </aside>

      {mobileOpen && <div className="fixed inset-0 bg-navy-950/70 z-40 lg:hidden" onClick={() => setMobileOpen(false)} />}

      {/* Main column */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 h-16 bg-navy-900/85 backdrop-blur border-b border-white/10 flex items-center gap-3 px-4 sm:px-6">
          <button className="lg:hidden text-white/70" onClick={() => setMobileOpen(true)}>
            <Menu className="w-6 h-6" />
          </button>
          <div className="hidden sm:flex items-center gap-2 text-white/40 text-sm">
            <span className="w-1.5 h-1.5 rounded-full bg-teal-400 animate-pulse" />
            Financial Decision Intelligence
          </div>
          <div className="ml-auto flex items-center gap-3">
            <div className="relative">
              <button onClick={openBell} className="relative text-white/70 hover:text-white p-2 rounded-lg hover:bg-white/10">
                <Bell className="w-5 h-5" />
                {unread > 0 && (
                  <span className="absolute -top-0.5 -right-0.5 bg-red-500 text-white text-[10px] font-bold rounded-full px-1.5 min-w-[16px]">
                    {unread > 9 ? '9+' : unread}
                  </span>
                )}
              </button>
              {bellOpen && (
                <div className="absolute right-0 mt-2 w-80 card p-3 animate-fade-up z-40">
                  <p className="text-sm font-semibold text-white mb-2">Unread alerts</p>
                  {alerts.length === 0 ? (
                    <p className="text-xs text-white/40 py-3">No unread alerts. Open Automation to refresh rules.</p>
                  ) : (
                    <div className="space-y-2 max-h-72 overflow-y-auto">
                      {alerts.map(a => (
                        <div key={a.id} className="rounded-lg bg-white/5 p-2.5">
                          <p className="text-xs font-semibold text-white">{a.title}</p>
                          <p className="text-[11px] text-white/50 mt-0.5 line-clamp-3">{a.message}</p>
                        </div>
                      ))}
                    </div>
                  )}
                  <button className="btn-ghost w-full mt-2 text-xs !py-1.5" onClick={() => navigate('/automation')}>
                    Open Automation Center
                  </button>
                </div>
              )}
            </div>
            <div className="hidden sm:block text-sm text-white/60">Hey, {user?.name?.split(' ')[0]}</div>
          </div>
        </header>
        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 sm:py-8">
          <div className="max-w-7xl mx-auto space-y-6">{children}</div>
        </main>
        <footer className="px-6 py-4 border-t border-white/10 text-center text-xs text-white/30">
          FinWise AI · Educational financial decision intelligence · not professional financial advice
        </footer>
      </div>

      {/* Mobile floating toggle */}
      {!mobileOpen && (
        <button className="lg:hidden fixed bottom-5 right-5 z-40 btn-primary !px-4 !py-2.5 flex items-center gap-2" onClick={() => setMobileOpen(true)}>
          <X className="w-4 h-4 rotate-45" /> Menu
        </button>
      )}
    </div>
  )
}
