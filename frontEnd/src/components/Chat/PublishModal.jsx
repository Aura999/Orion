import { useMemo, useState } from 'react'
import { approveAndPublish, schedulePublishingJob } from '../../services/api'

const cleanTagInput = (value) =>
  value
    .split(',')
    .map((tag) => tag.trim().toLowerCase().replace(/[^a-z0-9_-]/g, ''))
    .filter(Boolean)
    .slice(0, 4)

function PublishModal({ message, title, initialDraft, onClose, onPublished }) {
  const [publishTitle, setPublishTitle] = useState(initialDraft?.title || title || 'ProjectX Draft')
  const [tagsText, setTagsText] = useState(Array.isArray(initialDraft?.tags) ? initialDraft.tags.join(', ') : '')
  const [canonicalUrl, setCanonicalUrl] = useState(initialDraft?.canonical_url || '')
  const [coverImageUrl, setCoverImageUrl] = useState(initialDraft?.cover_image_url || '')
  const [publishMode, setPublishMode] = useState('draft')
  const [publishAction, setPublishAction] = useState('now')
  const [scheduledFor, setScheduledFor] = useState('')
  const [content, setContent] = useState(initialDraft?.content_markdown || message.content || '')
  const [isPublishing, setIsPublishing] = useState(false)
  const [error, setError] = useState('')

  const tags = useMemo(() => cleanTagInput(tagsText), [tagsText])

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setIsPublishing(true)
    try {
      const payload = {
        platform: 'devto',
        conversation_id: message.backendConversationId || message.conversationId || null,
        message_id: message.backendMessageId || message.id || null,
        title: publishTitle,
        content_markdown: content,
        tags,
        canonical_url: canonicalUrl.trim() || null,
        cover_image_url: coverImageUrl.trim() || null,
        publish_mode: publishMode
      }
      const response = publishAction === 'schedule'
        ? await schedulePublishingJob({
            ...payload,
            scheduled_for: new Date(scheduledFor).toISOString(),
            timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || null
          })
        : await approveAndPublish(payload)
      onPublished?.(response.job)
      onClose()
    } catch (err) {
      setError(err?.message || 'Could not publish content.')
    } finally {
      setIsPublishing(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 px-4 py-6 backdrop-blur-sm">
      <div className="max-h-full w-full max-w-3xl overflow-y-auto rounded-2xl border border-app-border bg-app-sidebar shadow-panel">
        <div className="border-b border-app-border px-5 py-4">
          <h2 className="font-display text-lg font-semibold text-app-text">Publish to DEV.to</h2>
          <p className="mt-1 text-xs text-app-muted">
            Publishing will post this content to an external platform only after this approval.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 px-5 py-4">
          <div>
            <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-app-muted">Platform</label>
            <div className="rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text">DEV.to</div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-app-muted">Title</label>
            <input
              className="w-full rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text outline-none focus:border-app-accent"
              value={publishTitle}
              onChange={(event) => setPublishTitle(event.target.value)}
              required
              maxLength={160}
            />
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-app-muted">Tags</label>
              <input
                className="w-full rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text outline-none focus:border-app-accent"
                value={tagsText}
                onChange={(event) => setTagsText(event.target.value)}
                placeholder="ai, strategy, research"
              />
              <p className="mt-1 text-[11px] text-app-muted">DEV.to supports up to 4 tags. Current: {tags.join(', ') || 'none'}</p>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-app-muted">Publish mode</label>
              <select
                className="w-full rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text outline-none focus:border-app-accent"
                value={publishMode}
                onChange={(event) => setPublishMode(event.target.value)}
              >
                <option value="draft">Draft recommended</option>
                <option value="published">Publish now</option>
              </select>
            </div>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-app-muted">Action</label>
              <select
                className="w-full rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text outline-none focus:border-app-accent"
                value={publishAction}
                onChange={(event) => setPublishAction(event.target.value)}
              >
                <option value="now">{publishMode === 'draft' ? 'Create draft now' : 'Publish now'}</option>
                <option value="schedule">Schedule</option>
              </select>
              <p className="mt-1 text-[11px] text-app-muted">Scheduling is approval-gated and does not publish immediately.</p>
            </div>
            {publishAction === 'schedule' ? (
              <div>
                <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-app-muted">Scheduled time</label>
                <input
                  type="datetime-local"
                  className="w-full rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text outline-none focus:border-app-accent"
                  value={scheduledFor}
                  onChange={(event) => setScheduledFor(event.target.value)}
                  required
                />
                <p className="mt-1 text-[11px] text-app-muted">Timezone: {Intl.DateTimeFormat().resolvedOptions().timeZone || 'local'}</p>
              </div>
            ) : null}
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-app-muted">Canonical URL</label>
              <input
                className="w-full rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text outline-none focus:border-app-accent"
                value={canonicalUrl}
                onChange={(event) => setCanonicalUrl(event.target.value)}
                placeholder="Optional"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-app-muted">Cover image URL</label>
              <input
                className="w-full rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text outline-none focus:border-app-accent"
                value={coverImageUrl}
                onChange={(event) => setCoverImageUrl(event.target.value)}
                placeholder="Optional"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-app-muted">Content preview</label>
            <textarea
              className="min-h-[260px] w-full resize-y rounded-lg border border-app-border bg-app-input px-3 py-2 font-mono text-xs leading-5 text-app-text outline-none focus:border-app-accent"
              value={content}
              onChange={(event) => setContent(event.target.value)}
              required
            />
          </div>

          {error ? <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-200">{error}</p> : null}

          <div className="flex flex-wrap justify-end gap-2 border-t border-app-border pt-4">
            <button
              type="button"
              className="rounded-full border border-app-border px-3 py-1.5 text-sm text-app-muted transition hover:border-app-accent/40 hover:text-app-text"
              onClick={onClose}
              disabled={isPublishing}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-full border border-app-accent/60 bg-app-accent/15 px-3 py-1.5 text-sm font-medium text-app-text transition hover:bg-app-accent/20 disabled:cursor-wait disabled:opacity-60"
              disabled={isPublishing || !publishTitle.trim() || !content.trim() || (publishAction === 'schedule' && !scheduledFor)}
            >
              {isPublishing ? 'Working...' : publishAction === 'schedule' ? 'Approve & Schedule' : 'Approve & Publish'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default PublishModal
