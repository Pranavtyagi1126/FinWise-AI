import { createContext, useContext, useState, useEffect } from 'react'
import { authAPI } from '../services/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const stored = localStorage.getItem('finwise_user')
      return stored ? JSON.parse(stored) : null
    } catch {
      return null
    }
  })
  const [loading, setLoading] = useState(false)
  const [initialized, setInitialized] = useState(false)

  // Validate token on mount
  useEffect(() => {
    const token = localStorage.getItem('finwise_token')
    if (token && !user) {
      authAPI.me()
        .then(u => setUser(u))
        .catch(() => {
          localStorage.removeItem('finwise_token')
          localStorage.removeItem('finwise_user')
        })
        .finally(() => setInitialized(true))
    } else {
      setInitialized(true)
    }
  }, [])

  const login = async (email, password) => {
    setLoading(true)
    try {
      const data = await authAPI.login(email, password)
      localStorage.setItem('finwise_token', data.access_token)
      localStorage.setItem('finwise_user', JSON.stringify(data.user))
      setUser(data.user)
      return data.user
    } finally {
      setLoading(false)
    }
  }

  const register = async (name, email, password) => {
    setLoading(true)
    try {
      const data = await authAPI.register(name, email, password)
      localStorage.setItem('finwise_token', data.access_token)
      localStorage.setItem('finwise_user', JSON.stringify(data.user))
      setUser(data.user)
      return data.user
    } finally {
      setLoading(false)
    }
  }

  const logout = () => {
    localStorage.removeItem('finwise_token')
    localStorage.removeItem('finwise_user')
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, loading, initialized, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
