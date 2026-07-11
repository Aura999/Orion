import { motion } from 'framer-motion'
import { BRAND } from '../../branding'
import Card from '../UI/Card'

function EmptyState({ suggestions, onPromptSelect }) {
  return (
    <motion.div
      className="mx-auto flex max-w-4xl flex-col items-center justify-center gap-8 px-2 py-12 text-center sm:py-16"
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      <div className="flex flex-col items-center gap-4">
        <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-app-accent/30 bg-app-accent/10 text-lg font-bold text-app-accent shadow-soft">
          {BRAND.logoText}
        </div>
        <div>
          <p className="text-xs uppercase tracking-[0.34em] text-app-muted">{BRAND.appName}</p>
          <h2 className="mt-3 font-display text-3xl font-semibold text-app-text">
            What do you want to create today?
          </h2>
          <p className="mx-auto mt-3 max-w-2xl text-sm leading-relaxed text-app-muted">
            Generate research-backed blogs, analyze PDFs, remember your writing preferences, and export polished reports.
          </p>
        </div>
      </div>

      <div className="grid w-full gap-3 sm:grid-cols-2">
        {suggestions.map((suggestion) => (
          <Card key={suggestion}>
            <button
              type="button"
              onClick={() => onPromptSelect(suggestion)}
              className="flex h-full w-full flex-col gap-2 text-left text-sm leading-relaxed text-app-text"
            >
              <span className="text-xs uppercase tracking-[0.2em] text-app-muted">Prompt</span>
              <span>{suggestion}</span>
            </button>
          </Card>
        ))}
      </div>
    </motion.div>
  )
}

export default EmptyState
