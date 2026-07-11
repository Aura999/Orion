import { useEffect, useMemo, useState } from 'react'
import { ExternalLink, RefreshCw, X } from 'lucide-react'
import {
  cancelScheduledPublishingJob,
  getDuePublishingJobs,
  getPublishingCalendar,
  getPublishingConfig,
  listPublishingJobEvents,
  listPublishingJobs,
  processDuePublishingJobs,
  publishJobNow
} from '../../services/api'

const FILTERS = [
  { label: 'All', value: '' },
  { label: 'Draft', value: 'published', mode: 'draft' },
  { label: 'Published', value: 'published', mode: 'published' },
  { label: 'Failed', value: 'failed' },
  { label: 'Pending', value: 'pending_approval' }
]

const statusClass = {
  published: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200',
  failed: 'border-red-500/30 bg-red-500/10 text-red-200',
  pending_approval: 'border-amber-500/30 bg-amber-500/10 text-amber-200',
  approved: 'border-app-accent/30 bg-app-accent/10 text-app-accent',
  publishing: 'border-sky-500/30 bg-sky-500/10 text-sky-200',
  cancelled: 'border-app-border bg-black/20 text-app-muted',
  scheduled: 'border-violet-500/30 bg-violet-500/10 text-violet-200',
  due: 'border-amber-500/30 bg-amber-500/10 text-amber-200',
  processing: 'border-sky-500/30 bg-sky-500/10 text-sky-200',
  completed: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200'
}

const statusLabel = (job) => {
  if (job.schedule_status === 'scheduled') return 'Scheduled'
  if (job.schedule_status === 'due') return 'Due'
  if (job.schedule_status === 'processing') return 'Processing'
  if (job.schedule_status === 'completed' && job.publish_mode === 'draft') return 'Draft created'
  if (job.schedule_status === 'completed') return 'Published'
  if (job.schedule_status === 'cancelled') return 'Cancelled'
  if (job.status === 'published' && job.publish_mode === 'draft') return 'Draft created'
  if (job.status === 'published') return 'Published'
  if (job.status === 'pending_approval') return 'Pending approval'
  if (job.status === 'failed') return 'Failed'
  if (job.status === 'publishing') return 'Publishing'
  if (job.status === 'cancelled') return 'Cancelled'
  return job.status || 'Unknown'
}

const formatDate = (value) => {
  if (!value) return 'Unknown'
  try {
    return new Date(value).toLocaleString()
  } catch {
    return value
  }
}

function PublishingStatusBadge({ job }) {
  const statusKey = job.schedule_status && job.schedule_status !== 'unscheduled' ? job.schedule_status : job.status
  return (
    <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${statusClass[statusKey] || statusClass.cancelled}`}>
      {statusLabel(job)}
    </span>
  )
}

function JobDetails({ job, events, loadingEvents, onClose }) {
  if (!job) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 px-4 py-6 backdrop-blur-sm">
      <div className="max-h-full w-full max-w-2xl overflow-y-auto rounded-2xl border border-app-border bg-app-sidebar shadow-panel">
        <div className="flex items-start justify-between gap-4 border-b border-app-border px-5 py-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-app-muted">Publishing Details</p>
            <h2 className="mt-1 font-display text-lg font-semibold text-app-text">{job.title}</h2>
          </div>
          <button className="rounded-lg border border-app-border bg-app-hover p-2 text-app-muted hover:text-app-text" onClick={onClose}>
            <X size={16} />
          </button>
        </div>
        <div className="space-y-4 px-5 py-4 text-sm">
          <div className="grid gap-2 sm:grid-cols-2">
            <p><span className="text-app-muted">Platform:</span> DEV.to</p>
            <p><span className="text-app-muted">Mode:</span> {job.publish_mode === 'draft' ? 'Draft' : 'Published'}</p>
            <p><span className="text-app-muted">Created:</span> {formatDate(job.created_at)}</p>
            <p><span className="text-app-muted">Approved:</span> {formatDate(job.approved_at)}</p>
            <p><span className="text-app-muted">Published:</span> {formatDate(job.published_at)}</p>
            <p><span className="text-app-muted">Failed:</span> {formatDate(job.failed_at)}</p>
            <p><span className="text-app-muted">Scheduled:</span> {formatDate(job.scheduled_for)}</p>
            <p><span className="text-app-muted">Schedule status:</span> {job.schedule_status || 'unscheduled'}</p>
          </div>
          {job.error_message ? (
            <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-red-100">
              {job.error_message}
            </div>
          ) : null}
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-app-muted">Event Timeline</p>
            {loadingEvents ? <p className="text-app-muted">Loading events...</p> : null}
            {!loadingEvents && !events.length ? <p className="text-app-muted">No events found.</p> : null}
            <div className="space-y-2">
              {events.map((event, index) => (
                <div key={`${event.created_at}-${index}`} className="rounded-xl border border-app-border bg-app-input p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-app-text">{event.event_type}</span>
                    <span className="text-xs text-app-muted">{formatDate(event.created_at)}</span>
                  </div>
                  {event.message ? <p className="mt-1 text-sm text-app-muted">{event.message}</p> : null}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function PublishingDashboard() {
  const [jobs, setJobs] = useState([])
  const [calendarJobs, setCalendarJobs] = useState([])
  const [dueJobs, setDueJobs] = useState([])
  const [config, setConfig] = useState(null)
  const [activeTab, setActiveTab] = useState('history')
  const [selectedFilter, setSelectedFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedJob, setSelectedJob] = useState(null)
  const [events, setEvents] = useState([])
  const [loadingEvents, setLoadingEvents] = useState(false)

  const loadJobs = async () => {
    setLoading(true)
    setError('')
    try {
      const configResponse = await getPublishingConfig().catch(() => ({ enabled: false }))
      setConfig(configResponse)
      if (!configResponse?.enabled) {
        setJobs([])
        return
      }
      const jobsResponse = await listPublishingJobs({ limit: 50 })
      setJobs(jobsResponse.items || jobsResponse.jobs || [])
      const now = new Date()
      const start = new Date(now)
      start.setDate(start.getDate() - 30)
      const end = new Date(now)
      end.setDate(end.getDate() + 90)
      const calendarResponse = await getPublishingCalendar({
        from: start.toISOString(),
        to: end.toISOString()
      })
      setCalendarJobs(calendarResponse.items || [])
      const dueResponse = await getDuePublishingJobs(50)
      setDueJobs(dueResponse.items || [])
    } catch (err) {
      setError(err?.message || 'Could not load publishing jobs.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadJobs()
  }, [])

  const filteredJobs = useMemo(() => {
    const filter = FILTERS.find((item) => item.value === selectedFilter || item.label === selectedFilter)
    if (!filter || (!filter.value && !filter.mode)) return jobs
    return jobs.filter((job) => {
      if (filter.value && job.status !== filter.value) return false
      if (filter.mode && job.publish_mode !== filter.mode) return false
      return true
    })
  }, [jobs, selectedFilter])

  const openDetails = async (job) => {
    setSelectedJob(job)
    setEvents([])
    setLoadingEvents(true)
    try {
      const response = await listPublishingJobEvents(job.id)
      setEvents(response.items || [])
    } catch {
      setEvents([])
    } finally {
      setLoadingEvents(false)
    }
  }

  const groupedCalendarJobs = useMemo(() => {
    const groups = new Map()
    for (const job of calendarJobs) {
      const key = job.scheduled_for ? new Date(job.scheduled_for).toLocaleDateString() : 'Unscheduled'
      if (!groups.has(key)) groups.set(key, [])
      groups.get(key).push(job)
    }
    return Array.from(groups.entries())
  }, [calendarJobs])

  const handlePublishNow = async (job) => {
    setError('')
    try {
      await publishJobNow(job.id)
      await loadJobs()
    } catch (err) {
      setError(err?.message || 'Could not publish scheduled job.')
    }
  }

  const handleCancel = async (job) => {
    setError('')
    try {
      await cancelScheduledPublishingJob(job.id, 'Cancelled from content calendar')
      await loadJobs()
    } catch (err) {
      setError(err?.message || 'Could not cancel scheduled job.')
    }
  }

  const handleProcessDue = async () => {
    setError('')
    try {
      await processDuePublishingJobs(10)
      await loadJobs()
    } catch (err) {
      setError(err?.message || 'Could not process due jobs.')
    }
  }

  const renderJobActions = (job) => {
    const actionHref = job.is_publicly_viewable ? job.external_url : job.dashboard_url
    const actionLabel = job.is_publicly_viewable ? 'View Post' : 'Open Dashboard'
    const canPublishNow = ['scheduled', 'due', 'failed'].includes(job.schedule_status) && job.status !== 'published' && job.status !== 'cancelled'
    const canCancel = ['scheduled', 'due'].includes(job.schedule_status) && job.status !== 'published'
    return (
      <div className="flex shrink-0 flex-wrap gap-2">
        {canPublishNow ? (
          <button
            type="button"
            className="rounded-full border border-app-accent/60 bg-app-accent/10 px-3 py-1.5 text-xs text-app-text transition hover:bg-app-accent/20"
            onClick={() => handlePublishNow(job)}
          >
            Publish now
          </button>
        ) : null}
        {canCancel ? (
          <button
            type="button"
            className="rounded-full border border-red-500/30 px-3 py-1.5 text-xs text-red-200 transition hover:bg-red-500/10"
            onClick={() => handleCancel(job)}
          >
            Cancel
          </button>
        ) : null}
        {actionHref && job.status !== 'failed' && !canPublishNow ? (
          <a
            href={actionHref}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-full border border-app-border px-3 py-1.5 text-xs text-app-text transition hover:border-app-accent/60"
          >
            {actionLabel}
            <ExternalLink size={13} />
          </a>
        ) : null}
        <button
          type="button"
          className="rounded-full border border-app-border px-3 py-1.5 text-xs text-app-muted transition hover:border-app-accent/40 hover:text-app-text"
          onClick={() => openDetails(job)}
        >
          Details
        </button>
      </div>
    )
  }

  const renderJobCard = (job, dateLabel = null) => (
    <article key={job.id} className="rounded-xl border border-app-border bg-app-hover p-4 shadow-soft">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="rounded-full border border-app-border bg-black/20 px-2 py-0.5 text-[11px] text-app-muted">DEV.to</span>
            <span className="rounded-full border border-app-border bg-black/20 px-2 py-0.5 text-[11px] text-app-muted">
              {job.publish_mode === 'draft' ? 'Draft' : 'Published mode'}
            </span>
            <PublishingStatusBadge job={job} />
          </div>
          <h2 className="truncate font-display text-base font-semibold text-app-text">{job.title}</h2>
          <p className="mt-1 text-xs text-app-muted">
            {dateLabel || (job.scheduled_for ? `Scheduled: ${formatDate(job.scheduled_for)}` : `Created: ${formatDate(job.created_at)}`)}
          </p>
          {job.error_message ? <p className="mt-2 text-xs text-red-200">{job.error_message}</p> : null}
        </div>
        {renderJobActions(job)}
      </div>
    </article>
  )

  return (
    <main className="flex min-h-0 flex-1 flex-col overflow-y-auto bg-app-bg px-4 py-5 sm:px-6">
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-semibold text-app-text">Publishing</h1>
            <p className="mt-1 text-sm text-app-muted">Track drafts, published posts, scheduled content, and due publishing jobs.</p>
          </div>
          <button
            type="button"
            className="inline-flex items-center gap-2 rounded-lg border border-app-border bg-app-hover px-3 py-2 text-sm text-app-text transition hover:border-app-accent/60"
            onClick={loadJobs}
            disabled={loading}
          >
            <RefreshCw size={15} />
            Refresh
          </button>
        </div>

        {config && !config.enabled ? (
          <div className="rounded-xl border border-app-border bg-black/20 p-4 text-sm text-app-muted">
            Publishing is disabled in this environment.
          </div>
        ) : null}

        <div className="flex flex-wrap gap-2">
          {['history', 'calendar', 'queue'].map((tab) => (
            <button
              key={tab}
              type="button"
              className={`rounded-full border px-3 py-1.5 text-xs capitalize transition ${
                activeTab === tab
                  ? 'border-app-accent/60 bg-app-accent/10 text-app-text'
                  : 'border-app-border bg-black/20 text-app-muted hover:border-app-accent/40 hover:text-app-text'
              }`}
              onClick={() => setActiveTab(tab)}
            >
              {tab}
            </button>
          ))}
        </div>

        {activeTab === 'history' ? (
        <div className="flex flex-wrap gap-2">
          {FILTERS.map((filter) => (
            <button
              key={filter.label}
              type="button"
              className={`rounded-full border px-3 py-1.5 text-xs transition ${
                selectedFilter === filter.label
                  ? 'border-app-accent/60 bg-app-accent/10 text-app-text'
                  : 'border-app-border bg-black/20 text-app-muted hover:border-app-accent/40 hover:text-app-text'
              }`}
              onClick={() => setSelectedFilter(filter.label)}
            >
              {filter.label}
            </button>
          ))}
        </div>
        ) : null}

        {error ? <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-100">{error}</div> : null}
        {loading ? <div className="rounded-xl border border-app-border bg-app-hover p-4 text-sm text-app-muted">Loading publishing jobs...</div> : null}
        {!loading && activeTab === 'history' && !filteredJobs.length ? (
          <div className="rounded-xl border border-app-border bg-app-hover p-5 text-sm text-app-muted">
            No publishing jobs yet. Generate a blog and click Publish to create your first draft.
          </div>
        ) : null}

        {activeTab === 'history' ? <div className="grid gap-3">{filteredJobs.map((job) => renderJobCard(job, `Created: ${formatDate(job.created_at)}`))}</div> : null}

        {activeTab === 'calendar' ? (
          <div className="grid gap-4">
            {!groupedCalendarJobs.length ? (
              <div className="rounded-xl border border-app-border bg-app-hover p-5 text-sm text-app-muted">
                No scheduled content in the next 90 days.
              </div>
            ) : null}
            {groupedCalendarJobs.map(([date, items]) => (
              <section key={date} className="space-y-2">
                <h2 className="font-display text-base font-semibold text-app-text">{date}</h2>
                <div className="grid gap-3">
                  {items.map((job) => renderJobCard(job, `${formatDate(job.scheduled_for)} - ${statusLabel(job)}`))}
                </div>
              </section>
            ))}
          </div>
        ) : null}

        {activeTab === 'queue' ? (
          <div className="grid gap-3">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-app-border bg-black/20 p-4">
              <p className="text-sm text-app-muted">Manual queue mode. Processing due jobs publishes only jobs that were already explicitly scheduled and approved.</p>
              <button
                type="button"
                className="rounded-full border border-app-accent/60 bg-app-accent/10 px-3 py-1.5 text-xs text-app-text transition hover:bg-app-accent/20"
                onClick={handleProcessDue}
              >
                Process due
              </button>
            </div>
            {!dueJobs.length ? (
              <div className="rounded-xl border border-app-border bg-app-hover p-5 text-sm text-app-muted">
                No due publishing jobs.
              </div>
            ) : null}
            {dueJobs.map((job) => renderJobCard(job, `Due: ${formatDate(job.scheduled_for)}`))}
          </div>
        ) : null}
      </div>

      {selectedJob ? (
        <JobDetails
          job={selectedJob}
          events={events}
          loadingEvents={loadingEvents}
          onClose={() => setSelectedJob(null)}
        />
      ) : null}
    </main>
  )
}

export default PublishingDashboard
