import {
  infiniteQueryOptions,
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'
import {
  api,
  type DatasetSpec,
  type JudgeInput,
  type ProjectSort,
  type TraceFilters,
  type User,
} from './api'

export const meQuery = queryOptions({
  queryKey: ['me'],
  queryFn: api.me,
  retry: false,
  staleTime: 30_000,
})

export function projectsQuery(search: string, sort: ProjectSort) {
  return queryOptions({
    queryKey: ['projects', search, sort],
    queryFn: () => api.listProjects({ search, sort }),
    placeholderData: keepPreviousData,
    staleTime: 10_000,
  })
}

export function projectQuery(projectId: string) {
  return queryOptions({
    queryKey: ['project', projectId],
    queryFn: () => api.getProject(projectId),
    staleTime: 10_000,
  })
}

export function apiKeysQuery(projectId: string) {
  return queryOptions({
    queryKey: ['keys', projectId],
    queryFn: () => api.listApiKeys(projectId),
    staleTime: 10_000,
  })
}

export function tracesQuery(projectId: string, filters: TraceFilters) {
  return infiniteQueryOptions({
    queryKey: ['traces', projectId, filters],
    queryFn: ({ pageParam }) =>
      api.listTraces(projectId, { ...filters, cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    staleTime: 5_000,
  })
}

export function recentTracesQuery(projectId: string) {
  return queryOptions({
    queryKey: ['traces', projectId, { recent: true }],
    queryFn: () => api.listTraces(projectId, { limit: 5 }),
    staleTime: 10_000,
  })
}

export function traceStatsQuery(projectId: string) {
  return queryOptions({
    queryKey: ['traces', projectId, { stats: true }],
    queryFn: () => api.getTraceStats(projectId),
    staleTime: 10_000,
  })
}

export function traceQuery(projectId: string, traceId: string) {
  return queryOptions({
    queryKey: ['trace', projectId, traceId],
    queryFn: () => api.getTrace(projectId, traceId),
    staleTime: 10_000,
  })
}

export function useLogin() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: api.login,
    onSuccess: (user: User) => {
      queryClient.setQueryData(meQuery.queryKey, user)
    },
  })
}

export function useLogout() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: api.logout,
    onSuccess: () => {
      queryClient.clear()
    },
  })
}

export function useCreateProject() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: api.createProject,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
  })
}

export function useUpdateProject(projectId: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: { name?: string; slug?: string }) =>
      api.updateProject(projectId, input),
    onSuccess: (project) => {
      queryClient.setQueryData(projectQuery(projectId).queryKey, project)
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
  })
}

export function useArchiveProject(projectId: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => api.archiveProject(projectId),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: projectQuery(projectId).queryKey })
      queryClient.removeQueries({ queryKey: ['keys', projectId] })
      queryClient.removeQueries({ queryKey: ['traces', projectId] })
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
  })
}

export function useCreateApiKey(projectId: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: { name: string }) => api.createApiKey(projectId, input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['keys', projectId] })
    },
  })
}

export function useRevokeApiKey(projectId: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (keyId: string) => api.revokeApiKey(keyId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['keys', projectId] })
    },
  })
}

export function triggersQuery(projectId: string) {
  return queryOptions({
    queryKey: ['triggers', projectId],
    queryFn: () => api.getTriggers(projectId),
    staleTime: 10_000,
  })
}

export function useSaveTriggers(projectId: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: { judge_input: JudgeInput; triggers: string[] }) =>
      api.saveTriggers(projectId, input),
    onSuccess: (triggerSet) => {
      queryClient.setQueryData(triggersQuery(projectId).queryKey, triggerSet)
      void queryClient.invalidateQueries({ queryKey: ['evals'] })
    },
  })
}

export const evalOverviewQuery = queryOptions({
  queryKey: ['evals', 'overview'],
  queryFn: api.getEvalOverview,
  staleTime: 10_000,
})

export function evalStatsQuery(projectId: string) {
  return queryOptions({
    queryKey: ['evals', 'stats', projectId],
    queryFn: () => api.getEvalStats(projectId),
    staleTime: 10_000,
    // While a "grade now" is queued or running, check back until it lands.
    refetchInterval: (query) => (query.state.data?.grade_requested ? 5000 : false),
  })
}

export function useGradeNow(projectId: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => api.requestGrading(projectId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: evalStatsQuery(projectId).queryKey })
    },
  })
}

export function datasetsQuery(projectId: string) {
  return queryOptions({
    queryKey: ['datasets', projectId],
    queryFn: () => api.listDatasets(projectId),
    staleTime: 10_000,
  })
}

export function datasetPreviewQuery(projectId: string, spec: DatasetSpec) {
  return queryOptions({
    queryKey: ['datasets', projectId, 'preview', spec],
    queryFn: () => api.previewDataset(projectId, spec),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  })
}

export function useCreateDataset(projectId: string) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (input: DatasetSpec & { name: string }) => api.createDataset(projectId, input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['datasets', projectId] })
    },
  })
}
