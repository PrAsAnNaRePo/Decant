import { useState } from 'react'
import { Link, useParams } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import * as Dialog from '@radix-ui/react-dialog'
import { CreateApiKeyDialog } from '../components/CreateApiKeyDialog'
import { ProjectSettingsDialog } from '../components/ProjectSettingsDialog'
import { DecantMark, TrailingArrow } from '../components/Marks'
import { TraceTable } from '../components/TraceTable'
import { ApiError, type ApiKey, type TraceStats } from '../lib/api'
import {
  apiKeysQuery,
  projectQuery,
  recentTracesQuery,
  traceStatsQuery,
  useRevokeApiKey,
} from '../lib/queries'

const dateFormatter = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
})

const dateTimeFormatter = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

const numberFormatter = new Intl.NumberFormat('en-GB')

function countLabel(value: number, label: string) {
  return `${value} ${value === 1 ? label : `${label}s`}`
}

function latency(value: number | null) {
  return value === null ? '—' : `${numberFormatter.format(value)} ms`
}

function errorRate(stats: TraceStats) {
  return stats.trace_count === 0
    ? '—'
    : `${(stats.error_rate * 100).toFixed(1)}%`
}

export function ProjectPage() {
  const params = useParams({ strict: false })
  const projectId = params.projectId ?? ''
  const project = useQuery({
    ...projectQuery(projectId),
    enabled: Boolean(projectId),
  })
  const keys = useQuery({
    ...apiKeysQuery(projectId),
    enabled: Boolean(project.data),
  })
  const recentTraces = useQuery({
    ...recentTracesQuery(projectId),
    enabled: Boolean(project.data),
  })
  const traceStats = useQuery({
    ...traceStatsQuery(projectId),
    enabled: Boolean(project.data),
  })
  const revoke = useRevokeApiKey(projectId)
  const [keyDialogOpen, setKeyDialogOpen] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [keyToRevoke, setKeyToRevoke] = useState<ApiKey | null>(null)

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
  const keyRows = keys.data ?? []
  const activeKeys = keyRows.filter((key) => !key.revoked_at).length
  const revokedKeys = keyRows.length - activeKeys

  const confirmRevoke = () => {
    if (!keyToRevoke) {
      return
    }
    revoke.mutate(keyToRevoke.id, {
      onSuccess: () => {
        setKeyToRevoke(null)
      },
    })
  }

  return (
    <div className="page project-page">
      <header className="project-head">
        <div>
          <div className="project-title-line">
            <h1 className="project-title">{data.name}</h1>
            <span className="project-state">Active</span>
          </div>
          <div className="project-meta">
            <code>{data.slug}</code>
            <span>Created {dateFormatter.format(new Date(data.created_at))}</span>
          </div>
        </div>
        <button
          type="button"
          className="text-button"
          onClick={() => setSettingsOpen(true)}
        >
          Project settings
        </button>
      </header>

      <section className="project-overview" aria-label="Project overview">
        <dl className="project-facts">
          <div className="fact">
            <dt>Active keys</dt>
            <dd>
              {keys.isPending ? '...' : keys.isError ? '—' : activeKeys}
            </dd>
          </div>
          <div className="fact">
            <dt>Revoked</dt>
            <dd>
              {keys.isPending ? '...' : keys.isError ? '—' : revokedKeys}
            </dd>
          </div>
          <div className="fact">
            <dt>Gateway</dt>
            <dd className="fact-code">/v1/chat/completions</dd>
          </div>
        </dl>
        <p className="project-note">
          Create a key, then send <code>Authorization: Bearer &lt;key&gt;</code>{' '}
          to the gateway. Every call lands under this project.
        </p>
      </section>

      <section className="project-stats" aria-labelledby="trace-stats-title">
        <div className="section-head">
          <div>
            <h2 id="trace-stats-title" className="section-title">
              Trace health
            </h2>
            <p className="section-sub">
              Every call through this project, all time.
            </p>
          </div>
        </div>

        <div className="project-stats-body" aria-busy={traceStats.isFetching}>
          {traceStats.isError ? (
            <div className="inline-status" role="alert">
              <span>
                {traceStats.error instanceof ApiError &&
                traceStats.error.status === 503
                  ? 'Trace stats are unavailable. Try again in a moment.'
                  : 'Trace stats could not be read.'}
              </span>
              <button
                type="button"
                className="text-button"
                onClick={() => void traceStats.refetch()}
              >
                Try again
              </button>
            </div>
          ) : null}

          {traceStats.isPending ? (
            <p className="table-status" role="status">
              Reading trace stats...
            </p>
          ) : null}

          {!traceStats.isPending && !traceStats.isError && traceStats.data ? (
            <dl className="project-facts project-stats-facts">
              <div className="fact">
                <dt>Traces</dt>
                <dd>{numberFormatter.format(traceStats.data.trace_count)}</dd>
              </div>
              <div className="fact">
                <dt>Error rate</dt>
                <dd>{errorRate(traceStats.data)}</dd>
              </div>
              <div className="fact">
                <dt>p50 latency</dt>
                <dd>{latency(traceStats.data.p50_latency_ms)}</dd>
              </div>
              <div className="fact">
                <dt>p95 latency</dt>
                <dd>{latency(traceStats.data.p95_latency_ms)}</dd>
              </div>
              <div className="fact">
                <dt>Input tokens</dt>
                <dd>{numberFormatter.format(traceStats.data.input_tokens)}</dd>
              </div>
              <div className="fact">
                <dt>Output tokens</dt>
                <dd>{numberFormatter.format(traceStats.data.output_tokens)}</dd>
              </div>
            </dl>
          ) : null}
        </div>
      </section>

      <section className="project-traces" aria-labelledby="recent-traces-title">
        <div className="section-head">
          <div>
            <h2 id="recent-traces-title" className="section-title">
              Recent traces
            </h2>
            <p className="section-sub">
              The latest calls through this project's gateway.
            </p>
          </div>
          <Link
            to="/projects/$projectId/traces"
            params={{ projectId: data.id }}
            className="text-link"
          >
            All traces
            <TrailingArrow className="text-link-arrow" />
          </Link>
        </div>

        <div className="project-traces-body" aria-busy={recentTraces.isFetching}>
          {recentTraces.isError ? (
            <div className="inline-status" role="alert">
              <span>
                {recentTraces.error instanceof ApiError &&
                recentTraces.error.status === 503
                  ? 'Trace storage is unavailable. Try again in a moment.'
                  : 'Traces could not be read.'}
              </span>
              <button
                type="button"
                className="text-button"
                onClick={() => void recentTraces.refetch()}
              >
                Try again
              </button>
            </div>
          ) : null}

          {recentTraces.isPending ? (
            <p className="table-status" role="status">
              Reading traces...
            </p>
          ) : null}

          {!recentTraces.isPending &&
          !recentTraces.isError &&
          (recentTraces.data?.traces.length ?? 0) === 0 ? (
            <p className="project-traces-empty">
              Send a request through the gateway and it will land here.
            </p>
          ) : null}

          {!recentTraces.isPending &&
          !recentTraces.isError &&
          (recentTraces.data?.traces.length ?? 0) > 0 ? (
            <TraceTable
              projectId={data.id}
              traces={recentTraces.data?.traces ?? []}
              compact
            />
          ) : null}
        </div>
      </section>

      <section className="keys-section" aria-labelledby="keys-title">
        <div className="section-head">
          <div>
            <h2 id="keys-title" className="section-title">
              Gateway keys
            </h2>
            <p className="section-sub">
              Machine credentials for this project. Revoking one stops it
              immediately.
            </p>
          </div>
          <button
            type="button"
            className="button-primary"
            onClick={() => setKeyDialogOpen(true)}
          >
            Create key
          </button>
        </div>

        <div className="keys-body" aria-busy={keys.isFetching}>
          {keys.isError ? (
            <div className="inline-status" role="alert">
              <span>Keys could not be read.</span>
              <button
                type="button"
                className="text-button"
                onClick={() => void keys.refetch()}
              >
                Try again
              </button>
            </div>
          ) : null}

          {keys.isPending ? (
            <p className="table-status" role="status">
              Reading keys...
            </p>
          ) : null}

          {!keys.isPending && !keys.isError && keyRows.length === 0 ? (
            <div className="empty-state keys-empty">
              <h3 className="empty-title">No keys yet.</h3>
              <p className="empty-body">
                Create one to send traffic through the gateway.
              </p>
            </div>
          ) : null}

          {!keys.isPending && !keys.isError && keyRows.length > 0 ? (
            <div className="table-wrap">
              <table className="keys-table">
                <caption className="sr-only">Gateway keys</caption>
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col">Prefix</th>
                    <th scope="col">Created</th>
                    <th scope="col">Last used</th>
                    <th scope="col">Status</th>
                    <th scope="col">
                      <span className="sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {keyRows.map((key) => (
                    <tr key={key.id}>
                      <td className="key-name">{key.name}</td>
                      <td className="key-prefix">
                        <code>{key.key_prefix}...</code>
                      </td>
                      <td className="key-date">
                        {dateFormatter.format(new Date(key.created_at))}
                      </td>
                      <td className="key-date">
                        {key.last_used_at
                          ? dateTimeFormatter.format(new Date(key.last_used_at))
                          : 'Never'}
                      </td>
                      <td>
                        <span
                          className={
                            key.revoked_at
                              ? 'key-status is-revoked'
                              : 'key-status is-active'
                          }
                        >
                          {key.revoked_at ? 'Revoked' : 'Active'}
                        </span>
                      </td>
                      <td className="key-actions">
                        {!key.revoked_at ? (
                          <button
                            type="button"
                            className="text-button revoke-button"
                            aria-label={`Revoke ${key.name}`}
                            onClick={() => {
                              revoke.reset()
                              setKeyToRevoke(key)
                            }}
                          >
                            Revoke
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="keys-count">{countLabel(keyRows.length, 'key')}</p>
            </div>
          ) : null}
        </div>
      </section>

      <CreateApiKeyDialog
        open={keyDialogOpen}
        onOpenChange={setKeyDialogOpen}
        projectId={data.id}
      />
      {settingsOpen ? (
        <ProjectSettingsDialog
          open
          onOpenChange={setSettingsOpen}
          project={data}
        />
      ) : null}

      <Dialog.Root
        open={Boolean(keyToRevoke)}
        onOpenChange={(next) => {
          if (!next && revoke.isPending) {
            return
          }
          if (!next) {
            revoke.reset()
            setKeyToRevoke(null)
          }
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="dialog-overlay" />
          <Dialog.Content className="dialog-content">
            <div className="dialog-head">
              <div>
                <Dialog.Title className="dialog-title">Revoke key?</Dialog.Title>
                <Dialog.Description className="dialog-desc">
                  {keyToRevoke
                    ? `${keyToRevoke.name} (${keyToRevoke.key_prefix}...) will stop working immediately. This cannot be undone.`
                    : ''}
                </Dialog.Description>
              </div>
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="text-button"
                  disabled={revoke.isPending}
                >
                  Close
                </button>
              </Dialog.Close>
            </div>

            {revoke.isError ? (
              <p className="form-error" role="alert">
                Could not revoke the key. Try again.
              </p>
            ) : null}

            <div className="dialog-actions">
              <button
                type="button"
                className="button-danger"
                onClick={confirmRevoke}
                disabled={revoke.isPending}
              >
                {revoke.isPending ? 'Revoking...' : 'Revoke key'}
              </button>
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="text-button"
                  disabled={revoke.isPending}
                >
                  Cancel
                </button>
              </Dialog.Close>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  )
}
