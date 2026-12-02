/**
 * 回收凭据 / 处置待办的跨组件共享状态。
 *
 * 模块级单例：工作台在模块切换时会重建 useWorkbench 实例，
 * 但凭据与待办的归属状态在当前标签内保持一致；
 * 跨标签通过 BroadcastChannel 触发重新拉取，服务端 sqlite 是最终事实源。
 */
import { ref } from 'vue'

import { createHandoff as apiCreateHandoff, listCredentials, listTodos } from '@/api/workflow'
import type { DispositionTodo, RecyclingCredential } from '@/data/types'

const credentials = ref<RecyclingCredential[]>([])
const todos = ref<DispositionTodo[]>([])
const ready = ref(false)

let inflight: Promise<void> | null = null

const channel: BroadcastChannel | null =
  typeof BroadcastChannel !== 'undefined'
    ? new BroadcastChannel('workbench-workflow')
    : null

if (channel) {
  channel.addEventListener('message', (event: MessageEvent) => {
    if (event.data?.type === 'workflow-changed') {
      void refreshAll()
    }
  })
}

function notifyOtherTabs(): void {
  channel?.postMessage({ type: 'workflow-changed' })
}

function upsertCredential(credential: RecyclingCredential): void {
  const index = credentials.value.findIndex((item) => item.id === credential.id)
  if (index >= 0) credentials.value[index] = credential
  else credentials.value.push(credential)
}

function upsertTodo(todo: DispositionTodo): void {
  const index = todos.value.findIndex((item) => item.id === todo.id)
  if (index >= 0) todos.value[index] = todo
  else todos.value.push(todo)
}

async function refreshCredentials(deviceId?: number): Promise<RecyclingCredential[]> {
  const result = await listCredentials(deviceId === undefined ? {} : { deviceId })
  if (deviceId === undefined) {
    credentials.value = result.items
  } else {
    const kept = credentials.value.filter((item) => item.device_id !== deviceId)
    credentials.value = [...kept, ...result.items].sort((a, b) => a.id - b.id)
  }
  return result.items
}

async function refreshTodos(): Promise<DispositionTodo[]> {
  const result = await listTodos()
  todos.value = result.items
  return result.items
}

function refreshAll(): Promise<void> {
  if (inflight) return inflight
  inflight = Promise.all([refreshCredentials(), refreshTodos()])
    .then(() => {
      ready.value = true
    })
    .catch(() => {
      // 工作流状态加载失败不应阻塞主列表；面板打开时会自行重试。
    })
    .finally(() => {
      inflight = null
    })
  return inflight
}

function todosForLocation(locationId: number): DispositionTodo[] {
  return todos.value
    .filter((todo) => todo.location_id === locationId)
    .sort((a, b) => b.id - a.id)
}

function todoForCredentialLocation(
  credentialId: number,
  locationId: number,
): DispositionTodo | null {
  return (
    todos.value.find(
      (todo) =>
        todo.credential_id === credentialId && todo.location_id === locationId,
    ) ?? null
  )
}

async function confirmHandoff(
  credentialId: number,
  locationId: number,
): Promise<{ todo: DispositionTodo; credential: RecyclingCredential; created: boolean; message: string }> {
  const result = await apiCreateHandoff(credentialId, locationId)
  upsertCredential(result.credential)
  upsertTodo(result.todo)
  notifyOtherTabs()
  return result
}

export function useWorkflowStore() {
  return {
    credentials,
    todos,
    ready,
    refreshAll,
    refreshCredentials,
    refreshTodos,
    upsertCredential,
    upsertTodo,
    todosForLocation,
    todoForCredentialLocation,
    confirmHandoff,
    notifyOtherTabs,
  }
}
