import { useDeferredValue, useState } from 'react'
import { Link, useParams } from '@tanstack/react-router'
import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { DecantMark } from '../components/Marks'
import { TraceTable } from '../components/TraceTable'
import { ApiError, type TraceFilters } from '../lib/api'
import { projectQuery, tracesQuery } from '../lib/queries'
import { endOfDay, startOfDay } from '../lib/dates'

function traceError(error: unknown) {
  if (error instanceof ApiError && error.status === 503) {
    return 'Trace storage is unavailable. Try again in a moment.'
  }
  return 'Traces could not be read.'
}

export function TracesPage() {
  const params = useParams({ strict: false })
  const projectId = params.projectId ?? ''
  const project = useQuery({
    ...projectQuery(projectId),
    enabled: Boolean(projectId),
  })

  const [endpoint, setEndpoint] = useState('')
  const [provider, setProvider] = useState('')
  const [model, setModel] = useState('')
  const [status, setStatus] = useState('')
  const [errorsOnly, setErrorsOnly] = useState(false)
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')
  const deferredModel = useDeferredValue(model)
  const parsedStatus = Number(status)
  const statusFilter =
    Number.isInteger(parsedStatus) && parsedStatus >= 100 && parsedStatus <= 599
      ? parsedStatus
      : undefined

  const filters: TraceFilters = {
    limit: 50,
    ...(endpoint ? { endpoint } : {}),
    ...(provider ? { provider } : {}),
    ...(deferredModel.trim() ? { model: deferredModel.trim() } : {}),
    ...(statusFilter ? { status: statusFilter } : {}),
    ...(errorsOnly ? { errors_only: true } : {}),
    ...(since ? { since: startOfDay(since) } : {}),
    ...(until ? { until: endOfDay(until) } : {}),
  }

  const traces = useInfiniteQuery({
    ...tracesQuery(projectId, filters),
    enabled: Boolean(project.data),
  })
  const rows = traces.data?.pages.flatMap((page) => page.traces) ?? []
  const hasFilters = Boolean(
    endpoint ||
      provider ||
      deferredModel.trim() ||
      statusFilter !== undefined ||
      errorsOnly ||
      since ||
      until,
  )
  const clearFilters = () => {
    setEndpoint('')
    setProvider('')
    setModel('')
    setStatus('')
    setErrorsOnly(false)
    setSince('')
    setUntil('')
  }

  if (project.isPending) {
    return (
      <div className="page">
        <p className="table-status" role="status">
          Reading project...
        </p>
      </div>
    )
  }

  if (project.isError) {
    const notFound =
      project.error instanceof ApiError &&
      (project.error.status === 404 || project.error.status === 422)
    return (
      <div className="page project-page">
        <Link to="/projects" className="text-link">
          Projects
        </Link>
        <div className="empty-state">
          <DecantMark className="empty-mark" />
          <h1 className="empty-title">
            {notFound ? 'Project not found.' : 'Project could not be read.'}
          </h1>
          <p className="empty-body">
            {notFound
              ? 'It may have been archived, or the link may be wrong.'
              : 'The project did not load. Try again, or go back to the list.'}
          </p>
          <div className="empty-actions">
            <Link to="/projects" className="button-primary">
              Back to projects
            </Link>
            {!notFound ? (
              <button
                type="button"
                className="text-button"
                onClick={() => void project.refetch()}
              >
                Try again
              </button>
            ) : null}
          </div>
        </div>
      </div>
    )
  }

  const data = project.data

  return (
    <div className="page traces-page">
      <header className="page-head traces-head">
        <div>
          <h1 className="page-title">Traces</h1>
          <p className="page-sub">
            Every call through this project's gateway, newest first.
          </p>
        </div>
      </header>

      <section className="trace-filters" aria-label="Trace filters">
        <div className="filter-field">
          <label className="field-label" htmlFor="trace-endpoint">
            Endpoint
          </label>
          <select
            id="trace-endpoint"
            className="input select-input"
            value={endpoint}
            onChange={(event) => setEndpoint(event.target.value)}
          >
            <option value="">All endpoints</option>
            <option value="chat.completions">Chat completions</option>
            <option value="responses">Responses</option>
            <option value="messages">Messages</option>
          </select>
        </div>

        <div className="filter-field">
          <label className="field-label" htmlFor="trace-provider">
            Provider
          </label>
          <select
            id="trace-provider"
            className="input select-input"
            value={provider}
            onChange={(event) => setProvider(event.target.value)}
          >
            <option value="">All providers</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic</option>
          </select>
        </div>

        <div className="filter-field">
          <label className="field-label" htmlFor="trace-model">
            Model
          </label>
          <input
            id="trace-model"
            className="input input-mono"
            value={model}
            onChange={(event) => setModel(event.target.value)}
            placeholder="Any model"
            spellCheck={false}
            autoComplete="off"
          />
        </div>

        <div className="filter-field">
          <label className="field-label" htmlFor="trace-status">
            Status
          </label>
          <input
            id="trace-status"
            className="input input-mono"
            type="number"
            inputMode="numeric"
            min={100}
            max={599}
            value={status}
            onChange={(event) => setStatus(event.target.value)}
            placeholder="Any status"
          />
        </div>

        <div className="filter-field">
          <label className="field-label" htmlFor="trace-since">
            Since
          </label>
          <input
            id="trace-since"
            className="input input-date"
            type="date"
            value={since}
            onChange={(event) => setSince(event.target.value)}
          />
        </div>

        <div className="filter-field">
          <label className="field-label" htmlFor="trace-until">
            Until
          </label>
          <input
            id="trace-until"
            className="input input-date"
            type="date"
            value={until}
            onChange={(event) => setUntil(event.target.value)}
          />
        </div>

        <div className="filter-actions">
          <label className="filter-check">
            <input
              type="checkbox"
              checked={errorsOnly}
              onChange={(event) => setErrorsOnly(event.target.checked)}
            />
            <span>Errors only</span>
          </label>
          {hasFilters ? (
            <button
              type="button"
              className="text-button"
              onClick={clearFilters}
            >
              Clear filters
            </button>
          ) : null}
        </div>
      </section>

      <section className="traces-body" aria-busy={traces.isFetching}>
        {traces.isError ? (
          <div className="inline-status" role="alert">
            <span>{traceError(traces.error)}</span>
            <button
              type="button"
              className="text-button"
              onClick={() => void traces.refetch()}
            >
              Try again
            </button>
          </div>
        ) : null}

        {traces.isPending ? (
          <p className="table-status" role="status">
            Reading traces...
          </p>
        ) : null}

        {!traces.isPending && !traces.isError && rows.length === 0 ? (
          <div className="empty-state">
            <DecantMark className="empty-mark" />
            <h2 className="empty-title">
              {hasFilters ? 'No traces match these filters.' : 'No traces yet.'}
            </h2>
            <p className="empty-body">
              {hasFilters
                ? 'Widen the date range or clear a filter.'
                : 'Send a request through the gateway and it will land here.'}
            </p>
            {hasFilters ? (
              <button
                type="button"
                className="text-button"
                onClick={clearFilters}
              >
                Clear filters
              </button>
            ) : (
              <Link
                to="/projects/$projectId"
                params={{ projectId: data.id }}
                className="button-primary"
              >
                Back to project
              </Link>
            )}
          </div>
        ) : null}

        {!traces.isPending && rows.length > 0 ? (
          <>
            <TraceTable projectId={data.id} traces={rows} />
            <div className="traces-foot">
              <span>
                Showing {rows.length}{' '}
                {rows.length === 1 ? 'trace' : 'traces'}
              </span>
              {traces.hasNextPage ? (
                <button
                  type="button"
                  className="text-button"
                  onClick={() => void traces.fetchNextPage()}
                  disabled={traces.isFetchingNextPage}
                >
                  {traces.isFetchingNextPage ? 'Loading...' : 'Load older'}
                </button>
              ) : null}
            </div>
          </>
        ) : null}
      </section>
    </div>
  )
}
