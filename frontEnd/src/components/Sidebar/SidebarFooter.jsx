import { Database, LogOut, ShieldCheck, UserRound } from 'lucide-react'
import { useAuthStore } from '../../store/authStore'

function SidebarFooter() {
  const { user, displayName, signOut, isAuthenticated } = useAuthStore()
  const email = user?.email
  const showSignedInUser = isAuthenticated && Boolean(user)

  return (
    <div className="border-t border-app-border px-5 py-4">
      <div className="rounded-xl border border-app-border bg-app-hover/70 p-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-app-text">
          <ShieldCheck size={14} className="text-app-accent" />
          ProjectX Workspace
        </div>
        {showSignedInUser ? (
          <div className="mt-3 rounded-lg border border-app-border bg-black/20 p-2">
            <div className="flex min-w-0 items-center gap-2 text-xs text-app-text">
              <UserRound size={14} className="shrink-0 text-app-accent" />
              <span className="truncate">{displayName || email || 'Signed in'}</span>
            </div>
            {email ? <p className="mt-1 truncate text-[11px] text-app-muted">{email}</p> : null}
            <button
              type="button"
              className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-app-border px-2 py-1 text-[11px] text-app-muted transition hover:border-app-accent/50 hover:text-app-text"
              onClick={signOut}
            >
              <LogOut size={12} />
              Logout
            </button>
          </div>
        ) : null}
        <div className="mt-2 flex items-center gap-2 text-xs text-app-muted">
          <Database size={14} />
          RAG + Memory enabled
        </div>
        <p className="mt-2 text-[11px] leading-relaxed text-app-muted">
          Storage: local-first workspace
        </p>
      </div>
    </div>
  )
}

export default SidebarFooter
