import { Link, useParams } from '@tanstack/react-router'
import { useEffect, useRef } from 'react'
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query'
import { EvalRulesSection } from '../components/EvalRules'
import { DecantMark } from '../components/Marks'
import { TraceTable } from '../components/TraceTable'
import { ApiError, type EvalStats } from '../lib/api'
import {
  evalStatsQuery,
  projectQuery,
  tracesQuery,
  triggersQuery,
  useGradeNow,
} from '../lib/queries'

const numberFormatter = new Intl.NumberFormat('en-GB')
const badTraceFilters = { eval_label: 'bad' as const, limit: 20 }

function count(value: number) {
  return numberFormatter.format(value)
}

function share(part: number, total: number) {
  return total === 0 ? '—' : `${((part / total) * 100).toFixed(1)}%`
}

function storageMessage(error: unknown, what: string) {
  return error instanceof ApiError && error.status === 503
    ? 'Trace storage is unavailable. Try again in a moment.'
    : `${what} could not be read.`
}

function GradeNow({ projectId, stats }: { projectId: string; stats: EvalStats }) {
  const gradeNow = useGradeNow(projectId)
  const queryClient = useQueryClient()
  const wasQueued = useRef(stats.grade_requested)

  // When a queued run finishes, the bad-trace list and project numbers are stale.
  useEffect(() => {
    if (wasQueued.current && !stats.grade_requested) {
      void queryClient.invalidateQueries({ queryKey: ['traces', projectId] })
      void queryClient.invalidateQueries({ queryKey: ['evals', 'overview'] })
    }
    wasQueued.current = stats.grade_requested
  }, [stats.grade_requested, projectId, queryClient])

  if (stats.grade_requested) {
    return (
      <span className="grade-now-status" role="status">
        Queued. The judge starts within a minute, this page updates when it is done.
      </span>
    )
  }
  if (stats.waiting === 0) {
    return null
  }
  return (
    <>
      <button
        type="button"
        className="text-button grade-now"
        onClick={() => gradeNow.mutate()}
        disabled={gradeNow.isPending}
      >
        {gradeNow.isPending ? 'Queuing...' : `Grade ${count(stats.waiting)} now`}
      </button>
      {gradeNow.isError ? (
        <span className="form-error grade-now-error" role="alert">
          Could not queue grading. Try again.
        </span>
      ) : null}
    </>
  )
}

function EvalFacts({ projectId, stats }: { projectId: string; stats: EvalStats }) {
  return (
    <>
      <dl className="project-facts eval-facts">
        <div className="fact">
          <dt>Graded</dt>
          <dd>{count(stats.graded)}</dd>
        </div>
        <div className="fact">
          <dt>Bad</dt>
          <dd className={stats.bad > 0 ? 'eval-bad' : undefined}>{count(stats.bad)}</dd>
        </div>
        <div className="fact">
          <dt>Bad rate</dt>
          <dd>{share(stats.bad, stats.graded)}</dd>
        </div>
        <div className="fact">
          <dt>Good</dt>
          <dd>{count(stats.good)}</dd>
        </div>
        <div className="fact">
          <dt>Waiting</dt>
          <dd>{count(stats.waiting)}</dd>
        </div>
      </dl>
      <p className="eval-facts-note">
        Waiting traces go to the judge once 500 pile up or the oldest has waited
        an hour. Failed calls are never graded.
      </p>
      <div className="grade-now-row">
        <GradeNow projectId={projectId} stats={stats} />
      </div>
    </>
  )
}

function RuleHits({ stats }: { stats: EvalStats }) {
  return (
    <section className="eval-section" aria-labelledby="rule-hits-title">
      <div className="section-head">
        <div>
          <h2 id="rule-hits-title" className="section-title">
            Rule hits
          </h2>
          <p className="section-sub">
            {stats.rules_graded === 0
              ? `Nothing has been graded with version ${stats.rules_version} of the rules yet.`
              : `How often each rule fired on the ${count(stats.rules_graded)} ${
                  stats.rules_graded === 1 ? 'trace' : 'traces'
                } graded with version ${stats.rules_version}.`}
          </p>
        </div>
      </div>

      {stats.rules_graded > 0 ? (
        <div className="table-wrap">
          <table className="rule-hits-table">
            <caption className="sr-only">Rule hits</caption>
            <thead>
              <tr>
                <th scope="col">Rule</th>
                <th scope="col">Fired</th>
                <th scope="col">Share of graded</th>
              </tr>
            </thead>
            <tbody>
              {stats.rules.map((rule) => {
                const percent = (rule.fired / stats.rules_graded) * 100
                return (
                  <tr key={rule.trigger}>
                    <td className="rule-hit-name">{rule.trigger}</td>
                    <td className="rule-hit-count">{count(rule.fired)}</td>
                    <td className="rule-hit-share">
                      <div className="rule-hit-bar">
                        <span className="rule-meter" aria-hidden="true">
                          <span
                            className="rule-meter-fill"
                            style={{ width: `${Math.min(percent, 100)}%` }}
                          />
                        </span>
                        <span className="rule-hit-percent">{percent.toFixed(1)}%</span>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  )
}

function BadTraces({ projectId }: { projectId: string }) {
  const traces = useInfiniteQuery(tracesQuery(projectId, badTraceFilters))
  const rows = traces.data?.pages.flatMap((page) => page.traces) ?? []

  return (
    <section className="eval-section" aria-labelledby="bad-traces-title">
      <div className="section-head">
        <div>
          <h2 id="bad-traces-title" className="section-title">
            Bad traces
          </h2>
          <p className="section-sub">
            Graded traces where at least one rule fired, newest first.
          </p>
        </div>
      </div>

      <div className="eval-section-body" aria-busy={traces.isFetching}>
        {traces.isError ? (
          <div className="inline-status" role="alert">
            <span>{storageMessage(traces.error, 'Bad traces')}</span>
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
            Reading bad traces...
          </p>
        ) : null}

        {traces.isSuccess && rows.length === 0 ? (
          <p className="eval-empty">No bad traces so far.</p>
        ) : null}

        {traces.isSuccess && rows.length > 0 ? (
          <>
            <TraceTable projectId={projectId} traces={rows} />
            <div className="traces-foot">
              <span>
                Showing {rows.length} bad {rows.length === 1 ? 'trace' : 'traces'}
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
      </div>
    </section>
  )
}

export function EvalProjectPage() {
  const params = useParams({ strict: false })
  const projectId = params.projectId ?? ''
  const project = useQuery({
    ...projectQuery(projectId),
    enabled: Boolean(projectId),
  })
  const triggers = useQuery({
    ...triggersQuery(projectId),
    enabled: Boolean(project.data),
  })
  const stats = useQuery({
    ...evalStatsQuery(projectId),
    enabled: Boolean(triggers.data),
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
      <div className="page">
        <div className="empty-state">
          <DecantMark className="empty-mark" />
          <h1 className="empty-title">
            {notFound ? 'Project not found.' : 'Project could not be read.'}
          </h1>
          <p className="empty-body">
            {notFound
              ? 'It may have been archived, or the link may be wrong.'
              : 'The project did not load. Try again, or go back to projects.'}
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
  const hasRules = Boolean(triggers.data)

  return (
    <div className="page eval-page">
      <header className="page-head">
        <div>
          <h1 className="page-title">Evals</h1>
          <p className="page-sub">
            {hasRules || triggers.isPending
              ? 'What the judge found in this project, and the rules it checks.'
              : 'Nothing is graded until this project has rules. Write the first ones below.'}
          </p>
        </div>
      </header>

      {hasRules ? (
        <div className="eval-summary" aria-busy={stats.isFetching}>
          {stats.isError ? (
            <div className="inline-status" role="alert">
              <span>{storageMessage(stats.error, 'Eval numbers')}</span>
              <button
                type="button"
                className="text-button"
                onClick={() => void stats.refetch()}
              >
                Try again
              </button>
            </div>
          ) : null}
          {stats.isPending ? (
            <p className="table-status" role="status">
              Reading eval numbers...
            </p>
          ) : null}
          {stats.isSuccess ? <EvalFacts projectId={data.id} stats={stats.data} /> : null}
        </div>
      ) : null}

      {hasRules && stats.isSuccess ? <RuleHits stats={stats.data} /> : null}
      {hasRules ? <BadTraces projectId={data.id} /> : null}

      <EvalRulesSection projectId={data.id} />
    </div>
  )
}
