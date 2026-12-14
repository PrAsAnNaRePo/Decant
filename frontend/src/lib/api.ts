export type User = {
  id: string
  email: string
  name: string
}

export type Project = {
  id: string
  name: string
  slug: string
  created_at: string
}

export type ProjectSort = 'created_at' | 'name'

export type ApiKey = {
  id: string
  name: string
  key_prefix: string
  created_by: string | null
  created_at: string
  expires_at: string | null
  last_used_at: string | null
  revoked_at: string | null
}

export type CreateApiKeyResponse = {
  key: string
  api_key: ApiKey
}

export type TraceSummary = {
  id: string
  created_at: string
  provider: string
  endpoint: string
  model: string
  stream: boolean
  status: number
  error: string
  latency_ms: number
  ttft_ms: number | null
  input_tokens: number | null
  output_tokens: number | null
  cached_tokens: number | null
  client_disconnected: boolean
  eval?: TraceEval | null
}

export type FiredTrigger = {
  trigger: string
  score: number
}

export type TraceEval = {
  label: 'good' | 'bad'
  trigger_version: number
  fired: FiredTrigger[]
}

export type JudgeInput = 'output' | 'input_output'

export type TriggerSet = {
  id: string
  version: number
  judge_input: JudgeInput
  triggers: string[]
  created_at: string
}

export type RuleStat = {
  trigger: string
  fired: number
}

export type EvalStats = {
  graded: number
  good: number
  bad: number
  waiting: number
  rules_version: number | null
  rules_graded: number
  rules: RuleStat[]
  grade_requested: boolean
}

export type ProjectEvalSummary = {
  id: string
  name: string
  slug: string
  rules_version: number | null
  rules_count: number
  graded: number
  bad: number
}

export const triggerLimits = { minLength: 3, maxLength: 300, maxCount: 15 }

export type TraceRequest = {
  config: Record<string, unknown>
  messages: unknown[]
}

export type TraceDetail = {
  trace: TraceSummary
  request: TraceRequest | null
  response: unknown | null
  payload_available: boolean
}

export type TraceListResponse = {
  traces: TraceSummary[]
  next_cursor: string | null
}

export type TraceStats = {
  trace_count: number
  error_count: number
  error_rate: number
  p50_latency_ms: number | null
  p95_latency_ms: number | null
  input_tokens: number
  output_tokens: number
  cached_tokens: number
}

export type TraceFilters = {
  limit?: number
  cursor?: string
  endpoint?: string
  provider?: string
  model?: string
  status?: number
  errors_only?: boolean
  since?: string
  until?: string
  eval_label?: 'good' | 'bad'
}

export type DatasetSummary = {
  available: number
  bad_excluded: number
  conversations: number
  train: number
  test: number
  good: number
  ungraded: number
  train_tokens: number
  max_seq: number
  p95_seq: number
  avg_turns: number
}

export type Dataset = {
  id: string
  name: string
  since: string | null
  until: string | null
  include_ungraded: boolean
  size: number
  test_fraction: number
  summary: DatasetSummary
  created_at: string
}

export type DatasetSpec = {
  since?: string
  until?: string
  include_ungraded: boolean
  size?: number
  test_fraction: number
}

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export const slugPattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/

export function toSlug(value: string) {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(`/api/v1${path}`, {
    ...init,
    credentials: 'include',
    headers,
  })

  if (response.status === 204) {
    return undefined as T
  }

  const payload = (await response.json().catch(() => null)) as { detail?: string } | null

  if (!response.ok) {
    throw new ApiError(response.status, payload?.detail ?? 'Request failed')
  }

  return payload as T
}

async function login(input: { email: string; password: string }): Promise<User> {
  const data = await request<{ user: User }>('/auth/login', {
    method: 'POST',
    body: JSON.stringify(input),
  })
  return data.user
}

async function me(): Promise<User> {
  const data = await request<{ user: User }>('/auth/me')
  return data.user
}

async function logout(): Promise<void> {
  await request<void>('/auth/logout', { method: 'POST' })
}

async function listProjects(input: {
  search?: string
  sort?: ProjectSort
}): Promise<Project[]> {
  const params = new URLSearchParams()
  if (input.search?.trim()) {
    params.set('search', input.search.trim())
  }
  params.set('sort', input.sort ?? 'created_at')

  const data = await request<{ projects: Project[] }>(`/projects?${params}`)
  return data.projects
}

async function createProject(input: {
  name: string
  slug?: string
}): Promise<Project> {
  return request<Project>('/projects', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

async function getProject(projectId: string): Promise<Project> {
  return request<Project>(`/projects/${projectId}`)
}

async function updateProject(
  projectId: string,
  input: { name?: string; slug?: string },
): Promise<Project> {
  return request<Project>(`/projects/${projectId}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

async function archiveProject(projectId: string): Promise<void> {
  await request<void>(`/projects/${projectId}`, { method: 'DELETE' })
}

async function listApiKeys(projectId: string): Promise<ApiKey[]> {
  const data = await request<{ keys: ApiKey[] }>(
    `/projects/${projectId}/keys`,
  )
  return data.keys
}

async function createApiKey(
  projectId: string,
  input: { name: string },
): Promise<CreateApiKeyResponse> {
  return request<CreateApiKeyResponse>(`/projects/${projectId}/keys`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

async function revokeApiKey(keyId: string): Promise<void> {
  await request<void>(`/keys/${keyId}`, { method: 'DELETE' })
}

async function listTraces(
  projectId: string,
  input: TraceFilters = {},
): Promise<TraceListResponse> {
  const params = new URLSearchParams()
  params.set('limit', String(input.limit ?? 50))
  if (input.cursor) {
    params.set('cursor', input.cursor)
  }
  if (input.endpoint) {
    params.set('endpoint', input.endpoint)
  }
  if (input.provider) {
    params.set('provider', input.provider)
  }
  if (input.model) {
    params.set('model', input.model)
  }
  if (input.status !== undefined) {
    params.set('status', String(input.status))
  }
  if (input.errors_only) {
    params.set('errors_only', 'true')
  }
  if (input.since) {
    params.set('since', input.since)
  }
  if (input.until) {
    params.set('until', input.until)
  }
  if (input.eval_label) {
    params.set('eval_label', input.eval_label)
  }

  return request<TraceListResponse>(
    `/projects/${projectId}/traces?${params.toString()}`,
  )
}

async function getTraceStats(
  projectId: string,
  input: Pick<TraceFilters, 'since' | 'until'> = {},
): Promise<TraceStats> {
  const params = new URLSearchParams()
  if (input.since) {
    params.set('since', input.since)
  }
  if (input.until) {
    params.set('until', input.until)
  }
  const query = params.toString()
  return request<TraceStats>(
    `/projects/${projectId}/traces/stats${query ? `?${query}` : ''}`,
  )
}

async function getTrace(
  projectId: string,
  traceId: string,
): Promise<TraceDetail> {
  return request<TraceDetail>(
    `/projects/${projectId}/traces/${traceId}`,
  )
}

async function getTriggers(projectId: string): Promise<TriggerSet | null> {
  const data = await request<{ trigger_set: TriggerSet | null }>(
    `/projects/${projectId}/eval/triggers`,
  )
  return data.trigger_set
}

async function saveTriggers(
  projectId: string,
  input: { judge_input: JudgeInput; triggers: string[] },
): Promise<TriggerSet> {
  return request<TriggerSet>(`/projects/${projectId}/eval/triggers`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

async function listDatasets(projectId: string): Promise<Dataset[]> {
  const data = await request<{ datasets: Dataset[] }>(`/projects/${projectId}/datasets`)
  return data.datasets
}

async function previewDataset(projectId: string, spec: DatasetSpec): Promise<DatasetSummary> {
  return request<DatasetSummary>(`/projects/${projectId}/datasets/preview`, {
    method: 'POST',
    body: JSON.stringify(spec),
  })
}

async function createDataset(
  projectId: string,
  input: DatasetSpec & { name: string },
): Promise<Dataset> {
  return request<Dataset>(`/projects/${projectId}/datasets`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

async function getEvalOverview(): Promise<ProjectEvalSummary[]> {
  const data = await request<{ projects: ProjectEvalSummary[] }>('/evals')
  return data.projects
}

async function getEvalStats(projectId: string): Promise<EvalStats> {
  return request<EvalStats>(`/projects/${projectId}/eval/stats`)
}

async function requestGrading(projectId: string): Promise<void> {
  await request(`/projects/${projectId}/eval/grade-now`, { method: 'POST' })
}

export const api = {
  login,
  me,
  logout,
  listProjects,
  createProject,
  getProject,
  updateProject,
  archiveProject,
  listApiKeys,
  createApiKey,
  revokeApiKey,
  listTraces,
  getTrace,
  getTraceStats,
  getTriggers,
  saveTriggers,
  getEvalOverview,
  getEvalStats,
  requestGrading,
  listDatasets,
  previewDataset,
  createDataset,
}
