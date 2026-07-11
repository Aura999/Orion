import { Newspaper, Plus, X } from 'lucide-react'
import ChatList from './ChatList'
import SidebarFooter from './SidebarFooter'
import { BRAND } from '../../branding'

function Sidebar({
  chats,
  activeChatId,
  activeView = 'chat',
  onNewChat,
  onSelectChat,
  onOpenPublishing,
  onClose,
  showClose = false
}) {
  return (
    <aside className="flex h-full w-[280px] flex-col border-r border-app-border bg-app-sidebar">
      <div className="flex items-center justify-between gap-3 border-b border-app-border px-5 py-4">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-app-accent/30 bg-app-accent/10 text-sm font-bold text-app-accent">
            {BRAND.logoText}
          </div>
          <div className="min-w-0">
            <p className="text-[11px] uppercase tracking-[0.24em] text-app-muted">Local Workspace</p>
            <p className="truncate font-display text-base font-semibold text-app-text">{BRAND.appName}</p>
            <p className="truncate text-xs text-app-muted">{BRAND.tagline}</p>
          </div>
        </div>
        {showClose ? (
          <button
            type="button"
            aria-label="Close sidebar"
            className="rounded-lg border border-app-border bg-app-hover p-2 text-app-muted transition hover:text-app-text"
            onClick={onClose}
          >
            <X size={16} />
          </button>
        ) : null}
      </div>

      <div className="px-5 pt-4">
        <button
          type="button"
          onClick={onNewChat}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-app-accent/40 bg-app-accent/10 py-2.5 text-sm font-semibold text-app-text transition hover:border-app-accent/70 hover:bg-app-accent/15"
        >
          <Plus size={16} />
          New Chat
        </button>
      </div>

      <div className="flex min-h-0 flex-1 flex-col px-4 pb-3 pt-5">
        <div className="mb-3 flex items-center justify-between px-2">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-app-muted">Recent Chats</p>
        </div>
        <ChatList chats={chats} activeChatId={activeChatId} onSelectChat={onSelectChat} />
        <div className="mt-5 border-t border-app-border pt-4">
          <button
            type="button"
            onClick={onOpenPublishing}
            className={`flex w-full items-center gap-2 rounded-xl border px-3 py-2.5 text-left text-sm transition ${
              activeView === 'publishing'
                ? 'border-app-accent/50 bg-app-accent/10 text-app-text shadow-soft'
                : 'border-transparent text-app-muted hover:border-app-border hover:bg-app-hover hover:text-app-text'
            }`}
          >
            <Newspaper size={16} />
            Publishing
          </button>
        </div>
      </div>

      <SidebarFooter />
    </aside>
  )
}

export default Sidebar
