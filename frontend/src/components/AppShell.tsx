import {
  Link,
  Outlet,
  useNavigate,
  useParams,
  useRouterState,
} from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { meQuery, projectsQuery, useLogout } from '../lib/queries'
import {
  BackArrow,
  DatasetsMark,
  EvalsMark,
  DecantMark,
  OverviewMark,
  TracesMark,
} from './Marks'

function Account() {
  const me = useQuery(meQuery)
  const logout = useLogout()
  const navigate = useNavigate()

  const signOut = () => {
    logout.mutate(undefined, {
      onSuccess: () => {
        void navigate({ to: '/login' })
      },
    })
  }

  return (
    <div className="account">
      <div className="account-user">
        <strong>{me.data?.name}</strong>
        <span>{me.data?.email}</span>
      </div>
      <button
        type="button"
        className="signout"
        onClick={signOut}
        disabled={logout.isPending}
      >
        {logout.isPending ? 'Signing out...' : 'Sign out'}
      </button>
      {logout.isError ? (
        <p className="account-error" role="alert">
          Could not sign out. Try again.
        </p>
      ) : null}
    </div>
  )
}

function SkipLink() {
  return (
    <a className="skip-link" href="#main">
      Skip to content
    </a>
  )
}

/** Outside a project: no sidebar, just the brand and the account. */
export function HomeShell() {
  return (
    <div className="home-shell">
      <SkipLink />
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/projects" className="brand brand-ink">
            <DecantMark className="brand-mark" />
            <span className="brand-word">Decant</span>
          </Link>
          <Account />
        </div>
      </header>
      <main className="main" id="main">
        <Outlet />
      </main>
    </div>
  )
}

const sections = [
  { to: '/projects/$projectId', label: 'Overview', Mark: OverviewMark, exact: true },
  { to: '/projects/$projectId/traces', label: 'Traces', Mark: TracesMark, exact: false },
  { to: '/projects/$projectId/evals', label: 'Evals', Mark: EvalsMark, exact: false },
  { to: '/projects/$projectId/datasets', label: 'Datasets', Mark: DatasetsMark, exact: false },
] as const

function ProjectSwitcher({ projectId }: { projectId: string }) {
  // Same key as the projects list, so the switcher is filled when arriving from it.
  const projects = useQuery(projectsQuery('', 'created_at'))
  const pathname = useRouterState({ select: (state) => state.location.pathname })
  const navigate = useNavigate()
  const rows = projects.data ?? []
  const known = rows.some((project) => project.id === projectId)

  // Keep the reader in the same section; a trace page falls back to the trace list.
  const switchTo = (nextId: string) => {
    const section = pathname.split('/')[3]
    const to =
      section === 'traces'
        ? '/projects/$projectId/traces'
        : section === 'evals'
          ? '/projects/$projectId/evals'
          : section === 'datasets'
            ? '/projects/$projectId/datasets'
            : '/projects/$projectId'
    void navigate({ to, params: { projectId: nextId } })
  }

  return (
    <div className="rail-project">
      <label className="rail-project-label" htmlFor="project-switcher">
        Project
      </label>
      <select
        id="project-switcher"
        className="rail-select"
        value={known ? projectId : ''}
        onChange={(event) => switchTo(event.target.value)}
        disabled={rows.length === 0}
      >
        {!known ? (
          <option value="" disabled>
            {projects.isPending ? 'Reading projects...' : 'Unknown project'}
          </option>
        ) : null}
        {rows.map((project) => (
          <option key={project.id} value={project.id}>
            {project.name}
          </option>
        ))}
      </select>
    </div>
  )
}

/** Inside a project: the sidebar lists the project's sections. */
export function ProjectShell() {
  const params = useParams({ strict: false })
  const projectId = params.projectId ?? ''

  return (
    <div className="shell">
      <SkipLink />
      <aside className="rail">
        <div className="rail-top">
          <Link to="/projects" className="brand brand-rail">
            <DecantMark className="brand-mark" />
            <span className="brand-word">Decant</span>
          </Link>
          <Link to="/projects" className="rail-back">
            <BackArrow className="rail-back-arrow" />
            All projects
          </Link>
        </div>

        <ProjectSwitcher projectId={projectId} />

        <nav className="rail-nav" aria-label="Project">
          {sections.map(({ to, label, Mark, exact }) => (
            <Link
              key={to}
              to={to}
              params={{ projectId }}
              className="nav-link"
              activeProps={{ className: 'nav-link is-active' }}
              activeOptions={{ exact }}
            >
              <Mark className="nav-mark" />
              <span>{label}</span>
            </Link>
          ))}
        </nav>

        <div className="rail-foot">
          <Account />
        </div>
      </aside>

      <main className="main" id="main">
        <Outlet />
      </main>
    </div>
  )
}
