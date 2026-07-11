import axios from 'axios'
import { authEnabled } from './supabaseClient'
import { useAuthStore } from '../store/authStore'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  timeout: 180000,
  headers: {
    'Content-Type': 'application/json'
  }
})

const authHeader = () => {
  if (!authEnabled) return {}
  const token = useAuthStore.getState().accessToken
  return token ? { Authorization: `Bearer ${token}` } : {}
}

api.interceptors.request.use((config) => {
  config.headers = {
    ...(config.headers || {}),
    ...authHeader()
  }
  return config
})

const readErrorPayload = async (response) => {
  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    try {
      const payload = await response.json()
      return payload?.error || payload?.message || JSON.stringify(payload)
    } catch {
      return ''
    }
  }
  return response.text()
}

export const getApiErrorMessage = (error, fallback = 'Request failed. Please try again.') => {
  const data = error?.response?.data
  if (data?.error) return data.error
  if (data?.message) return data.message
  if (data?.detail) return data.detail
  if (Array.isArray(data?.documents) && data.documents.length) {
    return data.documents
      .map((document) => `${document.filename || 'File'}: ${document.error || document.status || 'failed'}`)
      .join('; ')
  }
  return error?.message || fallback
}

export const generateContent = async (topic, messages = [], documentIds = []) => {
  const response = await api.post('/api/chat', {
    topic,
    messages,
    document_ids: documentIds
  })
  return response.data
}

export const streamContent = async (
  topic,
  messages = [],
  documentIds = [],
  { signal, onEvent, conversationId } = {}
) => {
  const baseURL = api.defaults.baseURL || ''
  const response = await fetch(`${baseURL}/api/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...authHeader()
    },
    body: JSON.stringify({
      topic,
      messages,
      document_ids: documentIds,
      conversation_id: conversationId || null
    }),
    signal
  })

  if (!response.ok || !response.body) {
    const errorText = await readErrorPayload(response)
    throw new Error(errorText || `Streaming request failed with status ${response.status}`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const events = buffer.split('\n\n')
    buffer = events.pop() || ''

    for (const event of events) {
      if (!event.startsWith('data:')) continue
      const jsonText = event.replace(/^data:\s*/, '')
      if (!jsonText.trim()) continue
      onEvent?.(JSON.parse(jsonText))
    }
  }

  if (buffer.trim().startsWith('data:')) {
    const jsonText = buffer.replace(/^data:\s*/, '').trim()
    if (jsonText) {
      onEvent?.(JSON.parse(jsonText))
    }
  }
}

export const listConversations = async (limit = 50) => {
  const response = await api.get('/api/conversations', {
    params: { limit }
  })
  return response.data
}

export const createConversation = async (payload = {}) => {
  const response = await api.post('/api/conversations', payload)
  return response.data
}

export const getConversation = async (conversationId) => {
  const response = await api.get(`/api/conversations/${conversationId}`)
  return response.data
}

export const updateConversation = async (conversationId, payload = {}) => {
  const response = await api.patch(`/api/conversations/${conversationId}`, payload)
  return response.data
}

export const deleteConversation = async (conversationId) => {
  const response = await api.delete(`/api/conversations/${conversationId}`)
  return response.data
}

export const uploadDocuments = async (files) => {
  const formData = new FormData()
  Array.from(files).forEach((file) => {
    formData.append('files', file)
  })
  try {
    const response = await api.post('/api/documents/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    })
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Upload failed. Please try again.'))
  }
}

export const getDocumentChunk = async (documentId, chunkIndex) => {
  const response = await api.get(`/api/documents/${documentId}/chunks/${chunkIndex}`)
  return response.data
}

export const createExport = async ({ content, format, title, metadata = {} }) => {
  try {
    const response = await api.post('/api/exports', {
      content,
      format,
      title,
      metadata
    })
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Export failed. Please try again.'))
  }
}

export const submitFeedback = async (payload) => {
  try {
    const response = await api.post('/api/feedback', payload)
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not save feedback. Try again.'))
  }
}

export const getRecentFeedback = async (limit = 20) => {
  const response = await api.get('/api/feedback/recent', {
    params: { limit }
  })
  return response.data
}

export const getPublishingConfig = async () => {
  const response = await api.get('/api/publishing/config')
  return response.data
}

export const listPublishingJobs = async (params = {}) => {
  const response = await api.get('/api/publishing/jobs', {
    params: {
      limit: params.limit || 50,
      status: params.status || undefined,
      platform: params.platform || undefined
    }
  })
  return response.data
}

export const createPublishingJob = async (payload) => {
  try {
    const response = await api.post('/api/publishing/jobs', payload)
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not create publishing job.'))
  }
}

export const approvePublishingJob = async (jobId) => {
  try {
    const response = await api.post(`/api/publishing/jobs/${jobId}/approve`, { approved: true })
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not publish content.'))
  }
}

export const approveAndPublish = async (payload) => {
  try {
    const response = await api.post('/api/publishing/approve-and-publish', {
      ...payload,
      approved: true
    })
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not publish content.'))
  }
}

export const schedulePublishingJob = async (payload) => {
  try {
    const response = await api.post('/api/publishing/schedule', {
      ...payload,
      approved: true
    })
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not schedule content.'))
  }
}

export const getPublishingJob = async (jobId) => {
  const response = await api.get(`/api/publishing/jobs/${jobId}`)
  return response.data
}

export const listPublishingJobEvents = async (jobId) => {
  const response = await api.get(`/api/publishing/jobs/${jobId}/events`)
  return response.data
}

export const cancelPublishingJob = async (jobId) => {
  try {
    const response = await api.post(`/api/publishing/jobs/${jobId}/cancel`)
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not cancel publishing job.'))
  }
}

export const cancelScheduledPublishingJob = async (jobId, reason = '') => {
  try {
    const response = await api.post(`/api/publishing/jobs/${jobId}/cancel`, { reason })
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not cancel scheduled job.'))
  }
}

export const updatePublishingSchedule = async (jobId, payload) => {
  try {
    const response = await api.patch(`/api/publishing/jobs/${jobId}/schedule`, payload)
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not update publishing schedule.'))
  }
}

export const getPublishingCalendar = async (params = {}) => {
  const response = await api.get('/api/publishing/calendar', {
    params: {
      from: params.from || undefined,
      to: params.to || undefined,
      platform: params.platform || undefined,
      status: params.status || undefined
    }
  })
  return response.data
}

export const getDuePublishingJobs = async (limit = 50) => {
  const response = await api.get('/api/publishing/queue/due', {
    params: { limit }
  })
  return response.data
}

export const publishJobNow = async (jobId) => {
  try {
    const response = await api.post(`/api/publishing/jobs/${jobId}/publish-now`)
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not publish scheduled job.'))
  }
}

export const processDuePublishingJobs = async (limit = 10) => {
  try {
    const response = await api.post('/api/publishing/queue/process-due', null, {
      params: { limit }
    })
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not process due jobs.'))
  }
}

export const generateRewritePack = async (payload) => {
  try {
    const response = await api.post('/api/rewrites/generate', payload)
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Could not generate rewrite pack.'))
  }
}

export const getExportDownloadUrl = (downloadUrl) => {
  if (!downloadUrl) return ''
  if (/^https?:\/\//i.test(downloadUrl)) return downloadUrl
  const baseURL = api.defaults.baseURL || ''
  return `${baseURL.replace(/\/$/, '')}${downloadUrl.startsWith('/') ? downloadUrl : `/${downloadUrl}`}`
}

export default api
