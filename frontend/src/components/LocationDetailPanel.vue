<template>
  <div class="modal-backdrop detail-backdrop" data-testid="location-detail" @click.self="emit('close')">
    <div class="modal location-detail-modal" role="dialog" aria-label="位置异常详情">
      <header class="detail-head">
        <div class="detail-title">
          <h3>位置数据 #{{ locationId }} 详情</h3>
          <span
            v-if="entry"
            class="status-badge"
            :class="`status-${String(entry.status).replace(/\s/g, '-')}`"
            data-testid="detail-status"
          >{{ entry.status }}</span>
        </div>
        <button class="btn ghost" type="button" data-testid="close-location-detail" @click="emit('close')">
          关闭
        </button>
      </header>

      <div v-if="loading" class="empty-state">正在读取位置详情…</div>
      <p v-else-if="loadError" class="error-text" data-testid="detail-load-error">{{ loadError }}</p>

      <template v-else-if="entry">
        <dl class="detail-fields" data-testid="detail-fields">
          <div v-for="field in meta.fields" :key="field" class="detail-field">
            <dt>{{ field }}</dt>
            <dd :data-testid="`detail-field-${field}`">{{ entry[field] ?? '—' }}</dd>
          </div>
        </dl>

        <!-- 回收凭据来源：只有实际接手（生成待办）后才显示办理来源 -->
        <section
          v-if="credentialId != null"
          class="cred-source-card"
          :class="{ 'is-claimed': !!todo }"
          data-testid="credential-source"
        >
          <h4>回收凭据 {{ credential?.code ?? `RC-${credentialId}` }}</h4>
          <p class="cred-source-message" data-testid="detail-credential-receipt">
            原回执：{{ credential?.message ?? '凭据读取中…' }}
          </p>
          <div v-if="credential?.blockers?.length" class="detail-blocker-list">
            <span class="detail-blocker-label">当次记录的阻塞位置：</span>
            <span
              v-for="blocker in credential.blockers"
              :key="blocker.location_id"
              class="blocker-chip"
              :data-testid="`detail-blocker-${blocker.location_id}`"
            >
              {{ blocker.label }}
            </span>
          </div>

          <div v-if="!todo" class="handoff-area">
            <p class="handoff-hint" data-testid="handoff-hint">
              该位置来自回收凭据的阻塞清单。点击「接手办理」后，才会把这笔凭据交给本详情续办，
              并生成唯一一笔可提交的处置待办；刷新或在第二个标签重开不会重复生成。
            </p>
            <button
              class="btn primary"
              type="button"
              data-testid="handoff-confirm"
              :disabled="handoffBusy"
              @click="confirmHandoff"
            >
              {{ handoffBusy ? '交接确认中…' : '接手办理（确认交接）' }}
            </button>
            <p v-if="handoffError" class="error-text" data-testid="handoff-error">{{ handoffError }}</p>
          </div>

          <div v-else class="handoff-claimed" data-testid="handoff-claimed">
            <span
              class="source-tag source-tag-active"
              :data-testid="`handoff-source-${todo.id}`"
            >
              办理来源：{{ todo.credential_code }} · 处置待办 {{ todo.code }}
              （{{ todo.status === 'open' ? '可提交' : '已处置' }}）
            </span>
            <p v-if="handoffMessage" class="handoff-message" data-testid="handoff-message">
              {{ handoffMessage }}
            </p>
          </div>
        </section>

        <!-- 没有携带凭据直接打开详情时，若该位置已有交接待办也展示来源 -->
        <section v-else-if="existingTodo" class="cred-source-card is-claimed" data-testid="credential-source-existing">
          <span class="source-tag source-tag-active" :data-testid="`handoff-source-${existingTodo.id}`">
            办理来源：{{ existingTodo.credential_code }} · 处置待办 {{ existingTodo.code }}
            （{{ existingTodo.status === 'open' ? '可提交' : '已处置' }}）
          </span>
        </section>

        <!-- 异常处置：沿用位置记录原动作入口、原查询字段与服务端回执 -->
        <section class="disposition-card" data-testid="disposition-card">
          <h4>异常处置</h4>
          <label class="disposition-field">
            <span>处置动作（位置记录原动作）</span>
            <select v-model="dispositionAction" data-testid="disposition-action">
              <option v-for="actionName in meta.actions" :key="actionName" :value="actionName">
                {{ actionName }}
              </option>
            </select>
          </label>
          <label class="disposition-field">
            <span>异常说明 / 处置备注</span>
            <textarea
              v-model="remark"
              rows="3"
              data-testid="disposition-remark"
              placeholder="标注异常时需填写异常说明，将写入位置备注字段"
            ></textarea>
          </label>
          <div class="disposition-actions">
            <button
              class="btn primary"
              type="button"
              data-testid="submit-disposition"
              :disabled="submitting"
              @click="submitDisposition()"
            >
              {{ submitting ? '提交中…' : '提交处置' }}
            </button>
            <button
              v-for="actionName in meta.actions"
              :key="actionName"
              class="btn"
              type="button"
              :data-testid="`action-${entry.id}-${actionName}`"
              @click="submitDisposition(actionName)"
            >
              {{ actionName }}
            </button>
          </div>
          <p
            v-if="receipt"
            class="detail-receipt"
            :class="receipt.ok ? 'receipt-ok-text' : 'error-text'"
            data-testid="detail-receipt"
            :data-ok="String(receipt.ok)"
          >
            服务端回执：{{ receipt.message }}
          </p>
          <p v-if="submitError" class="error-text" data-testid="disposition-error">{{ submitError }}</p>
        </section>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { getEntry } from '@/api/backend-service'
import { getCredential } from '@/api/workflow'
import { useWorkflowStore } from '@/composables/useWorkflowStore'
import type {
  ActionResult,
  DispositionTodo,
  EntryRow,
  ModuleMeta,
  RecyclingCredential,
} from '@/data/types'

const props = defineProps<{
  locationId: number
  credentialId: number | null
  meta: ModuleMeta
  runAction: (
    action: string,
    row: EntryRow,
    options?: { remark?: string },
  ) => Promise<ActionResult | null>
}>()

const emit = defineEmits<{
  (event: 'close'): void
  (event: 'changed'): void
}>()

const workflow = useWorkflowStore()

const entry = ref<EntryRow | null>(null)
const credential = ref<RecyclingCredential | null>(null)
const todo = ref<DispositionTodo | null>(null)
const existingTodo = ref<DispositionTodo | null>(null)

const loading = ref(true)
const loadError = ref('')
const handoffBusy = ref(false)
const handoffError = ref('')
const handoffMessage = ref('')

const dispositionAction = ref('标注异常')
const remark = ref('')
const submitting = ref(false)
const receipt = ref<ActionResult | null>(null)
const submitError = ref('')

function syncTodoFromStore(): void {
  if (props.credentialId != null) {
    todo.value = workflow.todoForCredentialLocation(props.credentialId, props.locationId)
  } else {
    existingTodo.value = workflow.todosForLocation(props.locationId)[0] ?? null
  }
}

async function load(): Promise<void> {
  loading.value = true
  loadError.value = ''
  try {
    entry.value = await getEntry('location_record', props.locationId)
    if (!remark.value && entry.value['备注说明']) {
      remark.value = String(entry.value['备注说明'])
    }
    if (props.credentialId != null) {
      credential.value = await getCredential(props.credentialId)
    }
    await workflow.refreshTodos()
    syncTodoFromStore()
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : '位置详情读取失败'
  } finally {
    loading.value = false
  }
}

async function confirmHandoff(): Promise<void> {
  if (props.credentialId == null || handoffBusy.value) return
  handoffBusy.value = true
  handoffError.value = ''
  try {
    const result = await workflow.confirmHandoff(props.credentialId, props.locationId)
    todo.value = result.todo
    credential.value = result.credential
    handoffMessage.value = result.message
    emit('changed')
  } catch (error) {
    handoffError.value = error instanceof Error ? error.message : '交接确认失败'
  } finally {
    handoffBusy.value = false
  }
}

async function submitDisposition(actionName?: string): Promise<void> {
  if (!entry.value || submitting.value) return
  const action = actionName ?? dispositionAction.value
  submitting.value = true
  submitError.value = ''
  try {
    const result = await props.runAction(action, entry.value, { remark: remark.value })
    if (!result) {
      submitError.value = '处置请求未送达，请稍后重试'
      return
    }
    receipt.value = result
    if (result.ok) {
      await load()
      await workflow.refreshTodos()
      syncTodoFromStore()
      emit('changed')
    } else {
      submitError.value = result.message
    }
  } finally {
    submitting.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.detail-backdrop { z-index: 25; }
.location-detail-modal { width: min(760px, 100%); }
.detail-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 14px; }
.detail-title { display: flex; align-items: center; gap: 10px; }
.detail-title h3 { margin: 0; }
.detail-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 16px;
  margin: 0 0 14px;
  padding: 12px 14px;
  background: #f7faf7;
  border: 1px solid var(--border);
  border-radius: 8px;
}
.detail-field { margin: 0; display: flex; flex-direction: column; gap: 2px; }
.detail-field dt { font-size: 12px; color: var(--muted); }
.detail-field dd { margin: 0; font-size: 13px; word-break: break-all; }
.cred-source-card {
  border: 1px solid #bfd6c9;
  background: #f1f8f3;
  border-radius: 10px;
  padding: 14px 16px;
  margin-bottom: 14px;
}
.cred-source-card.is-claimed { border-color: #175849; background: #eaf5ee; }
.cred-source-card h4 { margin: 0 0 6px; color: #175849; font-size: 14px; }
.cred-source-message { margin: 4px 0 8px; font-size: 13px; }
.detail-blocker-list { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 10px; font-size: 12px; }
.detail-blocker-label { color: var(--muted); }
.blocker-chip {
  background: #fee2e2;
  color: #991b1b;
  border-radius: 10px;
  padding: 2px 10px;
  font-size: 12px;
  font-weight: 600;
}
.handoff-area { border-top: 1px dashed #bfd6c9; padding-top: 10px; }
.handoff-hint { font-size: 12px; color: #50665e; line-height: 1.7; margin: 0 0 10px; }
.handoff-claimed { border-top: 1px dashed #bfd6c9; padding-top: 10px; }
.source-tag {
  display: inline-block;
  font-size: 12px;
  border-radius: 10px;
  padding: 3px 10px;
  background: #e0e7ff;
  color: #3730a3;
  border: 1px solid #c7d2fe;
}
.source-tag-active { background: #dcfce7; color: #166534; border-color: #86efac; font-weight: 600; }
.handoff-message { font-size: 12px; color: #166534; margin: 8px 0 0; }
.disposition-card { border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; background: #fff; }
.disposition-card h4 { margin: 0 0 10px; font-size: 14px; }
.disposition-field { display: block; margin-bottom: 10px; }
.disposition-field span { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }
.disposition-field select,
.disposition-field textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 8px;
  font-size: 13px;
  font-family: inherit;
}
.disposition-actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.detail-receipt { margin: 10px 0 0; font-size: 13px; }
.receipt-ok-text { color: #166534; }
</style>
