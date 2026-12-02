/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | null
  credential?: RecyclingCredential | null
  blockers?: BlockerSnapshot[] | null
}

/** 回收当次快照的阻塞位置（服务端按当次回收固化，不随后续处理变化）。 */
export type BlockerSnapshot = {
  location_id: number
  location_code: string
  label: string
  device_code: string
  status: string
  reason: string
  note?: string
  longitude_latitude?: string
  altitude?: string
  movement_speed?: string
  recorded_at?: string
  data_source?: string
}

/** 回收凭据：一次「回收设备」提交的持久回执。 */
export type RecyclingCredential = {
  id: number
  code: string
  kind: 'recycling_attempt'
  module: string
  action: string
  device_id: number
  device_code: string
  device_type?: string
  sequence: number
  ok: boolean
  message: string
  device_status?: string
  blockers: BlockerSnapshot[]
  created_at: string
}

/** 凭据交接后生成的唯一处置待办。 */
export type DispositionTodo = {
  id: number
  code: string
  kind: 'disposition_todo'
  credential_id: number
  credential_code: string
  device_id: number
  device_code: string
  location_id: number
  location_code: string
  location_label: string
  status: 'open' | 'disposed' | 'done'
  created_at: string
  disposition: { action: string; remark?: string; message: string; at: string } | null
}

export type WorkflowList<T> = {
  items: T[]
  total: number
}

export type HandoffResult = {
  ok: boolean
  message: string
  created: boolean
  todo: DispositionTodo
  credential: RecyclingCredential
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
