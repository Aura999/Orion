import { useEffect, useRef } from 'react'
import { Paperclip, SendHorizontal, Square } from 'lucide-react'
import { motion } from 'framer-motion'

function PromptComposer({ value, onChange, onSend, onStop, onUploadFiles, isLoading, isUploading }) {
  const textareaRef = useRef(null)
  const fileInputRef = useRef(null)

  useEffect(() => {
    if (!textareaRef.current) return
    textareaRef.current.style.height = '0px'
    textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`
  }, [value])

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      onSend()
    }
  }

  const handleFileChange = async (event) => {
    const files = event.target.files
    if (files?.length) {
      await onUploadFiles(files)
    }
    event.target.value = ''
  }

  return (
    <div className="border-t border-app-border bg-app-bg/90 px-4 py-4 backdrop-blur sm:px-6 sm:py-5">
      <div className="flex items-end gap-3 rounded-2xl border border-app-border bg-app-input px-3 py-3 shadow-panel transition focus-within:border-app-accent/60 sm:px-4">
        <button
          type="button"
          aria-label="Attach PDF"
          title="Attach PDF"
          onClick={() => fileInputRef.current?.click()}
          disabled={isUploading}
          className="mb-1 rounded-lg border border-app-border bg-app-hover p-2 text-app-muted transition hover:border-app-accent/50 hover:text-app-text disabled:cursor-wait disabled:opacity-60"
        >
          <Paperclip size={16} />
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept="application/pdf"
          multiple
          className="hidden"
          onChange={handleFileChange}
        />

        <textarea
          ref={textareaRef}
          rows={1}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask ProjectX to research, write, refine, or analyze a PDF..."
          className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent text-sm leading-relaxed text-app-text outline-none placeholder:text-app-muted"
        />

        {isLoading ? (
          <motion.button
            type="button"
            aria-label="Stop generation"
            onClick={onStop}
            className="mb-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-app-accent text-white transition"
            whileTap={{ scale: 0.95 }}
          >
            <Square size={15} fill="currentColor" />
          </motion.button>
        ) : (
          <motion.button
            type="button"
            aria-label="Send prompt"
            onClick={onSend}
            disabled={!value.trim() || isUploading}
            className="mb-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-app-accent text-white transition hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-60"
            whileTap={{ scale: 0.95 }}
          >
            <SendHorizontal size={18} />
          </motion.button>
        )}
      </div>
      <p className="mt-2 text-xs text-app-muted">
        {isUploading ? 'Uploading and indexing PDF for source-grounded answers...' : 'Press Enter to send, Shift + Enter for a new line'}
      </p>
    </div>
  )
}

export default PromptComposer
