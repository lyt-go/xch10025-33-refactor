/** 回收凭据与位置交接接口：在原资源 API 之外的增量归属层。 */
import { request } from './client'
import type {
  DispositionTodo,
  HandoffResult,
  RecyclingCredential,
  WorkflowList,
} from '@/data/types'

async function readJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  const raw = await response.text()
  const data = raw ? (JSON.parse(raw) as unknown) : null
  if (!response.ok) {
    const detail =
      data && typeof data === 'object' && 'detail' in data
        ? String((data as { detail: unknown }).detail)
        : `接口返回 ${response.status}`
    throw new Error(detail)
  }
  return data as T
}

export function listCredentials(params: { deviceId?: number } = {}): Promise<WorkflowList<RecyclingCredential>> {
  const query = new URLSearchParams()
  if (params.deviceId !== undefined) query.set('device_id', String(params.deviceId))
  const qs = query.toString()
  return readJson<WorkflowList<RecyclingCredential>>(
    `/api/workflow/credentials${qs ? `?${qs}` : ''}`,
  )
}

export function getCredential(id: number): Promise<RecyclingCredential> {
  return readJson<RecyclingCredential>(`/api/workflow/credentials/${id}`)
}

/** 从回收凭据把阻塞位置交接给位置详情；服务端按 (凭据, 位置) 幂等。 */
export function createHandoff(credentialId: number, locationId: number): Promise<HandoffResult> {
  return readJson<HandoffResult>(
    `/api/workflow/credentials/${credentialId}/handoff`,
    {
      method: 'POST',
      body: JSON.stringify({ location_id: locationId }),
    },
  )
}

export function listTodos(params: {
  credentialId?: number
  locationId?: number
  deviceCode?: string
  status?: string
} = {}): Promise<WorkflowList<DispositionTodo>> {
  const query = new URLSearchParams()
  if (params.credentialId !== undefined) query.set('credential_id', String(params.credentialId))
  if (params.locationId !== undefined) query.set('location_id', String(params.locationId))
  if (params.deviceCode) query.set('device_code', params.deviceCode)
  if (params.status) query.set('status', params.status)
  const qs = query.toString()
  return readJson<WorkflowList<DispositionTodo>>(`/api/workflow/todos${qs ? `?${qs}` : ''}`)
}
