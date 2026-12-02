<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <select v-model="currentRole" class="role-select">
          <option value="">全部角色</option>
          <option v-for="r in availableRoles" :key="r" :value="r">{{ r }}</option>
        </select>
        <button
          v-if="meta.key === 'tracking_device'"
          class="btn"
          data-testid="credential-book-open"
          type="button"
          @click="openCredentialBook"
        >
          回收凭据簿
        </button>
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate" :disabled="!canCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows" :disabled="rows.length === 0">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <!-- 动作回执区：只归属动作（含回收凭据），与列表查询加载反馈分开 -->
    <div
      v-if="latestReceipt"
      class="receipt-banner"
      :class="latestReceipt.ok ? 'receipt-ok' : 'receipt-fail'"
      data-testid="action-receipt"
      :data-ok="String(latestReceipt.ok)"
    >
      <span class="receipt-icon" aria-hidden="true">{{ latestReceipt.ok ? '✓' : '!' }}</span>
      <div class="receipt-body">
        <span class="receipt-action">{{ latestReceipt.action }} · 记录 #{{ latestReceipt.rowId }}</span>
        <span class="receipt-message" data-testid="action-receipt-message">{{ latestReceipt.message }}</span>
        <button
          v-if="latestReceipt.credential"
          class="link receipt-cred-link"
          type="button"
          :data-testid="`receipt-credential-${latestReceipt.credential.id}`"
          @click="openCredential(latestReceipt.credential)"
        >
          查看回收凭据 {{ latestReceipt.credential.code }}
        </button>
      </div>
      <button
        class="receipt-close"
        type="button"
        aria-label="关闭回执"
        data-testid="receipt-close"
        @click="dismissReceipt(latestReceipt.uid)"
      >×</button>
    </div>

    <!-- 数据链路导航 -->
    <div v-if="crossRefs.length" class="link-nav">
      <span class="link-nav-label">数据链路：</span>
      <template v-for="(ref, i) in crossRefs" :key="ref.module">
        <span v-if="i > 0" class="link-arrow">→</span>
        <a :href="`#/${ref.module}`" class="link-tag">{{ ref.label }}</a>
      </template>
    </div>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item" :class="{ 'legend-active': item.count > 0 }">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <label class="filter-item">
        <span>状态筛选</span>
        <select v-model="filters.status" data-testid="filter-status">
          <option value="">全部状态</option>
          <option v-for="s in meta.statuses" :key="s" :value="s">{{ s }}</option>
        </select>
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>跨模块引用</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`"
            :data-status="String(row.status)" :class="{ 'row-abnormal': row.abnormal, 'row-pending': row.pending }">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>
            <span class="status-badge" :class="`status-${String(row.status).replace(/\s/g,'-')}`">
              {{ row.status }}
            </span>
            <span
              v-for="todo in workflow.todosForLocation(Number(row.id))"
              :key="todo.id"
              class="source-tag"
              :class="{ 'source-tag-done': todo.status !== 'open' }"
              :data-testid="`source-tag-${row.id}`"
              :data-todo-id="todo.id"
              :title="`回收凭据 ${todo.credential_code} 的交接${todo.status === 'open' ? '待提交处置' : '已处置'}`"
            >
              办理来源：{{ todo.credential_code }}<template v-if="todo.status !== 'open'">·已处置</template>
            </span>
          </td>
          <td class="cross-refs">
            <span v-if="getRowRefs(row).length" class="ref-count" @click="toggleRowRefs(row)">
              {{ getRowRefs(row).length }}个关联
            </span>
            <span v-else class="no-ref">—</span>
          </td>
          <td class="row-actions">
            <button
              v-if="meta.key === 'location_record'"
              class="link row-detail-link"
              type="button"
              :data-testid="`location-detail-btn-${row.id}`"
              @click="openLocationDetail(row)"
            >
              详情
            </button>
            <button
              v-if="meta.key === 'tracking_device'"
              class="link cred-row-link"
              type="button"
              :data-testid="`recycling-credential-${row.id}`"
              @click="openDeviceCredentials(row)"
            >
              回收凭据
            </button>
            <button
              v-for="action in getAvailableActions(row)"
              :key="action"
              class="link"
              :class="{ 'action-warn': isWarnAction(action), 'action-disabled': isActionDisabled(action, row) }"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              :disabled="isActionDisabled(action, row)"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 3" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <!-- 登记表单 -->
    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}
            <template v-if="createWarnings[field]">
              <span class="field-warn">{{ createWarnings[field] }}</span>
            </template>
          </span>
          <input
            v-model="createValues[field]"
            :data-testid="`create-${field}`"
            :required="meta.fields.slice(0, 3).includes(field)"
            @input="onFieldChange(field)"
          />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 跨模块引用详情面板 -->
    <div v-if="expandedRow" class="ref-panel">
      <h4>{{ meta.entity }} {{ expandedRow.id }} 的跨模块关联</h4>
      <div v-if="getRowRefs(expandedRow).length" class="ref-grid">
        <div v-for="ref in getRowRefs(expandedRow)" :key="ref.module + ref.id" class="ref-card">
          <span class="ref-module">{{ ref.module }}</span>
          <span>#{{ ref.id }}</span>
          <span class="ref-status">{{ ref.status }}</span>
        </div>
      </div>
      <p v-else class="empty-state">暂无跨模块关联</p>
      <button class="btn" @click="expandedRow = null">关闭</button>
    </div>

    <!-- 位置详情：可携带回收凭据接手续办同一位置异常 -->
    <LocationDetailPanel
      v-if="detailId !== null"
      :key="`location-detail-${detailId}-${detailCredentialId ?? 'direct'}`"
      :location-id="detailId"
      :credential-id="detailCredentialId"
      :meta="meta"
      :run-action="runAction"
      @close="closeLocationDetail"
      @changed="reload"
    />

    <!-- 回收凭据簿 / 单设备凭据 -->
    <CredentialPanel
      v-if="credPanelOpen"
      :device-id="credPanelDeviceId"
      :focus-id="credPanelFocusId"
      @close="closeCredentialPanel"
    />

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text" data-testid="list-error">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { availableRoles, useWorkbench } from '@/composables/useWorkbench'
import CredentialPanel from '@/components/CredentialPanel.vue'
import LocationDetailPanel from '@/components/LocationDetailPanel.vue'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const route = useRoute()
const router = useRouter()
const {
  meta, rows, total, errorMessage, filters, filterFields, showCreate, creating,
  createValues, createWarnings, expandedRow, currentRole, canCreate, crossRefs,
  stats, statusSummary, getRowRefs, toggleRowRefs, getAvailableActions,
  isWarnAction, isActionDisabled, onFieldChange, resetFilters, exportRows,
  openCreate, submitCreate, runAction, reload,
  latestReceipt, dismissReceipt,
  credPanelOpen, credPanelDeviceId, credPanelFocusId,
  openCredentialBook, openDeviceCredentials, openCredential, closeCredentialPanel,
  workflow,
} = useWorkbench(() => props.moduleKey)

// 位置详情由查询参数驱动：?detail=<位置id>&credential=<回收凭据id>
// 同路径下 query 变化不会重建本组件（App 以 $route.path 为 key），
// 因此位置台自己的筛选条件与未提交内容不会被凭据流程覆盖。
const detailId = ref<number | null>(null)
const detailCredentialId = ref<number | null>(null)

function parseId(value: unknown): number | null {
  if (value === undefined || value === null || value === '') return null
  const parsed = Number(Array.isArray(value) ? value[0] : value)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null
}

function syncRouteQuery(): void {
  detailId.value = parseId(route.query.detail)
  detailCredentialId.value = parseId(route.query.credential)
  // 设备页支持 ?credential=<id> 直接重开原回收凭据。
  if (
    meta.value.key === 'tracking_device'
    && detailCredentialId.value !== null
    && detailId.value === null
  ) {
    openCredential(detailCredentialId.value)
  }
}

watch(() => route.query, syncRouteQuery, { immediate: true })

function openLocationDetail(row: EntryRow): void {
  void router.push({ query: { detail: String(row.id) } })
}

function closeLocationDetail(): void {
  detailId.value = null
  detailCredentialId.value = null
  void router.replace({ query: {} })
}
</script>

<style scoped>
.link-nav {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 8px 0 12px;
  font-size: 13px;
}
.link-nav-label { color: #50665e; }
.link-arrow { color: #94a3b8; }
.link-tag {
  background: #e6ede7;
  padding: 2px 8px;
  border-radius: 4px;
  color: #175849;
  text-decoration: none;
  font-size: 12px;
}
.link-tag:hover { background: #dce9cc; }
.role-select {
  padding: 6px 10px;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  font-size: 13px;
}
.status-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 500;
}
.status-badge.status-已入库, .status-badge.status-信号正常, .status-badge.status-已归档,
.status-badge.status-已审核, .status-badge.status-已报到, .status-badge.status-已确认,
.status-badge.status-已康复, .status-badge.status-已放归, .status-badge.status-已发表,
.status-badge.status-已引用, .status-badge.status-已签发, .status-badge.status-已发布 {
  background: #dcfce7; color: #166534;
}
.status-badge.status-待登记, .status-badge.status-待部署, .status-badge.status-待调查,
.status-badge.status-待普查, .status-badge.status-待救护, .status-badge.status-待采集,
.status-badge.status-待填写, .status-badge.status-待整理, .status-badge.status-待评估,
.status-badge.status-待更新, .status-badge.status-待补充, .status-badge.status-待标注,
.status-badge.status-待复核, .status-badge.status-待分析, .status-badge.status-待立项,
.status-badge.status-待绘制 {
  background: #fef3c7; color: #92400e;
}
.status-badge.status-异常数据, .status-badge.status-需复查, .status-badge.status-需重查,
.status-badge.status-需跟进, .status-badge.status-需更新, .status-badge.status-待维修,
.status-badge.status-待更新 {
  background: #fee2e2; color: #991b1b;
}
.row-abnormal { background: #fff5f5; }
.row-pending { background: #fffbeb; }
.cross-refs { min-width: 6em; }
.ref-count {
  color: #1f6feb;
  cursor: pointer;
  font-size: 12px;
  border-bottom: 1px dashed #1f6feb;
}
.no-ref { color: #94a3b8; }
.ref-panel {
  margin: 12px 0;
  padding: 16px;
  background: #fff;
  border: 1px solid #d8dee6;
  border-radius: 8px;
}
.ref-panel h4 { margin: 0 0 10px; }
.ref-grid { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.ref-card {
  padding: 6px 10px;
  background: #f1f5f9;
  border-radius: 6px;
  font-size: 12px;
  display: flex;
  gap: 8px;
}
.ref-module { font-weight: 600; color: #175849; }
.ref-status { color: #94a3b8; }
.action-warn { color: #b42318 !important; }
.action-disabled { opacity: 0.4; cursor: not-allowed; }
.field-warn { color: #b45309; font-weight: normal; }
.legend-item { margin-right: 12px; color: #94a3b8; font-size: 12px; }
.legend-active { color: #1f2937; font-weight: 500; }

/* 动作回执横幅：与页脚的列表查询错误分开 */
.receipt-banner {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin: 4px 0 12px;
  padding: 10px 14px;
  border-radius: 8px;
  border: 1px solid;
  font-size: 13px;
}
.receipt-banner.receipt-ok { background: #ecfdf3; border-color: #86efac; color: #166534; }
.receipt-banner.receipt-fail { background: #fff1f2; border-color: #fda4af; color: #9f1239; }
.receipt-icon {
  flex: 0 0 auto;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: inline-grid;
  place-items: center;
  font-weight: 700;
  font-size: 12px;
  background: currentColor;
  color: #fff;
  margin-top: 1px;
}
.receipt-ok .receipt-icon { background: #16a34a; }
.receipt-fail .receipt-icon { background: #e11d48; }
.receipt-body { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.receipt-action { font-weight: 600; }
.receipt-message { line-height: 1.5; }
.receipt-cred-link { align-self: flex-start; font-weight: 600; margin-top: 2px; }
.receipt-close {
  margin-left: auto;
  border: none;
  background: transparent;
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
  color: inherit;
  opacity: 0.6;
}
.receipt-close:hover { opacity: 1; }

/* 位置行上的回收办理来源标签（接手后才出现） */
.source-tag {
  display: inline-block;
  margin-top: 4px;
  font-size: 11px;
  line-height: 1.4;
  border-radius: 8px;
  padding: 1px 8px;
  background: #e0e7ff;
  color: #3730a3;
  border: 1px solid #c7d2fe;
  white-space: nowrap;
}
.source-tag.source-tag-done { background: #dcfce7; color: #166534; border-color: #86efac; }
.row-detail-link, .cred-row-link { font-weight: 600; margin-right: 2px; }
.cred-row-link { color: #175849; }
</style>