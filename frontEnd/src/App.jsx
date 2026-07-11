import { useEffect } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Home from './pages/Home.jsx'
import LoginPage from './components/Auth/LoginPage.jsx'
import { useAuthStore } from './store/authStore.js'

function App() {
  const { initializeAuth, loading, initialized, isAuthenticated } = useAuthStore()

  useEffect(() => {
    initializeAuth()
  }, [initializeAuth])

  if (!initialized || loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-app-bg text-sm text-app-muted">
        Loading ProjectX...
      </div>
    )
  }

  if (!isAuthenticated) {
    return <LoginPage />
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
