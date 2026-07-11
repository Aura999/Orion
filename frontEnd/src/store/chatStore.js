import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { getConversation, listConversations, streamContent, uploadDocuments } from '../services/api'

let activeStreamController = null

const createId = () => {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID()
  }
  return `id-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

const now = () => new Date().toISOString()

const buildTitle = (text) => {
  const words = text.trim().split(/\s+/).slice(0, 6).join(' ')
  return words || 'New Chat'
}

const buildPreview = (text) => text.replace(/\s+/g, ' ').trim().slice(0, 120)

const normalizeRemoteMessage = (message = {}) => ({
  id: message.id || message.backendMessageId || createId(),
  backendMessageId: message.backendMessageId || message.id || null,
  conversationId: message.conversationId || message.backendConversationId || null,
  backendConversationId: message.backendConversationId || message.conversationId || null,
  role: message.role || 'assistant',
  content: message.content || '',
  intent: message.intent || message.metadata?.intent || null,
  routeType: message.routeType || message.metadata?.route_type || null,
  requestId: message.requestId || message.metadata?.request_id || null,
  sources: message.sources || [],
  evaluation: message.evaluation || message.metadata?.evaluation || null,
  metadata: message.metadata || {},
  createdAt: message.createdAt || message.created_at || now()
})

const normalizeRemoteChat = (chat = {}) => {
  const messages = (chat.messages || []).map(normalizeRemoteMessage)
  return {
    id: chat.id || chat.backendConversationId || createId(),
    backendConversationId: chat.backendConversationId || chat.id || null,
    title: chat.title || 'New Chat',
    preview: chat.preview || buildPreview(messages[messages.length - 1]?.content || ''),
    updatedAt: chat.updatedAt || chat.updated_at || chat.createdAt || now(),
    createdAt: chat.createdAt || chat.created_at || null,
    documentIds: chat.documentIds || chat.metadata?.document_ids || [],
    documents: chat.documents || chat.metadata?.documents || [],
    messages,
    metadata: chat.metadata || {}
  }
}

const updateUserMessageBackendIds = (state, activeChatId, userMessageId, event) => {
  if (!event.user_message_id && !event.conversation_id) return {}

  const updateMessage = (message) => {
    if (message.id !== userMessageId) return message
    return {
      ...message,
      backendMessageId: event.user_message_id || message.backendMessageId,
      backendConversationId: event.conversation_id || message.backendConversationId,
      conversationId: event.conversation_id || message.conversationId
    }
  }

  return {
    chats: state.chats.map((chat) => {
      if (chat.id !== activeChatId) return chat
      return {
        ...chat,
        backendConversationId: event.conversation_id || chat.backendConversationId,
        messages: chat.messages.map(updateMessage)
      }
    }),
    messages: state.messages.map(updateMessage)
  }
}

const updateAssistantMessage = (state, activeChatId, assistantMessageId, updater) => {
  const updateMessage = (message) => {
    if (message.id !== assistantMessageId) return message
    return updater(message)
  }

  return {
    chats: state.chats.map((chat) => {
      if (chat.id !== activeChatId) return chat
      const messages = chat.messages.map(updateMessage)
      const assistantMessage = messages.find((message) => message.id === assistantMessageId)
      return {
        ...chat,
        preview: buildPreview(assistantMessage?.content || chat.preview || ''),
        updatedAt: now(),
        messages
      }
    }),
    messages: state.messages.map(updateMessage)
  }
}

const seedChats = [
  {
    id: createId(),
    title: 'LangGraph multi-agent explainer',
    preview: 'A structured overview of the router, research, and reducer flow.',
    updatedAt: now(),
    documentIds: [],
    documents: [],
    messages: [
      {
        id: createId(),
        role: 'assistant',
        content: 'Ready when you are. Share a topic and I will draft the first outline.',
        createdAt: now()
      }
    ]
  },
  {
    id: createId(),
    title: 'Startup market analysis',
    preview: 'Market sizing, competitors, and opportunity framing for your idea.',
    updatedAt: now(),
    documentIds: [],
    documents: [],
    messages: [
      {
        id: createId(),
        role: 'assistant',
        content: 'Drop the industry and region to kick off the analysis.',
        createdAt: now()
      }
    ]
  }
]

export const useChatStore = create(
  persist(
    (set, get) => ({
      chats: seedChats,
      activeChatId: seedChats[0]?.id ?? null,
      messages: seedChats[0]?.messages ?? [],
      activeDocumentIds: seedChats[0]?.documentIds ?? [],
      isLoading: false,
      isStreaming: false,
      isUploading: false,
      isSyncingConversations: false,
      conversationSyncError: '',
      stopGeneration: () => {
        activeStreamController?.abort()
      },
      createChat: () => {
        const newChat = {
          id: createId(),
          title: 'New Chat',
          preview: '',
          updatedAt: now(),
          documentIds: [],
          documents: [],
          messages: []
        }

        set((state) => ({
          chats: [newChat, ...state.chats],
          activeChatId: newChat.id,
          messages: [],
          activeDocumentIds: []
        }))

        return newChat.id
      },
      loadRemoteConversations: async () => {
        set({ isSyncingConversations: true, conversationSyncError: '' })
        try {
          const response = await listConversations()
          if (response?.mode !== 'supabase') {
            set({ isSyncingConversations: false })
            return
          }
          let remoteChats = (response.items || []).map(normalizeRemoteChat)
          let activeChat = remoteChats[0] || null
          if (activeChat?.backendConversationId) {
            try {
              const detail = await getConversation(activeChat.backendConversationId)
              if (detail?.mode === 'supabase' && detail.conversation) {
                activeChat = normalizeRemoteChat(detail.conversation)
                remoteChats = remoteChats.map((chat, index) => (index === 0 ? activeChat : chat))
              }
            } catch {
              // Keep the lightweight conversation list if detail hydration fails.
            }
          }
          set({
            chats: remoteChats,
            activeChatId: activeChat?.id ?? null,
            messages: activeChat?.messages ?? [],
            activeDocumentIds: activeChat?.documentIds ?? [],
            isSyncingConversations: false
          })
        } catch (error) {
          set({
            isSyncingConversations: false,
            conversationSyncError: error?.message || 'Could not load conversations.'
          })
        }
      },
      setActiveChat: (chatId) => {
        const chat = get().chats.find((item) => item.id === chatId)
        if (!chat) return
        set({
          activeChatId: chatId,
          messages: chat.messages ?? [],
          activeDocumentIds: chat.documentIds ?? []
        })
        const backendConversationId = chat.backendConversationId
        if (!backendConversationId) return
        getConversation(backendConversationId)
          .then((response) => {
            if (response?.mode !== 'supabase' || !response.conversation) return
            const remoteChat = normalizeRemoteChat(response.conversation)
            set((state) => ({
              chats: state.chats.map((item) => (item.id === chatId ? { ...item, ...remoteChat, id: chatId } : item)),
              messages: state.activeChatId === chatId ? remoteChat.messages : state.messages,
              activeDocumentIds: state.activeChatId === chatId ? remoteChat.documentIds : state.activeDocumentIds
            }))
          })
          .catch((error) => {
            set({ conversationSyncError: error?.message || 'Could not load conversation.' })
          })
      },
      sendMessage: async (content) => {
        const trimmed = content.trim()
        if (!trimmed) return

        let { activeChatId } = get()
        if (!activeChatId) {
          activeChatId = get().createChat()
        }
        const previousMessages = get().messages.map(({ role, content, intent }) => ({
          role,
          content,
          intent
        }))
        const documentIds = get().activeDocumentIds ?? []
        const activeChat = get().chats.find((chat) => chat.id === activeChatId)
        let backendConversationId = activeChat?.backendConversationId || null

        const userMessage = {
          id: createId(),
          role: 'user',
          content: trimmed,
          createdAt: now(),
          backendConversationId
        }
        const assistantMessageId = createId()
        const assistantMessage = {
          id: assistantMessageId,
          role: 'assistant',
          content: '',
          intent: null,
          sources: [],
          createdAt: now(),
          isStreaming: true,
          backendConversationId
        }

        set((state) => {
          const chats = state.chats.map((chat) => {
            if (chat.id !== activeChatId) return chat
            const nextMessages = [...chat.messages, userMessage, assistantMessage]
            const nextTitle = chat.title === 'New Chat' ? buildTitle(trimmed) : chat.title
            return {
              ...chat,
              title: nextTitle,
              preview: buildPreview(trimmed),
              updatedAt: now(),
              messages: nextMessages
            }
          })

          return {
            chats,
            messages: [...state.messages, userMessage, assistantMessage],
            isLoading: true,
            isStreaming: true
          }
        })

        try {
          activeStreamController = new AbortController()
          await streamContent(trimmed, previousMessages, documentIds, {
            signal: activeStreamController.signal,
            conversationId: backendConversationId,
            onEvent: (event) => {
              if (event.type === 'metadata') {
                backendConversationId = event.conversation_id || backendConversationId
                set((state) => {
                  const withUserIds = {
                    ...state,
                    ...updateUserMessageBackendIds(state, activeChatId, userMessage.id, event)
                  }
                  return updateAssistantMessage(withUserIds, activeChatId, assistantMessageId, (message) => ({
                    ...message,
                    intent: event.intent,
                    requestId: event.request_id || message.requestId,
                    backendConversationId: event.conversation_id || message.backendConversationId,
                    conversationId: event.conversation_id || message.conversationId
                  }))
                })
              }

              if (event.type === 'token') {
                set((state) => ({
                  ...updateAssistantMessage(state, activeChatId, assistantMessageId, (message) => ({
                    ...message,
                    content: `${message.content || ''}${event.content || ''}`
                  }))
                }))
              }

              if (event.type === 'replace') {
                set((state) => ({
                  ...updateAssistantMessage(state, activeChatId, assistantMessageId, (message) => ({
                    ...message,
                    content: event.content || message.content || ''
                  }))
                }))
              }

              if (event.type === 'status') {
                set((state) => ({
                  ...updateAssistantMessage(state, activeChatId, assistantMessageId, (message) => ({
                    ...message,
                    statusMessage: event.message || ''
                  }))
                }))
              }

              if (event.type === 'sources') {
                set((state) => ({
                  ...updateAssistantMessage(state, activeChatId, assistantMessageId, (message) => ({
                    ...message,
                    sources: event.sources ?? []
                  }))
                }))
              }

              if (event.type === 'error') {
                set((state) => ({
                  ...updateAssistantMessage(state, activeChatId, assistantMessageId, (message) => ({
                    ...message,
                    content: event.message || 'Generation failed. Please try again.',
                    isError: true,
                    isStreaming: false
                  })),
                  isLoading: false,
                  isStreaming: false
                }))
              }

              if (event.type === 'done') {
                backendConversationId = event.conversation_id || backendConversationId
                set((state) => {
                  const withUserIds = {
                    ...state,
                    ...updateUserMessageBackendIds(state, activeChatId, userMessage.id, event)
                  }
                  const withAssistant = updateAssistantMessage(withUserIds, activeChatId, assistantMessageId, (message) => ({
                    ...message,
                    content: message.content || 'I could not generate a response. Please try again.',
                    evaluation: event.evaluation || message.evaluation,
                    backendMessageId: event.assistant_message_id || message.backendMessageId,
                    backendConversationId: event.conversation_id || message.backendConversationId,
                    conversationId: event.conversation_id || message.conversationId,
                    requestId: event.request_id || message.requestId,
                    statusMessage: '',
                    isStreaming: false
                  }))
                  return {
                    ...withAssistant,
                    chats: withAssistant.chats.map((chat) =>
                      chat.id === activeChatId
                        ? {
                            ...chat,
                            backendConversationId: event.conversation_id || chat.backendConversationId
                          }
                        : chat
                    ),
                    isLoading: false,
                    isStreaming: false
                  }
                })
              }
            }
          })
        } catch (error) {
          const aborted = error?.name === 'AbortError'
          set((state) => ({
            ...updateAssistantMessage(state, activeChatId, assistantMessageId, (message) => ({
              ...message,
              content: message.content || (aborted ? 'Generation stopped.' : error?.message || 'Generation failed. Please try again.'),
              isError: !aborted,
              isStopped: aborted,
              isStreaming: false
            })),
            isLoading: false,
            isStreaming: false
          }))
        } finally {
          if (activeStreamController?.signal.aborted || activeStreamController) {
            activeStreamController = null
          }
          set({
            isLoading: false,
            isStreaming: false
          })
        }
      },
      uploadFiles: async (files) => {
        if (!files?.length) return

        let { activeChatId } = get()
        if (!activeChatId) {
          activeChatId = get().createChat()
        }

        set({ isUploading: true })

        try {
          const response = await uploadDocuments(files)
          if (!response?.success) {
            throw new Error(response?.error || 'Upload failed')
          }

          const indexedDocuments = (response.documents ?? []).filter(
            (document) => document.ready || document.status === 'indexed'
          )
          const failedDocuments = (response.documents ?? []).filter(
            (document) => !(document.ready || document.status === 'indexed')
          )
          const documentIds = indexedDocuments.map((document) => document.document_id)
          const indexedNames = indexedDocuments.map((document) => document.filename).join(', ')
          const failedText = failedDocuments.length
            ? `\n\nSome files were not indexed: ${failedDocuments
                .map((document) => `${document.filename}: ${document.error || document.status}`)
                .join('; ')}`
            : ''

          const assistantMessage = {
            id: createId(),
            role: 'assistant',
            intent: 'document_qa_or_generation',
            content: indexedDocuments.length
              ? `PDF ready: ${indexedNames}.${failedText}`
              : `Upload failed.${failedText}`,
            messageType: indexedDocuments.length ? 'upload_success' : undefined,
            uploadStatus: {
              documents: indexedDocuments,
              failedDocuments,
              suggestions: [
                'Summarize this PDF',
                'Extract key insights',
                'Generate content from this document'
              ]
            },
            createdAt: now(),
            isError: indexedDocuments.length === 0
          }

          set((state) => {
            const chats = state.chats.map((chat) => {
              if (chat.id !== activeChatId) return chat
              const nextDocumentIds = [...new Set([...(chat.documentIds ?? []), ...documentIds])]
              const nextDocuments = [...(chat.documents ?? []), ...indexedDocuments]
              const nextMessages = [...chat.messages, assistantMessage]
              return {
                ...chat,
                documentIds: nextDocumentIds,
                documents: nextDocuments,
                preview: buildPreview(assistantMessage.content),
                updatedAt: now(),
                messages: nextMessages
              }
            })

            return {
              chats,
              messages: [...state.messages, assistantMessage],
              activeDocumentIds: [...new Set([...(state.activeDocumentIds ?? []), ...documentIds])],
              isUploading: false
            }
          })
        } catch (error) {
          const errorMessage = {
            id: createId(),
            role: 'assistant',
            content: error?.message || 'Upload failed. Please try again.',
            createdAt: now(),
            isError: true
          }

          set((state) => {
            const chats = state.chats.map((chat) => {
              if (chat.id !== activeChatId) return chat
              const nextMessages = [...chat.messages, errorMessage]
              return {
                ...chat,
                preview: buildPreview(errorMessage.content),
                updatedAt: now(),
                messages: nextMessages
              }
            })

            return {
              chats,
              messages: [...state.messages, errorMessage],
              isUploading: false
            }
          })
        }
      }
    }),
    {
      name: 'app-chat-store',
      partialize: (state) => ({
        chats: state.chats,
        activeChatId: state.activeChatId,
        messages: state.messages,
        activeDocumentIds: state.activeDocumentIds
      }),
      onRehydrateStorage: () => (state) => {
        if (!state) return
        const activeChat =
          state.chats.find((chat) => chat.id === state.activeChatId) || state.chats[0]
        if (activeChat) {
          state.messages = activeChat.messages ?? []
          state.activeChatId = activeChat.id
          state.activeDocumentIds = activeChat.documentIds ?? []
        }
      }
    }
  )
)
