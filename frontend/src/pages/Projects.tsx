import { useDeferredValue, useState } from 'react'
import { Link } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { CreateProjectDialog } from '../components/CreateProjectDialog'
import { DecantMark, TrailingArrow } from '../components/Marks'
import type { ProjectEvalSummary, ProjectSort } from '../lib/api'
import { evalOverviewQuery, projectsQuery } from '../lib/queries'

const dateFormatter = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
})

const numberFormatter = new Intl.NumberFormat('en-GB')

function JudgeCell({ summary }: { summary: ProjectEvalSummary | undefined }) {
  if (!summary) {
    return <span className="eval-muted">—</span>
  }
  if (summary.rules_version === null) {
    return <span className="eval-muted">No rules yet</span>
  }
  if (summary.graded === 0) {
    return <span className="eval-muted">Nothing graded yet</span>
  }
  return (
    <>
      <span className={summary.bad > 0 ? 'eval-bad' : undefined}>
        {numberFormatter.format(summary.bad)} bad
      </span>
      <span className="eval-muted">
        {' '}
        of {numberFormatter.format(summary.graded)}
      </span>
    </>
  )
}

export function ProjectsPage() {
  const [search, setSearch] = useState('')
  const [sort, setSort] = useState<ProjectSort>('created_at')
  const [dialogOpen, setDialogOpen] = useState(false)
  const deferredSearch = useDeferredValue(search)
  const projects = useQuery(projectsQuery(deferredSearch, sort))
  const rows = projects.data ?? []
  const evals = useQuery(evalOverviewQuery)
  const evalsById = new Map(evals.data?.map((row) => [row.id, row]))
  const count = rows.length
  const hasSearch = deferredSearch.trim().length > 0
  const countLabel = hasSearch
    ? `${count} ${count === 1 ? 'match' : 'matches'}`
    : `${count} ${count === 1 ? 'project' : 'projects'}`

  const openCreate = () => setDialogOpen(true)

  return (
    <div className="page projects-page">
      <header className="page-head">
        <div>
          <div className="title-line">
            <h1 className="page-title">Projects</h1>
            {projects.data ? (
              <span className="page-count">{countLabel}</span>
            ) : null}
          </div>
          <p className="page-sub">
            One project per task. Each keeps its own traces, evals and models.
          </p>
        </div>
        <button type="button" className="button-primary" onClick={openCreate}>
          New project
        </button>
      </header>

      <div className="projects-toolbar">
        <label className="search-field">
          <span className="sr-only">Search projects</span>
          <input
            className="input"
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search name or slug"
          />
        </label>

        <div className="sort-field">
          <label className="field-label" htmlFor="project-sort">
            Sort
          </label>
          <select
            id="project-sort"
            className="input select-input"
            value={sort}
            onChange={(event) => setSort(event.target.value as ProjectSort)}
          >
            <option value="created_at">Newest first</option>
            <option value="name">Name A to Z</option>
          </select>
        </div>
      </div>

      <section className="projects-body" aria-busy={projects.isFetching}>
        {projects.isError ? (
          <div className="inline-status" role="alert">
            <span>Projects could not be read.</span>
            <button
              type="button"
              className="text-button"
              onClick={() => void projects.refetch()}
            >
              Try again
            </button>
          </div>
        ) : null}

        {projects.isPending ? (
          <p className="table-status" role="status">
            Reading projects...
          </p>
        ) : null}

        {!projects.isPending && !projects.isError && rows.length === 0 ? (
          <div className="empty-state">
            <DecantMark className="empty-mark" />
            <h2 className="empty-title">
              {hasSearch ? 'No projects match that search.' : 'No projects yet.'}
            </h2>
            <p className="empty-body">
              {hasSearch
                ? 'Try a different name or slug.'
                : 'Create one to give your traces a home.'}
            </p>
            {hasSearch ? (
              <button
                type="button"
                className="text-button"
                onClick={() => setSearch('')}
              >
                Clear search
              </button>
            ) : (
              <button type="button" className="button-primary" onClick={openCreate}>
                Create the first project
              </button>
            )}
          </div>
        ) : null}

        {!projects.isPending && !projects.isError && rows.length > 0 ? (
          <div className="table-wrap">
            <table className="projects-table">
              <caption className="sr-only">Projects</caption>
              <thead>
                <tr>
                  <th scope="col">Project</th>
                  <th scope="col">Slug</th>
                  <th scope="col">Judge</th>
                  <th scope="col">Created</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((project) => (
                  <tr key={project.id}>
                    <td className="cell-name">
                      <Link
                        to="/projects/$projectId"
                        params={{ projectId: project.id }}
                        className="project-name-link"
                      >
                        {project.name}
                        <TrailingArrow className="project-name-arrow" />
                      </Link>
                    </td>
                    <td className="cell-slug">
                      <code>{project.slug}</code>
                    </td>
                    <td className="cell-judge">
                      <span className="cell-judge-label">Judge </span>
                      <JudgeCell summary={evalsById.get(project.id)} />
                    </td>
                    <td className="cell-date">
                      {dateFormatter.format(new Date(project.created_at))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>

      <CreateProjectDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        onCreated={() => {
          setSearch('')
          setSort('created_at')
        }}
      />
    </div>
  )
}
