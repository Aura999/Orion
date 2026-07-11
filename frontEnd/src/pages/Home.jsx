import { useEffect, useMemo, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import Sidebar from '../components/Sidebar/Sidebar'
import Header from '../components/Header/Header'
import ChatWindow from '../components/Chat/ChatWindow'
import PromptComposer from '../components/Composer/PromptComposer'
import SourceDrawer from '../components/Chat/SourceDrawer'
import PublishingDashboard from '../components/Publishing/PublishingDashboard'
import { useChatStore } from '../store/chatStore'
import { useAuthStore } from '../store/authStore'
import { getDocumentChunk } from '../services/api'

const suggestionCards = [
  'Write a consulting-style blog about AI in healthcare',
  'Summarize an uploaded PDF with sources',
  "Create a research report on rural India's AI adoption",
  'Refine the previous answer into an executive brief'
]

function Home() {
  const {
    chats,
    activeChatId,
    messages,
    isLoading,
    isStreaming,
    isUploading,
    createChat,
    setActiveChat,
    sendMessage,
    stopGeneration,
    uploadFiles,
    loadRemoteConversations
  } = useChatStore()
  const { isAuthenticated } = useAuthStore()

  const [draft, setDraft] = useState('')
  const [activeView, setActiveView] = useState('chat')
  const [isSidebarOpen, setIsSidebarOpen] = useState(false)
  const [sourceDrawer, setSourceDrawer] = useState({
    isOpen: false,
    isLoading: false,
    source: null,
    error: ''
  })

  const activeTitle = useMemo(() => {
    const activeChat = chats.find((chat) => chat.id === activeChatId)
    if (activeView === 'publishing') return 'Publishing'
    return activeChat?.title || 'New Chat'
  }, [activeChatId, activeView, chats])

  useEffect(() => {
    if (isAuthenticated) {
      loadRemoteConversations()
    }
  }, [isAuthenticated, loadRemoteConversations])

  const handleSend = async () => {
    if (!draft.trim() || isLoading) return
    const nextDraft = draft
    setDraft('')
    await sendMessage(nextDraft)
  }

  const handleNewChat = () => {
    setActiveView('chat')
    createChat()
    setDraft('')
  }

  const handlePromptSelect = (prompt) => {
    setDraft(prompt)
  }

  const handleSourceClick = async (source) => {
    if (!source?.document_id || source.chunk_index === undefined || source.chunk_index === null) {
      return
    }
    setSourceDrawer({ isOpen: true, isLoading: true, source, error: '' })
    try {
      const detail = await getDocumentChunk(source.document_id, source.chunk_index)
      if (!detail?.success) {
        throw new Error(detail?.error || 'Could not load source text.')
      }
      setSourceDrawer({ isOpen: true, isLoading: false, source: detail, error: '' })
    } catch (error) {
      setSourceDrawer({
        isOpen: true,
        isLoading: false,
        source,
        error: error?.message || 'Could not load source text.'
      })
    }
  }

  return (
    <div className="flex h-full bg-transparent text-app-text">
      <div className="hidden lg:flex">
        <Sidebar
          chats={chats}
          activeChatId={activeChatId}
          activeView={activeView}
          onNewChat={handleNewChat}
          onSelectChat={(id) => {
            setActiveView('chat')
            setActiveChat(id)
          }}
          onOpenPublishing={() => setActiveView('publishing')}
        />
      </div>

      <AnimatePresence>
        {isSidebarOpen ? (
          <motion.div
            className="fixed inset-0 z-40 flex lg:hidden"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          >
            <motion.button
              type="button"
              aria-label="Close sidebar"
              className="absolute inset-0 bg-black/50"
              onClick={() => setIsSidebarOpen(false)}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
            />
            <motion.div
              className="relative z-10"
              initial={{ x: -320 }}
              animate={{ x: 0 }}
              exit={{ x: -320 }}
              transition={{ type: 'spring', stiffness: 260, damping: 28 }}
            >
              <Sidebar
                chats={chats}
                activeChatId={activeChatId}
                activeView={activeView}
                onNewChat={handleNewChat}
                onSelectChat={(id) => {
                  setActiveView('chat')
                  setActiveChat(id)
                  setIsSidebarOpen(false)
                }}
                onOpenPublishing={() => {
                  setActiveView('publishing')
                  setIsSidebarOpen(false)
                }}
                onClose={() => setIsSidebarOpen(false)}
                showClose
              />
            </motion.div>
          </motion.div>
        ) : null}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        <Header title={activeTitle} isStreaming={isStreaming} onMenuClick={() => setIsSidebarOpen(true)} />

        {activeView === 'publishing' ? (
          <PublishingDashboard />
        ) : (
          <>
            <ChatWindow
              messages={messages}
              isLoading={isLoading}
              isStreaming={isStreaming}
              conversationId={activeChatId}
              suggestions={suggestionCards}
              onPromptSelect={handlePromptSelect}
              onSourceClick={handleSourceClick}
            />

            <PromptComposer
              value={draft}
              onChange={setDraft}
              onSend={handleSend}
              onStop={stopGeneration}
              onUploadFiles={uploadFiles}
              isLoading={isLoading}
              isUploading={isUploading}
            />
          </>
        )}
      </div>

      {sourceDrawer.isOpen ? (
        <SourceDrawer
          source={sourceDrawer.source}
          isLoading={sourceDrawer.isLoading}
          error={sourceDrawer.error}
          onClose={() => setSourceDrawer({ isOpen: false, isLoading: false, source: null, error: '' })}
        />
      ) : null}
    </div>
  )
}

export default Home
