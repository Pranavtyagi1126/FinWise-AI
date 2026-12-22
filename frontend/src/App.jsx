import { Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './contexts/AuthContext'
import AppLayout from './components/AppLayout'
import Spinner from './components/Spinner'

import LandingPage from './pages/LandingPage'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'
import DashboardPage from './pages/DashboardPage'
import CopilotPage from './pages/CopilotPage'
import TwinPage from './pages/TwinPage'
import SimulatorPage from './pages/SimulatorPage'
import RiskPage from './pages/RiskPage'
import AnalyticsPage from './pages/AnalyticsPage'
import TransactionsPage from './pages/TransactionsPage'
import AutomationPage from './pages/AutomationPage'
import GoalsPage from './pages/GoalsPage'
import SecurityPage from './pages/SecurityPage'
import ReportsPage from './pages/ReportsPage'
import SettingsPage from './pages/SettingsPage'
import HistoryPage from './pages/HistoryPage'

function ProtectedRoute({ children }) {
  const { user, initialized } = useAuth()
  if (!initialized) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Spinner size="lg" />
      </div>
    )
  }
  return user ? children : <Navigate to="/login" replace />
}

function PublicOnlyRoute({ children }) {
  const { user, initialized } = useAuth()
  if (!initialized) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Spinner size="lg" />
      </div>
    )
  }
  return user ? <Navigate to="/dashboard" replace /> : children
}

const PROTECTED_PAGES = [
  ['/dashboard', DashboardPage],
  ['/copilot', CopilotPage],
  ['/twin', TwinPage],
  ['/simulator', SimulatorPage],
  ['/risk', RiskPage],
  ['/analytics', AnalyticsPage],
  ['/transactions', TransactionsPage],
  ['/automation', AutomationPage],
  ['/goals', GoalsPage],
  ['/security', SecurityPage],
  ['/reports', ReportsPage],
  ['/settings', SettingsPage],
  ['/history', HistoryPage],
]

function AppRoutes() {
  return (
    <Routes>
      {/* Public */}
      <Route path="/" element={<PublicOnlyRoute><LandingPage /></PublicOnlyRoute>} />
      <Route path="/login" element={<PublicOnlyRoute><LoginPage /></PublicOnlyRoute>} />
      <Route path="/register" element={<PublicOnlyRoute><RegisterPage /></PublicOnlyRoute>} />

      {/* Legacy route kept working */}
      <Route path="/profile" element={<Navigate to="/settings" replace />} />

      {/* Protected */}
      {PROTECTED_PAGES.map(([path, Page]) => (
        <Route key={path} path={path} element={
          <ProtectedRoute>
            <AppLayout><Page /></AppLayout>
          </ProtectedRoute>
        } />
      ))}

      {/* Fallback */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <AppRoutes />
    </AuthProvider>
  )
}
