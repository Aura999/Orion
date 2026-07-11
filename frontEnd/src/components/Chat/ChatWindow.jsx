import { useEffect, useRef } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import MessageBubble from './MessageBubble'
import TypingIndicator from './TypingIndicator'
import EmptyState from './EmptyState'

function ChatWindow({ messages, isLoading, isStreaming, suggestions, onPromptSelect, onSourceClick, conversationId }) {
  const scrollRef = useRef(null)

  useEffect(() => {
    if (!scrollRef.current) return
    scrollRef.current.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: 'smooth'
    })
  }, [messages, isLoading])

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
      <div ref={scrollRef} className="flex-1 overflow-y-auto px-6 py-6">
        {messages.length === 0 ? (
          <EmptyState suggestions={suggestions} onPromptSelect={onPromptSelect} />
        ) : (
          <div className="flex flex-col gap-5">
            <AnimatePresence initial={false}>
              {messages.map((message) => (
                <motion.div
                  key={message.id}
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 6 }}
                  transition={{ duration: 0.2 }}
                >
                  <MessageBubble
                    message={{
                      ...message,
                      conversationId: message.backendConversationId || message.conversationId || conversationId
                    }}
                    onSourceClick={onSourceClick}
                  />
                </motion.div>
              ))}
            </AnimatePresence>
            {isLoading ? <TypingIndicator isStreaming={isStreaming} /> : null}
          </div>
        )}
      </div>
    </div>
  )
}

export default ChatWindow
