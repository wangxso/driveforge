<template>
  <div class="scene-detail" v-if="scene">
    <div class="detail-header">
      <h3>场景 #{{ scene.id }}</h3>
      <button class="btn-close" @click="$emit('close')">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M18 6L6 18M6 6l12 12"/>
        </svg>
      </button>
    </div>

    <div class="detail-body">
      <!-- 场景库：分类与标签 -->
      <div class="detail-section scene-meta">
        <h4>场景库</h4>
        <div class="meta-row">
          <label>分类</label>
          <input v-model="editCategory" type="text" placeholder="如：cut_in, intersection" class="meta-input" />
        </div>
        <div class="meta-row">
          <label>标签</label>
          <input v-model="editTagsStr" type="text" placeholder="逗号分隔，如：雨天, 城市" class="meta-input" />
        </div>
        <div class="meta-actions">
          <button type="button" class="btn btn-secondary btn-sm" @click="saveMeta" :disabled="savingMeta">保存</button>
          <button type="button" class="btn btn-primary btn-sm" @click="exportScene">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/></svg>
            导出
          </button>
        </div>
      </div>

      <!-- Natural Text -->
      <div class="detail-section">
        <h4>自然语言描述</h4>
        <p class="natural-text">{{ scene.natural_text }}</p>
      </div>

      <!-- DSL Visualization -->
      <div class="detail-section" v-if="scene.dsl_json">
        <h4>场景 DSL</h4>
        
        <div class="dsl-grid">
          <!-- Map & Weather -->
          <div class="dsl-card">
            <div class="dsl-card-header">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M1 6v16l7-4 8 4 7-4V2l-7 4-8-4-7 4z"/>
              </svg>
              环境
            </div>
            <div class="dsl-card-body">
              <div class="dsl-item">
                <span class="label">地图</span>
                <span class="value map-badge">{{ scene.dsl_json.map || 'Town05' }}</span>
              </div>
              <div class="dsl-item" v-if="scene.dsl_json.junction !== undefined">
                <span class="label">路口</span>
                <span class="value">{{ scene.dsl_json.junction ? '是' : '否' }}</span>
              </div>
              <div class="dsl-item" v-if="scene.dsl_json.weather">
                <span class="label">天气</span>
                <div class="weather-info">
                  <span v-if="scene.dsl_json.weather.rain" class="weather-item rain">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
                      <path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10 10-4.5 10-10S17.5 2 12 2zm0 18c-4.4 0-8-3.6-8-8s3.6-8 8-8 8 3.6 8 8-3.6 8-8 8zm-1-13v6l5 3-.8 1.3L9 14V7h2z"/>
                    </svg>
                    雨量 {{ (scene.dsl_json.weather.rain * 100).toFixed(0) }}%
                  </span>
                </div>
              </div>
            </div>
          </div>

          <!-- Ego Vehicle -->
          <div class="dsl-card">
            <div class="dsl-card-header">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <rect x="3" y="11" width="18" height="10" rx="2"/>
                <circle cx="7.5" cy="21" r="1.5"/>
                <circle cx="16.5" cy="21" r="1.5"/>
              </svg>
              主车 (Ego)
            </div>
            <div class="dsl-card-body">
              <div class="dsl-item" v-if="scene.dsl_json.ego?.speed">
                <span class="label">速度</span>
                <span class="value speed-value">{{ scene.dsl_json.ego.speed }} km/h</span>
              </div>
            </div>
          </div>

          <!-- Risk Category -->
          <div class="dsl-card">
            <div class="dsl-card-header">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
                <line x1="12" y1="9" x2="12" y2="13"/>
                <line x1="12" y1="17" x2="12.01" y2="17"/>
              </svg>
              风险类型
            </div>
            <div class="dsl-card-body">
              <span class="risk-category">{{ scene.dsl_json.risk_category || '未分类' }}</span>
            </div>
          </div>
        </div>

        <!-- Actors -->
        <div class="actors-section" v-if="scene.dsl_json.actors?.length">
          <h5>场景参与者 ({{ scene.dsl_json.actors.length }})</h5>
          <div class="actors-list">
            <div class="actor-card" v-for="(actor, idx) in scene.dsl_json.actors" :key="idx">
              <div class="actor-icon">
                <svg v-if="actor.type === 'vehicle'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <rect x="3" y="11" width="18" height="10" rx="2"/>
                  <circle cx="7.5" cy="21" r="1.5"/>
                  <circle cx="16.5" cy="21" r="1.5"/>
                </svg>
                <svg v-else-if="actor.type === 'pedestrian'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <circle cx="12" cy="5" r="3"/>
                  <path d="M12 8v8m-4 4l4-4 4 4M8 12h8"/>
                </svg>
                <svg v-else width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <circle cx="12" cy="12" r="10"/>
                </svg>
              </div>
              <div class="actor-info">
                <span class="actor-type">{{ actor.type || 'vehicle' }}</span>
                <span class="actor-position">{{ actor.relative_position }}</span>
              </div>
              <div class="actor-behavior">
                <span class="behavior-tag">{{ actor.behavior }}</span>
                <span class="trigger-distance" v-if="actor.trigger_distance">
                  触发距离: {{ actor.trigger_distance }}m
                </span>
              </div>
            </div>
          </div>
        </div>

        <!-- Raw JSON (collapsible) -->
        <details class="raw-json">
          <summary>原始 JSON</summary>
          <pre>{{ JSON.stringify(scene.dsl_json, null, 2) }}</pre>
        </details>
      </div>

      <!-- Related Runs -->
      <div class="detail-section">
        <h4>关联运行 ({{ relatedRuns.length }})</h4>
        <div v-if="relatedRuns.length === 0" class="no-runs">暂无运行记录</div>
        <div v-else class="runs-mini-list">
          <div 
            v-for="run in relatedRuns" 
            :key="run.id" 
            class="run-mini-item"
            @click="$emit('select-run', run)"
          >
            <span class="run-id">#{{ run.id }}</span>
            <span :class="['status-badge', statusClass(run.status)]">{{ statusText(run.status) }}</span>
            <span v-if="run.collision" class="collision-badge">碰撞</span>
            <span class="risk-score" v-if="run.risk_score != null">
              风险: {{ run.risk_score.toFixed(2) }}
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useStore } from '../stores/main'

const props = defineProps({
  scene: Object
})

defineEmits(['close', 'select-run'])

const store = useStore()
const editCategory = ref('')
const editTagsStr = ref('')
const savingMeta = ref(false)

watch(() => props.scene, (s) => {
  if (s) {
    editCategory.value = s.category || ''
    editTagsStr.value = Array.isArray(s.tags) ? s.tags.join(', ') : (s.tags || '')
  }
}, { immediate: true })

async function saveMeta() {
  if (!props.scene) return
  savingMeta.value = true
  const tags = editTagsStr.value.split(',').map(t => t.trim()).filter(Boolean)
  const res = await store.updateScene(props.scene.id, {
    category: editCategory.value.trim() || null,
    tags: tags.length ? tags : null,
  })
  savingMeta.value = false
  if (!res.success) alert('保存失败: ' + res.error)
  else await store.fetchSceneCategories()
}

async function exportScene() {
  if (!props.scene) return
  const res = await store.exportScene(props.scene.id)
  if (!res.success) {
    alert('导出失败: ' + res.error)
    return
  }
  const blob = new Blob([JSON.stringify(res.data, null, 2)], { type: 'application/json' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `scene_${props.scene.id}.json`
  a.click()
  URL.revokeObjectURL(a.href)
}

const relatedRuns = computed(() => {
  if (!props.scene) return []
  return store.runs.filter(r => r.scene_id === props.scene.id)
})

function statusClass(status) {
  return {
    success: 'status-success',
    failed: 'status-failed',
    timeout: 'status-timeout',
    running: 'status-running',
    pending: 'status-pending',
  }[status] || 'status-default'
}

function statusText(status) {
  return {
    success: '成功',
    failed: '失败',
    timeout: '超时',
    running: '运行中',
    pending: '待执行',
  }[status] || status
}
</script>

<style scoped>
.scene-detail {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: var(--bg-card);
}

.detail-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border-color);
  background: var(--bg-secondary);
}

.detail-header h3 {
  font-size: 16px;
  font-weight: 600;
  margin: 0;
}

.btn-close {
  background: none;
  border: none;
  padding: 4px;
  cursor: pointer;
  color: var(--text-muted);
  border-radius: var(--radius-sm);
}

.btn-close:hover {
  background: var(--bg-tertiary);
  color: var(--text-primary);
}

.detail-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
}

.detail-section {
  margin-bottom: 24px;
}

.scene-meta .meta-row {
  margin-bottom: 10px;
}

.scene-meta label {
  display: block;
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.scene-meta .meta-input {
  width: 100%;
  padding: 8px 10px;
  font-size: 13px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-sm);
  background: var(--bg-secondary);
  color: var(--text-primary);
}

.scene-meta .meta-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.detail-section h4 {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
  margin-bottom: 12px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.natural-text {
  padding: 16px;
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
  font-size: 14px;
  line-height: 1.6;
  color: var(--text-primary);
}

.dsl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.dsl-card {
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.dsl-card-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
  background: rgba(0,0,0,0.1);
}

.dsl-card-body {
  padding: 12px;
}

.dsl-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.dsl-item:last-child {
  margin-bottom: 0;
}

.dsl-item .label {
  font-size: 12px;
  color: var(--text-muted);
}

.dsl-item .value {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
}

.map-badge {
  background: var(--accent-light);
  color: var(--accent);
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
}

.speed-value {
  color: var(--accent);
}

.weather-info {
  display: flex;
  gap: 8px;
}

.weather-item {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
}

.weather-item.rain {
  color: #4fc3f7;
}

.risk-category {
  display: inline-block;
  padding: 6px 12px;
  background: rgba(255, 152, 0, 0.15);
  color: #ff9800;
  border-radius: var(--radius-sm);
  font-size: 13px;
  font-weight: 500;
}

.actors-section h5 {
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 12px;
}

.actors-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.actor-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
}

.actor-icon {
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg-secondary);
  border-radius: var(--radius-sm);
  color: var(--accent);
}

.actor-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.actor-type {
  font-size: 13px;
  font-weight: 500;
  text-transform: capitalize;
}

.actor-position {
  font-size: 11px;
  color: var(--text-muted);
}

.actor-behavior {
  margin-left: auto;
  text-align: right;
}

.behavior-tag {
  display: inline-block;
  padding: 4px 8px;
  background: rgba(244, 67, 54, 0.15);
  color: #f44336;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
}

.trigger-distance {
  display: block;
  font-size: 10px;
  color: var(--text-muted);
  margin-top: 4px;
}

.raw-json {
  margin-top: 16px;
}

.raw-json summary {
  cursor: pointer;
  font-size: 12px;
  color: var(--text-muted);
  padding: 8px 0;
}

.raw-json pre {
  background: var(--bg-tertiary);
  padding: 12px;
  border-radius: var(--radius-md);
  font-size: 11px;
  overflow-x: auto;
  color: var(--text-secondary);
}

.no-runs {
  color: var(--text-muted);
  font-size: 13px;
  padding: 16px;
  text-align: center;
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
}

.runs-mini-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.run-mini-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
  cursor: pointer;
  transition: background 0.15s;
}

.run-mini-item:hover {
  background: var(--bg-secondary);
}

.run-id {
  font-family: monospace;
  font-size: 12px;
  color: var(--text-muted);
}

.status-badge {
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
}

.status-success { background: rgba(76, 175, 80, 0.15); color: #4caf50; }
.status-failed { background: rgba(244, 67, 54, 0.15); color: #f44336; }
.status-timeout { background: rgba(255, 152, 0, 0.15); color: #ff9800; }
.status-running { background: rgba(33, 150, 243, 0.15); color: #2196f3; }
.status-pending { background: var(--bg-secondary); color: var(--text-muted); }

.collision-badge {
  padding: 2px 8px;
  background: rgba(244, 67, 54, 0.15);
  color: #f44336;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
}

.risk-score {
  margin-left: auto;
  font-size: 12px;
  color: var(--text-muted);
}
</style>
