import { Link } from '@tanstack/react-router'
import type { TraceEval, TraceSummary } from '../lib/api'

type TraceTableProps = {
  projectId: string
  traces: TraceSummary[]
  compact?: boolean
}

const dateTimeFormatter = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})

const tokenFormatter = new Intl.NumberFormat('en-GB')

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

function duration(value: number) {
  if (value >= 1000) {
    return `${(value / 1000).toFixed(value >= 10_000 ? 0 : 1)} s`
  }
  return `${value} ms`
}

function tokens(value: number | null) {
  return value === null ? '—' : tokenFormatter.format(value)
}

function EvalCell({ value, compact }: { value: TraceEval | null | undefined; compact: boolean }) {
  if (!value) {
    return (
      <span className="trace-eval is-pending" title="Not graded yet">
        —<span className="sr-only">Not graded yet</span>
      </span>
    )
  }
  if (value.label === 'good') {
    return <span className="trace-eval is-good">Good</span>
  }
  const rules = value.fired.length
  return (
    <span className="trace-eval is-bad" title={value.fired.map((item) => item.trigger).join('\n')}>
      Bad
      {!compact && rules > 0 ? (
        <span className="trace-eval-count">
          {rules} {rules === 1 ? 'rule' : 'rules'}
        </span>
      ) : null}
    </span>
  )
}

export function TraceTable({ projectId, traces, compact = false }: TraceTableProps) {
  return (
    <div className="table-wrap">
      <table className={compact ? 'traces-table is-compact' : 'traces-table'}>
        <caption className="sr-only">Traces</caption>
        <thead>
          <tr>
            <th scope="col">Time</th>
            <th scope="col">Request</th>
            <th scope="col">Status</th>
            <th scope="col">Judge</th>
            <th scope="col">Latency</th>
            {!compact ? <th scope="col">Tokens</th> : null}
          </tr>
        </thead>
        <tbody>
          {traces.map((trace) => (
            <tr key={trace.id}>
              <td className="trace-time">
                <Link
                  to="/projects/$projectId/traces/$traceId"
                  params={{ projectId, traceId: trace.id }}
                  className="trace-time-link"
                  aria-label={`Open trace ${trace.id}`}
                >
                  {dateTimeFormatter.format(new Date(trace.created_at))}
                </Link>
              </td>
              <td className="trace-request">
                <div className="trace-model">{trace.model || 'Unknown model'}</div>
                <div className="trace-route">
                  <code>
                    {trace.provider} / {trace.endpoint}
                  </code>
                  {trace.stream ? <span>stream</span> : null}
                </div>
              </td>
              <td className="trace-status-cell">
                <span className={`trace-status ${statusClass(trace.status)}`}>
                  {trace.status}
                </span>
              </td>
              <td className="trace-eval-cell">
                <EvalCell value={trace.eval} compact={compact} />
              </td>
              <td className="trace-latency">{duration(trace.latency_ms)}</td>
              {!compact ? (
                <td className="trace-tokens">
                  {tokens(trace.input_tokens)} in / {tokens(trace.output_tokens)} out
                </td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
