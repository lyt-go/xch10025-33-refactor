<template>
  <div class="modal-backdrop cred-backdrop" data-testid="credential-panel" @click.self="emit('close')">
    <div class="modal cred-modal" role="dialog" aria-label="回收凭据">
      <header class="cred-head">
        <div>
          <h3>{{ deviceId != null ? `设备档案 #${deviceId} 的回收凭据` : '回收凭据簿' }}</h3>
          <p class="cred-sub">
            每次「回收设备」提交都会固化一笔凭据：保留当次服务端回执，以及当时拦住回收的具体位置异常；
            关闭标签页或重启界面后仍可回看。
          </p>
        </div>
        <button class="btn ghost" type="button" data-testid="credential-panel-close" @click="emit('close')">关闭</button>
      </header>

      <div v-if="loading" class="empty-state">正在读取回收凭据…</div>
      <p v-else-if="loadError" class="error-text" data-testid="credential-load-error">{{ loadError }}</p>
      <div v-else-if="!items.length" class="empty-state" data-testid="credential-empty">
        暂无回收凭据。在追踪设备行点击「回收设备」后，这里会留下当次回执。
      </div>

      <div v-else class="cred-list">
        <article
          v-for="cred in items"
          :key="cred.id"
          class="cred-card"
          :class="{ 'cred-focused': cred.id === focusId }"
          :data-testid="`credential-item-${cred.id}`"
          :data-ok="String(cred.ok)"
        >
          <header class="cred-card-head">
            <span class="cred-code" :data-testid="`credential-code-${cred.id}`">{{ cred.code }}</span>
            <span class="cred-seq">第 {{ cred.sequence }} 次回收</span>
            <span
              class="cred-result"
              :class="cred.ok ? 'result-ok' : 'result-blocked'"
              :data-testid="`credential-result-${cred.id}`"
            >
              {{ cred.ok ? '已办结' : '受阻未回收' }}
            </span>
            <span class="cred-time">{{ cred.created_at }}</span>
          </header>

          <p class="cred-device">
            设备：<strong>{{ cred.device_code }}</strong>
            <span class="cred-device-id">（设备档案 #{{ cred.device_id }}<template v-if="cred.device_type"> · {{ cred.device_type }}</template>）</span>
          </p>

          <p class="cred-receipt-text" :data-testid="`credential-receipt-${cred.id}`">
            服务端回执：{{ cred.message }}
          </p>

          <section v-if="cred.blockers.length" class="cred-blockers">
            <h5>当次阻塞的位置异常（{{ cred.blockers.length }}）</h5>
            <ul>
              <li
                v-for="blocker in cred.blockers"
                :key="blocker.location_id"
                class="cred-blocker"
                :data-testid="`credential-blocker-${cred.id}-${blocker.location_id}`"
              >
                <div class="blocker-head">
                  <span class="blocker-loc-no" :data-testid="`blocker-location-${blocker.location_id}`">
                    {{ blocker.label }}（位置编号 {{ blocker.location_code }}）
                  </span>
                  <span class="blocker-status" :class="blocker.status === '异常数据' ? 'status-abnormal' : ''">
                    {{ blocker.status }}
                  </span>
                </div>
                <div class="blocker-meta">
                  {{ blocker.device_code }} · {{ blocker.recorded_at || '时间未知' }} ·
                  {{ blocker.longitude_latitude || '坐标未知' }} · 移动速度 {{ blocker.movement_speed || '—' }}
                </div>
                <p class="blocker-reason">原拒绝说明：{{ blocker.reason }}</p>
                <p v-if="blocker.note" class="blocker-note">异常说明：{{ blocker.note }}</p>
                <div class="blocker-actions">
                  <a
                    class="btn primary link-btn"
                    :href="detailHref(blocker.location_id, cred.id)"
                    :data-testid="`open-blocker-${cred.id}-${blocker.location_id}`"
                  >
                    打开待处理位置
                  </a>
                  <a
                    class="btn link-btn"
                    :href="detailHref(blocker.location_id, cred.id)"
                    target="_blank"
                    rel="noopener"
                    :data-testid="`open-blocker-newtab-${cred.id}-${blocker.location_id}`"
                  >
                    在第二个标签打开
                  </a>
                </div>
              </li>
            </ul>
          </section>
          <p v-else class="cred-no-blocker">本次回收没有阻塞位置，回执为办结结果。</p>
        </article>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

import { listCredentials } from '@/api/workflow'
import { useWorkflowStore } from '@/composables/useWorkflowStore'
import type { RecyclingCredential } from '@/data/types'

const props = defineProps<{
  deviceId: number | null
  focusId: number | null
}>()

const emit = defineEmits<{ (event: 'close'): void }>()

const workflow = useWorkflowStore()
const items = ref<RecyclingCredential[]>([])
const loading = ref(true)
const loadError = ref('')

function detailHref(locationId: number, credentialId: number): string {
  return `/location_record?detail=${locationId}&credential=${credentialId}`
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const result = await listCredentials(props.deviceId === null ? {} : { deviceId: props.deviceId })
    items.value = result.items
    for (const credential of result.items) workflow.upsertCredential(credential)
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : '回收凭据读取失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(() => [props.deviceId, props.focusId], load)
</script>

<style scoped>
.cred-backdrop { z-index: 30; }
.cred-modal { width: min(860px, 100%); }
.cred-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 12px; }
.cred-head h3 { margin: 0 0 6px; }
.cred-sub { margin: 0; color: var(--muted); font-size: 12px; line-height: 1.6; }
.cred-list { display: flex; flex-direction: column; gap: 12px; }
.cred-card { border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; background: #fbfdfb; }
.cred-focused { border-color: #1f6feb; box-shadow: 0 0 0 2px rgb(31 111 235 / 18%); }
.cred-card-head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }
.cred-code { font-weight: 700; color: #175849; font-size: 14px; }
.cred-seq { font-size: 12px; color: var(--muted); background: #eef2f0; border-radius: 10px; padding: 1px 8px; }
.cred-result { font-size: 12px; border-radius: 10px; padding: 2px 10px; font-weight: 600; }
.result-blocked { background: #fee2e2; color: #991b1b; }
.result-ok { background: #dcfce7; color: #166534; }
.cred-time { margin-left: auto; font-size: 12px; color: var(--muted); }
.cred-device { margin: 4px 0; font-size: 13px; }
.cred-device-id { color: var(--muted); font-size: 12px; }
.cred-receipt-text { margin: 6px 0; font-size: 13px; background: #fff; border-left: 3px solid #b42318; padding: 8px 10px; border-radius: 4px; }
.cred-card[data-ok='true'] .cred-receipt-text { border-left-color: #16a34a; }
.cred-blockers h5 { margin: 10px 0 6px; font-size: 13px; }
.cred-blockers ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.cred-blocker { border: 1px dashed #d8a7a7; background: #fff7f7; border-radius: 8px; padding: 10px 12px; }
.blocker-head { display: flex; justify-content: space-between; gap: 8px; align-items: center; }
.blocker-loc-no { font-weight: 600; font-size: 13px; color: #991b1b; }
.blocker-status { font-size: 12px; color: #92400e; background: #fef3c7; border-radius: 10px; padding: 1px 8px; }
.blocker-status.status-abnormal { background: #fee2e2; color: #991b1b; }
.blocker-meta { font-size: 12px; color: var(--muted); margin: 4px 0; }
.blocker-reason { font-size: 13px; margin: 4px 0; }
.blocker-note { font-size: 12px; color: #50665e; margin: 4px 0; }
.blocker-actions { display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
.link-btn { text-decoration: none; display: inline-block; font-size: 13px; }
.cred-no-blocker { font-size: 12px; color: var(--muted); margin: 6px 0 0; }
</style>
