import axios from 'axios'

const api = axios.create({ baseURL: '/api' })

// Capability APIs
export const capabilityApi = {
  list: () => api.get('/capabilities'),
  get: (id: string) => api.get(`/capabilities/${id}`),
  create: (data: unknown) => api.post('/capabilities', data),
  update: (id: string, data: unknown) => api.put(`/capabilities/${id}`, data),
  delete: (id: string) => api.delete(`/capabilities/${id}`),
  import: (data: unknown[]) => api.post('/capabilities/import', data),
  export: () => api.get('/capabilities/export'),
  summary: () => api.get('/capabilities/summary'),
  sampleBlueTactics: (count: number = 8) => api.get('/capabilities/sample-blue-tactics', { params: { count } }),
  generateWithUnifiedBlue: (name: string, description: string = '', blueCount: number = 8) =>
    api.post('/capabilities/generate-with-unified-blue', null, { params: { name, description, blue_count: blueCount } }),
}

// Phase Blue Tactics APIs (shared blue tactics per kill chain phase)
export const phaseBlueTacticsApi = {
  list: () => api.get<{ phases: Record<string, string[]> }>('/phase-blue-tactics'),
  update: (phase: string, blueTactics: string[]) =>
    api.put(`/phase-blue-tactics/${phase}`, { blue_tactics: blueTactics }),
  bulkUpdate: (phases: Record<string, string[]>) =>
    api.put('/phase-blue-tactics', { phases }),
  sample: (count: number = 8) =>
    api.post<{ phases: Record<string, string[]>; count_per_phase: number }>('/phase-blue-tactics/sample', null, { params: { count } }),
}

// Tactics APIs
export const tacticsApi = {
  list: (phase?: string) => api.get('/tactics', { params: phase ? { phase } : {} }),
  get: (id: string) => api.get(`/tactics/${id}`),
  create: (data: unknown) => api.post('/tactics', data),
  update: (id: string, data: unknown) => api.put(`/tactics/${id}`, data),
  delete: (id: string) => api.delete(`/tactics/${id}`),
  import: (data: unknown[]) => api.post('/tactics/import', data),
  export: () => api.get('/tactics/export'),
  exportExcel: (phase: string) => api.get('/tactics/export-excel', {
    params: { phase },
    responseType: 'blob',
  }),
  importExcelUpload: (file: File, phase: string) => {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/tactics/import-excel-upload', formData, {
      params: { phase },
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  versions: (id: string) => api.get(`/tactics/${id}/versions`),
  restore: (id: string, ver: number) => api.post(`/tactics/${id}/restore/${ver}`),
  excelFolders: () => api.get('/tactics/excel-folders'),
  importExcelFolder: (folder: string) => api.post('/tactics/import-excel-folder', null, { params: { folder } }),
  options: (phase: string) => api.get<{ red_tactics: string[]; blue_tactics: string[] }>('/tactics/options', { params: { phase } }),
}

// CPT APIs
export const cptApi = {
  list: () => api.get('/cpt'),
  get: (id: string) => api.get(`/cpt/${id}`),
  create: (data: unknown) => api.post('/cpt', data),
  update: (id: string, data: unknown) => api.put(`/cpt/${id}`, data),
  delete: (id: string) => api.delete(`/cpt/${id}`),
  import: (data: unknown[]) => api.post('/cpt/import', data),
  export: () => api.get('/cpt/export'),
  versions: (id: string) => api.get(`/cpt/${id}/versions`),
  restore: (id: string, ver: number) => api.post(`/cpt/${id}/restore/${ver}`),
  exportExcel: (id: string) => api.get(`/cpt/${id}/export-excel`, { responseType: 'blob' }),
  importExcelUpload: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/cpt/import-excel-upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  excelFiles: () => api.get('/cpt/excel-files'),
  importExcelFolder: (filename?: string) =>
    api.post('/cpt/import-excel-folder', null, { params: filename ? { filename } : {} }),
}

// Scenario APIs
export const scenarioApi = {
  list: () => api.get('/scenarios'),
  get: (id: string) => api.get(`/scenarios/${id}`),
  create: (data: unknown) => api.post('/scenarios', data),
  update: (id: string, data: unknown) => api.put(`/scenarios/${id}`, data),
  delete: (id: string) => api.delete(`/scenarios/${id}`),
}

// Solve APIs
export const solveApi = {
  solve: (algorithmId: string, params: unknown) => api.post(`/solve/${algorithmId}`, { params }),
  algorithms: () => api.get('/algorithms'),
}

// Bayesian APIs
export const bayesianApi = {
  solve: (scenarioId: string) => api.post('/bayesian/solve', { scenario_id: scenarioId }),
  iterate: (data: unknown) => api.post('/bayesian/iterate', data),
  iterations: (scenarioId: string) => api.get(`/bayesian/iterations/${scenarioId}`),
  exportKillChains: (scenarioId: string, topN: number, filename?: string) =>
    api.post('/bayesian/export-kill-chains', { scenario_id: scenarioId, top_n: topN, filename }),
}

// Bayesian Learning APIs
export const bayesianLearningApi = {
  sources: () => api.get('/bayesian-learning/sources'),
  importPreview: (data: { source: string; file_name?: string }) =>
    api.post('/bayesian-learning/import-preview', data),
  applyUpdate: (data: { source: string; file_name?: string }) =>
    api.post('/bayesian-learning/apply-update', data),
  iterate: (data: {
    scenario_id: string
    source: string
    file_name?: string
    learning_rate?: number
    inference_mode?: string
    evidence_strength?: number
  }) => api.post('/bayesian-learning/iterate', data),
  computeInference: (data: {
    scenario_id: string
    source: string
    file_name?: string
    learning_rate?: number
    inference_mode?: string
    evidence_strength?: number
  }) => api.post('/bayesian-learning/compute-inference', data),
  persistUpdate: (data: {
    scenario_id: string
    source: string
    file_name?: string
    learning_rate?: number
    save_tactics: boolean
    save_cpt: boolean
    inference_mode?: string
    evidence_strength?: number
  }) => api.post('/bayesian-learning/persist-update', data),
  history: (scenarioId: string) => api.get(`/bayesian-learning/history/${scenarioId}`),
  rollback: (data: { scenario_id: string; round_number: number }) =>
    api.post('/bayesian-learning/rollback', data),
}

// RL APIs
export const rlApi = {
  train: (data: {
    scenario_id: string; source?: string; file_name?: string;
    num_episodes?: number; learning_rate?: number; discount_factor?: number;
    epsilon_start?: number; epsilon_end?: number; epsilon_decay?: number
  }) => api.post('/rl/train', data),
  trainStreamUrl: '/api/rl/train-stream',
  continueTrain: (data: { session_id: number; additional_episodes?: number }) =>
    api.post('/rl/continue', data),
  predict: (sessionId: number) => api.get(`/rl/predict/${sessionId}`),
  sessions: (scenarioId: string) => api.get(`/rl/sessions/${scenarioId}`),
  session: (sessionId: number) => api.get(`/rl/session/${sessionId}`),
  deleteSession: (sessionId: number) => api.delete(`/rl/session/${sessionId}`),
  compare: (sessionId: number) => api.get(`/rl/compare/${sessionId}`),
  // Feature A: 训练数据选择
  dataSources: () => api.get('/rl/data-sources'),
  dataPreview: (data: { source: string; file_name?: string }) =>
    api.post('/rl/data-preview', data),
  // Feature B: 参数管理
  updateSessionMeta: (id: number, data: {
    session_name?: string; description?: string; tags?: string[]; is_bookmarked?: boolean
  }) => api.patch(`/rl/session/${id}/meta`, data),
  exportSession: (id: number) => api.get(`/rl/session/${id}/export`),
  importSession: (data: unknown) => api.post('/rl/import', data),
  compareSessions: (sessionIds: number[]) =>
    api.post('/rl/compare-sessions', { session_ids: sessionIds }),
  // Feature C: 算法代码
  readCode: () => api.get('/rl/code'),
  writeCode: (content: string) => api.put('/rl/code', { content }),
}

// Source Code APIs
export const sourceApi = {
  tree: () => api.get('/source/tree'),
  read: (path: string) => api.get('/source/read', { params: { path } }),
  write: (path: string, content: string) => api.put('/source/write', { path, content }),
}

// Upload APIs
export const uploadApi = {
  list: (scenarioId: string, phase: string) =>
    api.get(`/uploads/${scenarioId}/${phase}`),
  upload: (scenarioId: string, phase: string, files: File[]) => {
    const formData = new FormData()
    files.forEach(f => formData.append('files', f))
    return api.post(`/uploads/${scenarioId}/${phase}`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  delete: (imageId: string) => api.delete(`/uploads/${imageId}`),
}
