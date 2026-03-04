<template>
  <div class="results-tabs">
    <div class="tabs-header">
      <button 
        v-for="tab in tabs" 
        :key="tab.id"
        :class="['tab-btn', { active: activeTab === tab.id }]"
        @click="activeTab = tab.id"
      >
        {{ tab.label }}
        <span class="tab-count" v-if="tab.count">{{ tab.count }}</span>
      </button>
      <button class="btn btn-secondary btn-sm refresh-btn" @click="refresh">
        <svg :class="{ spin: isLoading }" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M23 4v6h-6M1 20v-6h6"/>
          <path d="M3.51 9a9 9 0 0114.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0020.49 15"/>
        </svg>
        刷新
      </button>
      <button 
        v-if="hasData" 
        class="btn btn-danger btn-sm delete-all-btn" 
        @click="confirmDeleteAll"
        :disabled="isDeleting"
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
          <line x1="10" y1="11" x2="10" y2="17"/>
          <line x1="14" y1="11" x2="14" y2="17"/>
        </svg>
        清空全部
      </button>
    </div>
    
    <!-- Import Modal -->
    <div v-if="showImportModal" class="modal-overlay" @click.self="showImportModal = false">
      <div class="modal-content">
        <div class="modal-header">
          <h3>导入场景</h3>
        </div>
        <div class="modal-body">
          <p class="hint">选择 JSON 文件（导出的场景或含 scene/scenes 的格式）</p>
          <button type="button" class="btn btn-primary" @click="importFileInput?.click()">
            选择文件
          </button>
          <p v-if="importResult" :class="importResult.success ? 'text-success' : 'text-danger'" class="import-result">
            {{ importResult.success ? `成功导入 ${importResult.imported} 个场景` : importResult.error }}
          </p>
        </div>
        <div class="modal-actions">
          <button class="btn btn-secondary" @click="showImportModal = false">关闭</button>
        </div>
      </div>
    </div>

    <!-- Delete Confirmation Modal -->
    <div v-if="showDeleteModal" class="modal-overlay" @click.self="showDeleteModal = false">
      <div class="modal-content">
        <div class="modal-header">
          <svg class="modal-icon" width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="#f44336" stroke-width="1.5">
            <path d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
          </svg>
          <h3>确认删除</h3>
        </div>
        <div class="modal-body">
          <p v-if="deleteTarget === 'all'">
            确定要删除<strong>所有场景和运行记录</strong>吗？此操作不可恢复。
          </p>
          <p v-else-if="deleteTarget === 'scene'">
            确定要删除场景 <strong>#{{ deleteTargetId }}</strong> 及其所有运行记录吗？
          </p>
          <p v-else-if="deleteTarget === 'run'">
            确定要删除运行记录 <strong>#{{ deleteTargetId }}</strong> 吗？
          </p>
        </div>
        <div class="modal-actions">
          <button class="btn btn-secondary" @click="showDeleteModal = false">取消</button>
          <button class="btn btn-danger" @click="executeDelete" :disabled="isDeleting">
            <span v-if="isDeleting">删除中...</span>
            <span v-else>确认删除</span>
          </button>
        </div>
      </div>
    </div>

    <div class="tabs-body">
      <!-- Scenes Tab (场景库) -->
      <div v-show="activeTab === 'scenes'" class="tab-content">
        <div class="scene-library-toolbar">
          <select v-model="store.sceneCategoryFilter" @change="onCategoryChange" class="category-select">
            <option value="">全部分类</option>
            <option v-for="c in store.sceneCategories" :key="c" :value="c">{{ c }}</option>
          </select>
          <button type="button" class="btn btn-secondary btn-sm" @click="showImportModal = true">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/>
            </svg>
            导入
          </button>
          <input ref="importFileInput" type="file" accept=".json,application/json" class="hidden-input" @change="onImportFile" />
        </div>
        <div v-if="store.scenes.length === 0" class="empty-state">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <rect x="3" y="3" width="18" height="18" rx="2"/>
            <path d="M3 9h18M9 21V9"/>
          </svg>
          <p>暂无场景数据</p>
        </div>
        <div v-else class="cards-grid">
          <div 
            v-for="scene in store.scenes" 
            :key="scene.id" 
            class="scene-card"
            :class="{ selected: selectedScene?.id === scene.id }"
            @click="selectScene(scene)"
          >
            <div class="card-header">
              <span class="card-id">#{{ scene.id }}</span>
              <span class="card-time">{{ formatTime(scene.created_at) }}</span>
              <button 
                class="delete-btn" 
                @click.stop="confirmDeleteScene(scene.id)"
                title="删除场景"
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                </svg>
              </button>
            </div>
            <div class="card-body">
              <p class="card-text">{{ scene.natural_text }}</p>
            </div>
            <div class="card-footer" v-if="scene.dsl_json || scene.category">
              <span class="card-tag category-tag" v-if="scene.category">{{ scene.category }}</span>
              <span class="card-tag map">{{ scene.dsl_json?.map || 'Town05' }}</span>
              <span class="card-tag" v-if="scene.dsl_json?.risk_category">
                {{ scene.dsl_json.risk_category }}
              </span>
              <span class="card-tag actors" v-if="scene.dsl_json?.actors?.length">
                {{ scene.dsl_json.actors.length }} 参与者
              </span>
            </div>
            <div class="card-actions">
              <button 
                class="btn btn-primary btn-sm rerun-btn"
                @click.stop="rerunScene(scene.id)"
                :disabled="isRerunning === scene.id"
              >
                <svg v-if="isRerunning === scene.id" class="spin" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M23 4v6h-6M1 20v-6h6"/>
                  <path d="M3.51 9a9 9 0 0114.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0020.49 15"/>
                </svg>
                {{ isRerunning === scene.id ? '运行中...' : '重新运行' }}
              </button>
              <button 
                class="btn btn-secondary btn-sm export-btn"
                @click.stop="exportScene(scene.id)"
                title="导出场景"
              >
                导出
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Runs Tab -->
      <div v-show="activeTab === 'runs'" class="tab-content">
        <!-- Interrupted runs alert -->
        <div v-if="interruptedRunsCount > 0" class="interrupted-alert">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
            <line x1="12" y1="9" x2="12" y2="13"/>
            <line x1="12" y1="17" x2="12.01" y2="17"/>
          </svg>
          <span>发现 {{ interruptedRunsCount }} 个中断的任务（后端重启时正在运行）</span>
          <button 
            class="btn btn-warning btn-sm"
            @click="retryInterruptedRuns"
            :disabled="isRetrying"
          >
            {{ isRetrying ? '重试中...' : '重试中断任务' }}
          </button>
        </div>
        <div v-if="store.runs.length === 0" class="empty-state">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <circle cx="12" cy="12" r="10"/>
            <path d="M12 6v6l4 2"/>
          </svg>
          <p>暂无运行记录</p>
        </div>
        <div v-else class="cards-grid runs-grid">
          <div 
            v-for="run in store.runs" 
            :key="run.id" 
            class="run-card"
            :class="[statusClass(run.status), { selected: selectedRun?.id === run.id }]"
            @click="selectRun(run)"
          >
            <div class="card-header">
              <span class="card-id">#{{ run.id }}</span>
              <span :class="['status-badge', statusBadge(run.status)]">
                {{ statusText(run.status) }}
              </span>
              <button 
                class="delete-btn" 
                @click.stop="confirmDeleteRun(run.id)"
                title="删除运行记录"
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                </svg>
              </button>
            </div>
            
            <div class="card-body">
              <div class="run-metrics">
                <!-- Safety Score Visualization (百分制) -->
                <div class="risk-display">
                  <svg class="risk-ring" viewBox="0 0 36 36">
                    <path
                      class="ring-bg"
                      d="M18 2.0845
                        a 15.9155 15.9155 0 0 1 0 31.831
                        a 15.9155 15.9155 0 0 1 0 -31.831"
                      fill="none"
                      stroke-width="3"
                    />
                    <path
                      class="ring-value"
                      :stroke="scoreColor(run.risk_score)"
                      :stroke-dasharray="`${getSafetyScore(run.risk_score)}, 100`"
                      d="M18 2.0845
                        a 15.9155 15.9155 0 0 1 0 31.831
                        a 15.9155 15.9155 0 0 1 0 -31.831"
                      fill="none"
                      stroke-width="3"
                      stroke-linecap="round"
                    />
                  </svg>
                  <span class="risk-value" :style="{ color: scoreColor(run.risk_score) }">
                    {{ run.risk_score != null ? Math.round(getSafetyScore(run.risk_score)) : '-' }}
                  </span>
                </div>
                
                <div class="metrics-info">
                  <div class="metric-row" v-if="run.collision">
                    <span class="collision-indicator">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
                        <path d="M12 2L1 21h22L12 2zm0 3.5L19.5 19h-15L12 5.5zM11 10v4h2v-4h-2zm0 6v2h2v-2h-2z"/>
                      </svg>
                      碰撞
                    </span>
                  </div>
                  <div class="metric-row">
                    <span class="metric-label">场景</span>
                    <span class="metric-value">#{{ run.scene_id }}</span>
                  </div>
                  <div class="metric-row" v-if="run.duration != null">
                    <span class="metric-label">耗时</span>
                    <span class="metric-value">{{ run.duration.toFixed(1) }}s</span>
                  </div>
                </div>
              </div>
            </div>

            <div class="card-footer">
              <span class="view-detail">查看详情 →</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useStore } from '../stores/main'

const store = useStore()
const activeTab = ref('runs')
const showImportModal = ref(false)
const importFileInput = ref(null)
const importResult = ref(null)

const emit = defineEmits(['select-scene', 'select-run'])

const props = defineProps({
  selectedScene: Object,
  selectedRun: Object
})

const tabs = computed(() => [
  { id: 'runs', label: '运行记录', count: store.runs.length },
  { id: 'scenes', label: '场景库', count: store.scenes.length },
])

const isLoading = computed(() => store.loading.scenes || store.loading.runs)
const hasData = computed(() => store.scenes.length > 0 || store.runs.length > 0)

// Rerun state
const isRerunning = ref(null)

async function rerunScene(sceneId) {
  isRerunning.value = sceneId
  try {
    const res = await store.rerunScene(sceneId)
    if (!res.success) {
      alert('运行失败: ' + (res.error || '未知错误'))
    }
  } finally {
    isRerunning.value = null
  }
}

// Interrupted runs
const isRetrying = ref(false)
const interruptedRunsCount = computed(() => {
  return store.runs.filter(r => r.status === 'interrupted').length
})

async function retryInterruptedRuns() {
  isRetrying.value = true
  try {
    const res = await store.retryInterruptedRuns()
    if (!res.success) {
      alert('重试失败: ' + (res.error || '未知错误'))
    } else if (res.data?.count > 0) {
      alert(`已开始重试 ${res.data.count} 个中断的任务`)
    }
  } finally {
    isRetrying.value = false
  }
}

async function exportScene(sceneId) {
  const res = await store.exportScene(sceneId)
  if (res.success) {
    const blob = new Blob([JSON.stringify(res.data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `scene_${sceneId}.json`
    a.click()
    URL.revokeObjectURL(url)
  }
}

// Delete state
const showDeleteModal = ref(false)
const deleteTarget = ref('') // 'all', 'scene', 'run'
const deleteTargetId = ref(null)
const isDeleting = ref(false)

function refresh() {
  store.fetchScenes()
  store.fetchRuns()
  if (activeTab.value === 'scenes') store.fetchSceneCategories()
}

function onCategoryChange() {
  store.fetchScenes()
}

async function onImportFile(e) {
  const file = e.target?.files?.[0]
  if (!file) return
  importResult.value = null
  try {
    const text = await file.text()
    const payload = JSON.parse(text)
    const res = await store.importScenes(payload)
    if (res.success) {
      importResult.value = { success: true, imported: res.data?.imported ?? 0 }
    } else {
      importResult.value = { success: false, error: res.error }
    }
  } catch (err) {
    importResult.value = { success: false, error: err.message || '解析 JSON 失败' }
  }
  e.target.value = ''
}

function selectScene(scene) {
  emit('select-scene', scene)
}

function selectRun(run) {
  emit('select-run', run)
}

// Delete confirmation functions
function confirmDeleteAll() {
  deleteTarget.value = 'all'
  deleteTargetId.value = null
  showDeleteModal.value = true
}

function confirmDeleteScene(sceneId) {
  deleteTarget.value = 'scene'
  deleteTargetId.value = sceneId
  showDeleteModal.value = true
}

function confirmDeleteRun(runId) {
  deleteTarget.value = 'run'
  deleteTargetId.value = runId
  showDeleteModal.value = true
}

async function executeDelete() {
  isDeleting.value = true
  let result
  
  try {
    if (deleteTarget.value === 'all') {
      result = await store.deleteAllScenes()
    } else if (deleteTarget.value === 'scene') {
      result = await store.deleteScene(deleteTargetId.value)
      // Clear selection if deleted scene was selected
      if (props.selectedScene?.id === deleteTargetId.value) {
        emit('select-scene', null)
      }
    } else if (deleteTarget.value === 'run') {
      result = await store.deleteRun(deleteTargetId.value)
      // Clear selection if deleted run was selected
      if (props.selectedRun?.id === deleteTargetId.value) {
        emit('select-run', null)
      }
    }
    
    if (result?.success) {
      showDeleteModal.value = false
    } else {
      alert('删除失败: ' + (result?.error || '未知错误'))
    }
  } finally {
    isDeleting.value = false
  }
}

function formatTime(iso) {
  if (!iso) return '-'
  const d = new Date(iso)
  return d.toLocaleString('zh-CN', { 
    month: '2-digit', 
    day: '2-digit',
    hour: '2-digit', 
    minute: '2-digit' 
  })
}

function statusBadge(status) {
  const map = {
    success: 'badge-success',
    failed: 'badge-danger',
    timeout: 'badge-warning',
    running: 'badge-info',
    pending: 'badge-default',
    interrupted: 'badge-warning',
  }
  return map[status] || 'badge-default'
}

function statusClass(status) {
  return `status-${status}`
}

function statusText(status) {
  const map = {
    success: '成功',
    failed: '失败',
    timeout: '超时',
    running: '运行中',
    pending: '待执行',
    interrupted: '已中断',
  }
  return map[status] || status
}

// 获取百分制安全评分 (0-100, 越高越安全)
function getSafetyScore(score) {
  if (score == null) return 0
  // 如果是旧的0-1格式（风险分），转换为0-100安全分
  if (score <= 1) {
    return (1 - score) * 100
  }
  // 已经是百分制
  return score
}

// 颜色根据安全评分：越高越绿，越低越红
function scoreColor(score) {
  const safetyScore = getSafetyScore(score)
  if (score == null) return 'var(--text-muted)'
  if (safetyScore >= 80) return '#4caf50'  // 80+：低风险
  if (safetyScore >= 50) return '#ff9800'  // 50-80：中风险
  if (safetyScore >= 20) return '#e65100'  // 20-50：较高风险
  return '#f44336'                          // <20：极高风险
}
</script>

<style scoped>
.results-tabs {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.tabs-header {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-color);
  background: var(--bg-secondary);
}

.tab-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
  background: transparent;
  border-radius: var(--radius-md);
}

.tab-btn.active {
  color: var(--text-primary);
  background: var(--bg-tertiary);
}

.tab-btn:hover:not(.active) {
  color: var(--text-primary);
}

.tab-count {
  font-size: 11px;
  padding: 2px 6px;
  background: var(--bg-tertiary);
  border-radius: 10px;
  color: var(--text-muted);
}

.tab-btn.active .tab-count {
  background: var(--accent-light);
  color: var(--accent);
}

.refresh-btn {
  margin-left: auto;
}

.delete-all-btn {
  margin-left: 8px;
}

.btn-danger {
  background: #f44336;
  color: white;
  border: none;
}

.btn-danger:hover:not(:disabled) {
  background: #d32f2f;
}

.btn-danger:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.tabs-body {
  flex: 1;
  overflow: hidden;
}

.tab-content {
  height: 100%;
  overflow: auto;
  padding: 16px;
}

.scene-library-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}

.category-select {
  padding: 6px 10px;
  font-size: 13px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-sm);
  background: var(--bg-secondary);
  color: var(--text-primary);
}

.hidden-input {
  position: absolute;
  width: 0;
  height: 0;
  opacity: 0;
  pointer-events: none;
}

.card-tag.category-tag {
  background: rgba(33, 150, 243, 0.15);
  color: #2196f3;
}

.import-result {
  margin-top: 12px;
  font-size: 13px;
}

.text-success { color: #4caf50; }
.text-danger { color: #f44336; }

.modal-body .hint {
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 12px;
}

.interrupted-alert {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: linear-gradient(135deg, rgba(255, 152, 0, 0.15), rgba(255, 193, 7, 0.1));
  border: 1px solid rgba(255, 152, 0, 0.3);
  border-radius: 8px;
  margin-bottom: 16px;
  color: #ff9800;
  font-size: 13px;
}

.interrupted-alert svg {
  flex-shrink: 0;
}

.interrupted-alert span {
  flex: 1;
}

.interrupted-alert .btn {
  flex-shrink: 0;
}

.btn-warning {
  background: linear-gradient(135deg, #ff9800, #f57c00);
  color: white;
  border: none;
}

.btn-warning:hover:not(:disabled) {
  background: linear-gradient(135deg, #fb8c00, #ef6c00);
}

.btn-warning:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--text-muted);
  gap: 12px;
}

.empty-state svg {
  opacity: 0.5;
}

.cards-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}

.runs-grid {
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
}

/* Scene Card */
.scene-card {
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
  padding: 16px;
  cursor: pointer;
  transition: all 0.15s ease;
  border: 2px solid transparent;
}

.scene-card:hover {
  background: var(--bg-secondary);
}

.scene-card.selected {
  border-color: var(--accent);
  background: var(--accent-light);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  gap: 8px;
}

.card-id {
  font-family: monospace;
  font-size: 12px;
  color: var(--text-muted);
}

.card-time {
  font-size: 11px;
  color: var(--text-muted);
  flex: 1;
  text-align: right;
}

.delete-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  padding: 0;
  background: transparent;
  border: none;
  border-radius: var(--radius-sm);
  color: var(--text-muted);
  cursor: pointer;
  opacity: 0;
  transition: all 0.15s ease;
}

.scene-card:hover .delete-btn,
.run-card:hover .delete-btn {
  opacity: 1;
}

.delete-btn:hover {
  background: rgba(244, 67, 54, 0.15);
  color: #f44336;
}

.card-body {
  margin-bottom: 12px;
}

.card-text {
  font-size: 13px;
  line-height: 1.5;
  color: var(--text-primary);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.card-footer {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.card-tag {
  font-size: 10px;
  padding: 3px 8px;
  background: var(--bg-secondary);
  color: var(--text-muted);
  border-radius: 4px;
}

.card-tag.map {
  background: var(--accent-light);
  color: var(--accent);
}

.card-tag.actors {
  background: rgba(156, 39, 176, 0.15);
  color: #9c27b0;
}

.card-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--border-color);
}

.rerun-btn {
  display: flex;
  align-items: center;
  gap: 4px;
}

.export-btn {
  font-size: 11px;
}

/* Run Card */
.run-card {
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
  padding: 16px;
  cursor: pointer;
  transition: all 0.15s ease;
  border: 2px solid transparent;
  border-left: 4px solid var(--text-muted);
}

.run-card:hover {
  background: var(--bg-secondary);
}

.run-card.selected {
  border-color: var(--accent);
  background: var(--accent-light);
}

.run-card.status-success {
  border-left-color: #4caf50;
}

.run-card.status-failed {
  border-left-color: #f44336;
}

.run-card.status-timeout {
  border-left-color: #ff9800;
}

.run-card.status-running {
  border-left-color: #2196f3;
}

.status-badge {
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
}

.badge-success { background: rgba(76, 175, 80, 0.15); color: #4caf50; }
.badge-danger { background: rgba(244, 67, 54, 0.15); color: #f44336; }
.badge-warning { background: rgba(255, 152, 0, 0.15); color: #ff9800; }
.badge-info { background: rgba(33, 150, 243, 0.15); color: #2196f3; }
.badge-default { background: var(--bg-secondary); color: var(--text-muted); }

.run-metrics {
  display: flex;
  align-items: center;
  gap: 16px;
}

.risk-display {
  position: relative;
  width: 60px;
  height: 60px;
}

.risk-ring {
  width: 100%;
  height: 100%;
  transform: rotate(-90deg);
}

.ring-bg {
  stroke: var(--bg-secondary);
}

.ring-value {
  transition: stroke-dasharray 0.3s ease;
}

.risk-value {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  font-size: 16px;
  font-weight: 700;
}

.metrics-info {
  flex: 1;
}

.metric-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  margin-bottom: 4px;
}

.metric-row:last-child {
  margin-bottom: 0;
}

.metric-label {
  color: var(--text-muted);
}

.metric-value {
  color: var(--text-primary);
  font-weight: 500;
}

.collision-indicator {
  display: flex;
  align-items: center;
  gap: 4px;
  color: #f44336;
  font-weight: 500;
}

.run-card .card-footer {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--border-color);
}

.view-detail {
  font-size: 12px;
  color: var(--accent);
  font-weight: 500;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* Modal Styles */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.modal-content {
  background: var(--bg-primary);
  border-radius: var(--radius-lg);
  padding: 24px;
  max-width: 400px;
  width: 90%;
  box-shadow: 0 20px 40px rgba(0, 0, 0, 0.3);
}

.modal-header {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin-bottom: 16px;
}

.modal-icon {
  margin-bottom: 12px;
}

.modal-header h3 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  color: var(--text-primary);
}

.modal-body {
  text-align: center;
  margin-bottom: 24px;
}

.modal-body p {
  margin: 0;
  font-size: 14px;
  color: var(--text-secondary);
  line-height: 1.6;
}

.modal-body strong {
  color: var(--text-primary);
}

.modal-actions {
  display: flex;
  gap: 12px;
  justify-content: center;
}

.modal-actions .btn {
  min-width: 100px;
}
</style>
