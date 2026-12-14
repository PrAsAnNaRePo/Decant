import { useEffect, useState, type CSSProperties, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { DownloadMark, DecantMark } from '../components/Marks'
import { ApiError, type Dataset, type DatasetSpec, type DatasetSummary } from '../lib/api'
import { datasetPreviewQuery, datasetsQuery, useCreateDataset } from '../lib/queries'
import { endOfDay, startOfDay } from '../lib/dates'

const numberFormatter = new Intl.NumberFormat('en-GB')
const compactFormatter = new Intl.NumberFormat('en-GB', {
  notation: 'compact',
  maximumFractionDigits: 1,
})
const dateFormatter = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
})

function count(value: number) {
  return numberFormatter.format(value)
}

function storageMessage(error: unknown, what: string) {
  return error instanceof ApiError && error.status === 503
    ? 'Trace storage is unavailable. Try again in a moment.'
    : `${what} could not be read.`
}

function DatasetRow({ projectId, dataset }: { projectId: string; dataset: Dataset }) {
  const { summary } = dataset
  // A plain link: the browser downloads the file and sends the login cookie itself.
  const exportUrl = (split: 'train' | 'test') =>
    `/api/v1/projects/${projectId}/datasets/${dataset.id}/export?split=${split}`
  return (
    <tr>
      <td className="dataset-name">{dataset.name}</td>
      <td className="dataset-num">
        <span className="dataset-num-label">Conversations </span>
        {count(summary.conversations)}
      </td>
      <td className="dataset-num">
        <span className="dataset-num-label">Train / test </span>
        {count(summary.train)}
        <span className="dataset-muted"> / {count(summary.test)}</span>
      </td>
      <td className="dataset-num">
        <span className="dataset-num-label">Training tokens </span>
        {compactFormatter.format(summary.train_tokens)}
      </td>
      <td className="dataset-num">
        <span className="dataset-num-label">Longest </span>
        {count(summary.max_seq)}
      </td>
      <td className="dataset-date">{dateFormatter.format(new Date(dataset.created_at))}</td>
      <td className="dataset-export">
        <a
          className="export-link"
          href={exportUrl('train')}
          download
          aria-label={`Download the train split of ${dataset.name} as JSONL`}
        >
          <DownloadMark className="export-mark" />
          Train
        </a>
        <a
          className="export-link"
          href={exportUrl('test')}
          download
          aria-label={`Download the test split of ${dataset.name} as JSONL`}
        >
          <DownloadMark className="export-mark" />
          Test
        </a>
      </td>
    </tr>
  )
}

export function DatasetsPage() {
  const params = useParams({ strict: false })
  const projectId = params.projectId ?? ''
  const datasets = useQuery({ ...datasetsQuery(projectId), enabled: Boolean(projectId) })
  const rows = datasets.data ?? []

  return (
    <div className="page datasets-page">
      <header className="page-head">
        <div>
          <div className="title-line">
            <h1 className="page-title">Datasets</h1>
            {datasets.data ? (
              <span className="page-count">
                {rows.length} {rows.length === 1 ? 'dataset' : 'datasets'}
              </span>
            ) : null}
          </div>
          <p className="page-sub">
            Fixed sets of conversations to train a smaller model on, each with a
            held-out test split.
          </p>
        </div>
        <Link
          to="/projects/$projectId/datasets/new"
          params={{ projectId }}
          className="button-primary"
        >
          New dataset
        </Link>
      </header>

      <section className="datasets-body" aria-busy={datasets.isFetching}>
        {datasets.isError ? (
          <div className="inline-status" role="alert">
            <span>{storageMessage(datasets.error, 'Datasets')}</span>
            <button
              type="button"
              className="text-button"
              onClick={() => void datasets.refetch()}
            >
              Try again
            </button>
          </div>
        ) : null}

        {datasets.isPending ? (
          <p className="table-status" role="status">
            Reading datasets...
          </p>
        ) : null}

        {datasets.isSuccess && rows.length === 0 ? (
          <div className="empty-state">
            <DecantMark className="empty-mark" />
            <h2 className="empty-title">No datasets yet.</h2>
            <p className="empty-body">
              Build one from this project's graded conversations.
            </p>
            <Link
              to="/projects/$projectId/datasets/new"
              params={{ projectId }}
              className="button-primary"
            >
              Create the first dataset
            </Link>
          </div>
        ) : null}

        {datasets.isSuccess && rows.length > 0 ? (
          <div className="table-wrap">
            <table className="datasets-table">
              <caption className="sr-only">Datasets</caption>
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Conversations</th>
                  <th scope="col">Train / test</th>
                  <th scope="col">Training tokens</th>
                  <th scope="col">Longest</th>
                  <th scope="col">Created</th>
                  <th scope="col">Download</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((dataset) => (
                  <DatasetRow key={dataset.id} projectId={projectId} dataset={dataset} />
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>
    </div>
  )
}

function useDebounced<T>(value: T, delay = 300) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])
  return debounced
}

function Ledger({ summary }: { summary: DatasetSummary }) {
  const rows: [string, string][] = [
    ['Conversations', count(summary.conversations)],
    ['Train', count(summary.train)],
    ['Test', count(summary.test)],
    ['Training tokens', count(summary.train_tokens)],
    ['Longest conversation', `${count(summary.max_seq)} tokens`],
    ['95% are under', `${count(summary.p95_seq)} tokens`],
    ['Average turns', summary.avg_turns.toFixed(1)],
  ]
  return (
    <>
      <dl className="ledger-rows">
        {rows.map(([label, value]) => (
          <div className="ledger-row" key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <p className="ledger-note">
        {count(summary.good)} graded good
        {summary.ungraded > 0 ? `, ${count(summary.ungraded)} not graded` : ''}.
        {summary.bad_excluded > 0
          ? ` ${count(summary.bad_excluded)} bad ${
              summary.bad_excluded === 1 ? 'conversation' : 'conversations'
            } left out.`
          : ''}{' '}
        Token counts are estimates from the original model.
      </p>
    </>
  )
}

export function NewDatasetPage() {
  const params = useParams({ strict: false })
  const projectId = params.projectId ?? ''
  const navigate = useNavigate()
  const create = useCreateDataset(projectId)

  const [name, setName] = useState('')
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')
  const [includeUngraded, setIncludeUngraded] = useState(false)
  const [sizeText, setSizeText] = useState('')
  const [trainPercent, setTrainPercent] = useState(90)
  const [submitted, setSubmitted] = useState(false)

  const size = Number(sizeText)
  const sizeValid = sizeText === '' || (Number.isInteger(size) && size >= 1)
  const rangeValid = !since || !until || since <= until
  const spec: DatasetSpec = {
    include_ungraded: includeUngraded,
    test_fraction: (100 - trainPercent) / 100,
    ...(since ? { since: startOfDay(since) } : {}),
    ...(until ? { until: endOfDay(until) } : {}),
    ...(sizeText !== '' && sizeValid ? { size } : {}),
  }
  const debouncedSpec = useDebounced(spec)
  const preview = useQuery({
    ...datasetPreviewQuery(projectId, debouncedSpec),
    enabled: Boolean(projectId) && rangeValid,
  })
  const summary = preview.data
  const settling = JSON.stringify(spec) !== JSON.stringify(debouncedSpec) || preview.isFetching

  const nameError = submitted && !name.trim() ? 'Give the dataset a name.' : null
  const sizeError = !sizeValid
    ? 'Enter a whole number, or leave it empty to use all.'
    : summary && sizeText !== '' && size > summary.available
      ? `Only ${count(summary.available)} conversations match.`
      : null
  const blocker = !rangeValid
    ? 'The start date is after the end date.'
    : summary && summary.available === 0
      ? 'No conversations match. Widen the dates or include ungraded ones.'
      : summary && (summary.train === 0 || summary.test === 0)
        ? 'Too few conversations to fill both train and test.'
        : null
  const createError =
    create.error instanceof ApiError && (create.error.status === 409 || create.error.status === 422)
      ? create.error.status === 409
        ? 'A dataset with this name already exists.'
        : create.error.message
      : create.error
        ? 'The dataset could not be created. Try again.'
        : null

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setSubmitted(true)
    if (!name.trim() || sizeError || blocker || !summary) {
      return
    }
    create.mutate(
      { ...spec, name: name.trim() },
      {
        onSuccess: () => {
          void navigate({ to: '/projects/$projectId/datasets', params: { projectId } })
        },
      },
    )
  }

  const splitStyle = { '--split': `${trainPercent}` } as CSSProperties

  return (
    <div className="page new-dataset-page">
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/projects/$projectId/datasets" params={{ projectId }}>
          Datasets
        </Link>
        <span className="crumb-sep" aria-hidden="true">
          /
        </span>
        <span aria-current="page">New dataset</span>
      </nav>

      <header className="page-head dataset-head">
        <div>
          <h1 className="page-title">New dataset</h1>
          <p className="page-sub">
            Choose which conversations to train on. Each conversation is the
            full exchange, up to its last reply.
          </p>
        </div>
      </header>

      <form className="dataset-form" onSubmit={submit} noValidate>
        <div className="dataset-fields">
          <div className="field">
            <label className="field-label" htmlFor="dataset-name">
              Name
            </label>
            <input
              id="dataset-name"
              className="input"
              value={name}
              maxLength={255}
              onChange={(event) => setName(event.target.value)}
              placeholder="support-v1"
              aria-invalid={Boolean(nameError)}
              aria-describedby={nameError ? 'dataset-name-error' : undefined}
            />
            {nameError ? (
              <p className="form-error" id="dataset-name-error" role="alert">
                {nameError}
              </p>
            ) : null}
          </div>

          <fieldset className="dataset-group">
            <legend className="dataset-group-title">Conversations</legend>
            <div className="dataset-dates">
              <div className="field">
                <label className="field-label" htmlFor="dataset-since">
                  From
                </label>
                <input
                  id="dataset-since"
                  className="input input-date"
                  type="date"
                  value={since}
                  onChange={(event) => setSince(event.target.value)}
                />
              </div>
              <div className="field">
                <label className="field-label" htmlFor="dataset-until">
                  To
                </label>
                <input
                  id="dataset-until"
                  className="input input-date"
                  type="date"
                  value={until}
                  onChange={(event) => setUntil(event.target.value)}
                />
              </div>
            </div>
            <p className="field-help">Leave both empty to use every day.</p>

            <label className="dataset-check">
              <input
                type="checkbox"
                checked={includeUngraded}
                onChange={(event) => setIncludeUngraded(event.target.checked)}
              />
              <span>
                <span className="dataset-check-label">Include ungraded conversations</span>
                <span className="dataset-check-help">
                  The judge has not checked these. Bad ones are always left out.
                </span>
              </span>
            </label>
          </fieldset>

          <div className="field">
            <label className="field-label" htmlFor="dataset-size">
              How many to use
            </label>
            <div className="dataset-size">
              <input
                id="dataset-size"
                className="input dataset-size-input"
                inputMode="numeric"
                value={sizeText}
                onChange={(event) => setSizeText(event.target.value.replace(/[^\d]/g, ''))}
                placeholder={summary ? count(summary.available) : ''}
                aria-invalid={Boolean(sizeError)}
                aria-describedby="dataset-size-help"
              />
              <span className="dataset-size-of">
                {summary ? `of ${count(summary.available)} that match` : 'Counting...'}
              </span>
            </div>
            {sizeError ? (
              <p className="form-error" id="dataset-size-help" role="alert">
                {sizeError}
              </p>
            ) : (
              <p className="field-help" id="dataset-size-help">
                Empty uses all of them. A smaller number takes a fixed random sample.
              </p>
            )}
          </div>

          <div className="field">
            <div className="split-head">
              <label className="field-label" htmlFor="dataset-split">
                Train and test split
              </label>
              <span className="split-value">
                {trainPercent}% train, {100 - trainPercent}% test
              </span>
            </div>
            <input
              id="dataset-split"
              className="split-range"
              type="range"
              min={0}
              max={100}
              step={5}
              value={trainPercent}
              style={splitStyle}
              onChange={(event) =>
                setTrainPercent(Math.min(95, Math.max(50, Number(event.target.value))))
              }
              aria-valuetext={`${trainPercent}% train, ${100 - trainPercent}% test`}
              aria-describedby="dataset-split-help"
            />
            <div className="split-ends" aria-hidden="true">
              <span>Train</span>
              <span>Test</span>
            </div>
            <p className="field-help" id="dataset-split-help">
              The test split is held out. The finished model is scored on it before
              it can replace the original. Test can be 5% to 50%.
            </p>
          </div>
        </div>

        <aside className="dataset-ledger" aria-labelledby="ledger-title" aria-busy={settling}>
          <div className="ledger-head">
            <h2 id="ledger-title" className="ledger-title">
              What you will get
            </h2>
            {summary && settling ? (
              <span className="ledger-updating" role="status">
                Updating...
              </span>
            ) : null}
          </div>

          {preview.isError ? (
            <div className="inline-status" role="alert">
              <span>{storageMessage(preview.error, 'The summary')}</span>
              <button
                type="button"
                className="text-button"
                onClick={() => void preview.refetch()}
              >
                Try again
              </button>
            </div>
          ) : null}
          {!summary && !preview.isError && rangeValid ? (
            <p className="table-status" role="status">
              Counting conversations...
            </p>
          ) : null}
          {summary ? <Ledger summary={summary} /> : null}

          {blocker ? (
            <p className="form-error ledger-message" role="alert">
              {blocker}
            </p>
          ) : null}
          {createError ? (
            <p className="form-error ledger-message" role="alert">
              {createError}
            </p>
          ) : null}

          <button
            type="submit"
            className="button-primary ledger-submit"
            disabled={create.isPending || Boolean(blocker) || !summary}
          >
            {create.isPending ? 'Creating...' : 'Create dataset'}
          </button>
        </aside>
      </form>
    </div>
  )
}
