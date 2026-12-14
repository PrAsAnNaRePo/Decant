import { Link, useParams } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { DecantMark, TrailingArrow } from '../components/Marks'
import { ApiError, type TraceDetail } from '../lib/api'
import { projectQuery, traceQuery } from '../lib/queries'

const dateTimeFormatter = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
})

const numberFormatter = new Intl.NumberFormat('en-GB')

function duration(value: number) {
  if (value >= 1000) {
    return `${(value / 1000).toFixed(value >= 10_000 ? 0 : 1)} s`
  }
  return `${value} ms`
}

function statusClass(status: number) {
  if (status >= 500) {
    return 'is-error'
  }
  if (status >= 400) {
    return 'is-warn'
  }
  if (status >= 300) {
    return 'is-warn'
  }
  return 'is-ok'
}

function tokenValue(value: number | null) {
  return value === null ? '—' : numberFormatter.format(value)
}

function TraceJson({ value }: { value: unknown }) {
  return (
    <pre className="trace-json">
      {JSON.stringify(value, null, 2) ?? 'null'}
    </pre>
  )
}

function JudgeSection({ data, projectId }: { data: TraceDetail; projectId: string }) {
  const result = data.trace.eval
  return (
    <section className="trace-section" aria-labelledby="trace-judge-title">
      <h2 id="trace-judge-title" className="trace-section-title">
        Judge
      </h2>
      {!result ? (
        <p className="trace-judge-note">
          {data.trace.status >= 400 || !data.payload_available
            ? 'Not graded. Failed calls and traces without a stored payload are skipped.'
            : 'Not graded yet. New traces are graded in batches, once 500 are waiting or the oldest has waited an hour. Projects without rules are never graded.'}
        </p>
      ) : (
        <>
          <p className="trace-judge-verdict">
            <span className={`trace-judge-label is-${result.label}`}>
              {result.label === 'bad' ? 'Bad' : 'Good'}
            </span>
            <span className="trace-judge-meta">
              {result.label === 'bad'
                ? `${result.fired.length} ${result.fired.length === 1 ? 'rule' : 'rules'} fired, rule set version ${result.trigger_version}`
                : `No rule fired, rule set version ${result.trigger_version}`}
            </span>
          </p>
          {result.fired.length > 0 ? (
            <>
              <table className="judge-table">
                <caption className="sr-only">Rules that fired</caption>
                <thead>
                  <tr>
                    <th scope="col">Rule</th>
                    <th scope="col">Score</th>
                  </tr>
                </thead>
                <tbody>
                  {result.fired.map((item) => (
                    <tr key={item.trigger}>
                      <td className="judge-rule">{item.trigger}</td>
                      <td className="judge-score">{item.score.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="judge-help">
                Score is how sure the judge is that the problem is present, from 0
                to 1. A rule fires at 0.50.
              </p>
            </>
          ) : null}
        </>
      )}
      <Link
        to="/projects/$projectId/evals"
        params={{ projectId }}
        className="text-link trace-judge-link"
      >
        Evals and rules
        <TrailingArrow className="text-link-arrow" />
      </Link>
    </section>
  )
}

export function TracePage() {
  const params = useParams({ strict: false })
  const projectId = params.projectId ?? ''
  const traceId = params.traceId ?? ''
  const project = useQuery({
    ...projectQuery(projectId),
    enabled: Boolean(projectId),
  })
  const trace = useQuery({
    ...traceQuery(projectId, traceId),
    enabled: Boolean(project.data && traceId),
  })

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

  const projectData = project.data

  if (trace.isPending) {
    return (
      <div className="page traces-page">
        <nav className="crumbs" aria-label="Breadcrumb">
          <Link
            to="/projects/$projectId/traces"
            params={{ projectId: projectData.id }}
          >
            Traces
          </Link>
        </nav>
        <p className="table-status" role="status">
          Reading trace...
        </p>
      </div>
    )
  }

  if (trace.isError) {
    const notFound =
      trace.error instanceof ApiError &&
      (trace.error.status === 404 || trace.error.status === 422)
    const unavailable =
      trace.error instanceof ApiError && trace.error.status === 503
    return (
      <div className="page traces-page">
        <nav className="crumbs" aria-label="Breadcrumb">
          <Link
            to="/projects/$projectId/traces"
            params={{ projectId: projectData.id }}
          >
            Traces
          </Link>
        </nav>
        <div className="empty-state">
          <DecantMark className="empty-mark" />
          <h1 className="empty-title">
            {notFound ? 'Trace not found.' : 'Trace could not be read.'}
          </h1>
          <p className="empty-body">
            {notFound
              ? 'It may belong to another project, or the link may be wrong.'
              : unavailable
                ? 'Trace storage is unavailable. Try again in a moment.'
                : 'The trace did not load. Try again, or go back to the list.'}
          </p>
          <div className="empty-actions">
            <Link
              to="/projects/$projectId/traces"
              params={{ projectId: projectData.id }}
              className="button-primary"
            >
              Back to traces
            </Link>
            {!notFound ? (
              <button
                type="button"
                className="text-button"
                onClick={() => void trace.refetch()}
              >
                Try again
              </button>
            ) : null}
          </div>
        </div>
      </div>
    )
  }

  const data = trace.data

  return (
    <div className="page trace-page">
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link
          to="/projects/$projectId/traces"
          params={{ projectId: projectData.id }}
        >
          Traces
        </Link>
        <span className="crumb-sep" aria-hidden="true">
          /
        </span>
        <span aria-current="page">{data.trace.id.slice(0, 8)}</span>
      </nav>

      <header className="trace-head">
        <div>
          <div className="trace-title-line">
            <h1 className="page-title">Trace</h1>
            <span className={`trace-status ${statusClass(data.trace.status)}`}>
              {data.trace.status}
            </span>
          </div>
          <p className="trace-id">
            <code>{data.trace.id}</code>
          </p>
        </div>
        <Link
          to="/projects/$projectId/traces"
          params={{ projectId: projectData.id }}
          className="text-link"
        >
          All traces
          <TrailingArrow className="text-link-arrow" />
        </Link>
      </header>

      <dl className="trace-facts">
        <div>
          <dt>Received</dt>
          <dd>{dateTimeFormatter.format(new Date(data.trace.created_at))}</dd>
        </div>
        <div>
          <dt>Endpoint</dt>
          <dd className="trace-fact-code">
            {data.trace.provider} / {data.trace.endpoint}
          </dd>
        </div>
        <div>
          <dt>Model</dt>
          <dd className="trace-fact-code">{data.trace.model || '—'}</dd>
        </div>
        <div>
          <dt>Latency</dt>
          <dd>{duration(data.trace.latency_ms)}</dd>
        </div>
        <div>
          <dt>TTFT</dt>
          <dd>
            {data.trace.ttft_ms === null ? '—' : duration(data.trace.ttft_ms)}
          </dd>
        </div>
        <div>
          <dt>Tokens</dt>
          <dd>
            {tokenValue(data.trace.input_tokens)} in /{' '}
            {tokenValue(data.trace.output_tokens)} out
          </dd>
        </div>
        <div>
          <dt>Cached</dt>
          <dd>{tokenValue(data.trace.cached_tokens)}</dd>
        </div>
        <div>
          <dt>Stream</dt>
          <dd>{data.trace.stream ? 'Yes' : 'No'}</dd>
        </div>
        <div>
          <dt>Client</dt>
          <dd>
            {data.trace.client_disconnected ? 'Disconnected' : 'Stayed connected'}
          </dd>
        </div>
      </dl>

      <JudgeSection data={data} projectId={projectData.id} />

      {data.trace.error ? (
        <section className="trace-section" aria-labelledby="trace-error-title">
          <h2 id="trace-error-title" className="trace-section-title">
            Error
          </h2>
          <pre className="trace-error">{data.trace.error}</pre>
        </section>
      ) : null}

      {!data.payload_available ? (
        <p className="trace-note">
          The gateway stored this trace but not its request or response payload.
          Error traces often arrive without one.
        </p>
      ) : null}

      {data.request ? (
        <section className="trace-section" aria-labelledby="trace-request-title">
          <h2 id="trace-request-title" className="trace-section-title">
            Request
          </h2>
          <div className="trace-json-block">
            <h3 className="trace-json-title">Config</h3>
            <TraceJson value={data.request.config} />
          </div>
          <div className="trace-json-block">
            <h3 className="trace-json-title">Messages</h3>
            <TraceJson value={data.request.messages} />
          </div>
        </section>
      ) : null}

      {data.payload_available ? (
        <section className="trace-section" aria-labelledby="trace-response-title">
          <h2 id="trace-response-title" className="trace-section-title">
            Response
          </h2>
          <TraceJson value={data.response} />
        </section>
      ) : null}
    </div>
  )
}
