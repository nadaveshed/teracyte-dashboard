import { AuthProvider } from './hooks/AuthProvider'
import { useAuth } from './hooks/useAuth'
import { DashboardPage } from './pages/DashboardPage'
import { LoginPage } from './pages/LoginPage'
import './App.css'

function AppContent() {
  const { isAuthenticated, isInitializing } = useAuth()

  if (isInitializing) {
    return <div className="auth-loading">Restoring session…</div>
  }

  return (
    <>
      <div className="mobile-blocker">
        <div>
          <h1>Desktop Only</h1>
          <p>This dashboard requires a viewport width of at least 1024px.</p>
        </div>
      </div>
      {isAuthenticated ? <DashboardPage /> : <LoginPage />}
    </>
  )
}

function App() {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  )
}

export default App
