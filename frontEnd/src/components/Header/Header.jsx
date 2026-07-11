import { Menu } from 'lucide-react'
import { motion } from 'framer-motion'

function Header({ title, onMenuClick, isStreaming }) {
  return (
    <header className="flex items-center justify-between gap-4 border-b border-app-border bg-app-bg/85 px-4 py-3 backdrop-blur sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <motion.button
          type="button"
          aria-label="Open sidebar"
          className="rounded-lg border border-app-border bg-app-hover p-2 text-app-muted transition hover:text-app-text lg:hidden"
          onClick={onMenuClick}
          whileTap={{ scale: 0.96 }}
        >
          <Menu size={18} />
        </motion.button>
        <div className="min-w-0">
          <p className="text-[11px] uppercase tracking-[0.22em] text-app-muted">Conversation</p>
          <h1 className="truncate font-display text-base font-semibold text-app-text sm:text-lg">{title}</h1>
        </div>
      </div>

      <div className="hidden shrink-0 items-center gap-2 rounded-full border border-app-border bg-app-hover px-3 py-1.5 text-xs text-app-muted sm:flex">
        <span className={`h-2 w-2 rounded-full ${isStreaming ? 'animate-pulse bg-app-accent' : 'bg-emerald-400'}`} />
        {isStreaming ? 'Streaming' : 'Ready'}
      </div>
    </header>
  )
}

export default Header
