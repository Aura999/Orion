import { motion } from 'framer-motion'

function ChatItem({ chat, isActive, onClick }) {
  return (
    <motion.button
      type="button"
      onClick={onClick}
      className={`group flex w-full flex-col gap-2 rounded-xl border px-3 py-2.5 text-left transition ${
        isActive
          ? 'border-app-accent/50 bg-app-accent/10 text-app-text shadow-soft'
          : 'border-transparent text-app-muted hover:border-app-border hover:bg-app-hover'
      }`}
      whileHover={{ y: -1 }}
      whileTap={{ scale: 0.98 }}
    >
      <div className="flex min-w-0 items-center justify-between gap-2">
        <span className="min-w-0 truncate text-sm font-semibold text-app-text">{chat.title}</span>
        <span className="shrink-0 text-[10px] text-app-muted">
          {new Date(chat.updatedAt).toLocaleDateString()}
        </span>
      </div>
      <p className="line-clamp-2 text-xs leading-relaxed text-app-muted">{chat.preview || 'No messages yet'}</p>
    </motion.button>
  )
}

export default ChatItem
