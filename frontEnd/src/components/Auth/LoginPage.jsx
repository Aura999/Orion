import { LogIn, ShieldCheck } from 'lucide-react'
import { BRAND } from '../../branding'
import { useAuthStore } from '../../store/authStore'

function LoginPage() {
  const { signInWithGoogle, loading, error, isConfigured } = useAuthStore()

  return (
    <div className="flex min-h-screen items-center justify-center bg-app-bg px-4 text-app-text">
      <div className="w-full max-w-md rounded-2xl border border-app-border bg-app-sidebar p-6 shadow-soft">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-app-accent/30 bg-app-accent/10 font-bold text-app-accent">
            {BRAND.logoText}
          </div>
          <div>
            <p className="font-display text-xl font-semibold">{BRAND.appName}</p>
            <p className="text-sm text-app-muted">{BRAND.tagline}</p>
          </div>
        </div>

        <div className="rounded-xl border border-app-border bg-black/20 p-4">
          <div className="mb-4 flex items-start gap-3">
            <ShieldCheck className="mt-0.5 text-app-accent" size={18} />
            <div>
              <p className="text-sm font-semibold">Sign in to your workspace</p>
              <p className="mt-1 text-sm leading-6 text-app-muted">
                Use Google OAuth through Supabase Auth to access ProjectX AI Studio.
              </p>
            </div>
          </div>

          {!isConfigured ? (
            <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-100">
              Supabase auth is enabled, but frontend auth environment variables are missing.
            </p>
          ) : (
            <button
              type="button"
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-app-accent/50 bg-app-accent/10 px-4 py-3 text-sm font-semibold text-app-text transition hover:border-app-accent hover:bg-app-accent/15 disabled:cursor-wait disabled:opacity-60"
              onClick={signInWithGoogle}
              disabled={loading}
            >
              <LogIn size={16} />
              Continue with Google
            </button>
          )}

          {error ? <p className="mt-3 text-sm text-red-300">{error}</p> : null}
        </div>

        <p className="mt-4 text-xs leading-5 text-app-muted">
          No custom OTP or backend email sending is used. The frontend receives only the Supabase anon key.
        </p>
      </div>
    </div>
  )
}

export default LoginPage
