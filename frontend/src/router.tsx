import {
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  redirect,
} from '@tanstack/react-router'
import { HomeShell, ProjectShell } from './components/AppShell'
import { ApiError } from './lib/api'
import { meQuery } from './lib/queries'
import { queryClient } from './lib/queryClient'
import { LoginPage } from './pages/Login'
import { DatasetsPage, NewDatasetPage } from './pages/Datasets'
import { EvalProjectPage } from './pages/Evals'
import { NotFoundPage } from './pages/NotFound'
import { ProjectPage } from './pages/Project'
import { ProjectsPage } from './pages/Projects'
import { RootError } from './pages/RootError'
import { TracePage } from './pages/Trace'
import { TracesPage } from './pages/Traces'

const rootRoute = createRootRoute({
  component: Outlet,
  notFoundComponent: NotFoundPage,
  errorComponent: RootError,
})

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: 'login',
  component: LoginPage,
  beforeLoad: async () => {
    try {
      await queryClient.ensureQueryData(meQuery)
    } catch {
      return
    }
    throw redirect({ to: '/projects' })
  },
})

const appRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: '_app',
  beforeLoad: async () => {
    try {
      const user = await queryClient.ensureQueryData(meQuery)
      return { user }
    } catch (error) {
      if (
        error instanceof ApiError &&
        (error.status === 401 || error.status === 403)
      ) {
        throw redirect({ to: '/login' })
      }
      throw error
    }
  },
  component: Outlet,
})

const homeRoute = createRoute({
  getParentRoute: () => appRoute,
  id: '_home',
  component: HomeShell,
})

const projectsRoute = createRoute({
  getParentRoute: () => homeRoute,
  path: 'projects',
  component: ProjectsPage,
})

const projectRoute = createRoute({
  getParentRoute: () => appRoute,
  path: 'projects/$projectId',
  component: ProjectShell,
})

const projectOverviewRoute = createRoute({
  getParentRoute: () => projectRoute,
  path: '/',
  component: ProjectPage,
})

const tracesRoute = createRoute({
  getParentRoute: () => projectRoute,
  path: 'traces',
  component: TracesPage,
})

const traceRoute = createRoute({
  getParentRoute: () => projectRoute,
  path: 'traces/$traceId',
  component: TracePage,
})

const evalsRoute = createRoute({
  getParentRoute: () => projectRoute,
  path: 'evals',
  component: EvalProjectPage,
})

const datasetsRoute = createRoute({
  getParentRoute: () => projectRoute,
  path: 'datasets',
  component: DatasetsPage,
})

const newDatasetRoute = createRoute({
  getParentRoute: () => projectRoute,
  path: 'datasets/new',
  component: NewDatasetPage,
})

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  beforeLoad: () => {
    throw redirect({ to: '/projects' })
  },
})

const routeTree = rootRoute.addChildren([
  loginRoute,
  indexRoute,
  appRoute.addChildren([
    homeRoute.addChildren([projectsRoute]),
    projectRoute.addChildren([
      projectOverviewRoute,
      tracesRoute,
      traceRoute,
      evalsRoute,
      datasetsRoute,
      newDatasetRoute,
    ]),
  ]),
])

export const router = createRouter({
  routeTree,
  defaultPreload: 'intent',
})

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router
  }
}
