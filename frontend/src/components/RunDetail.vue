<template>
  <div class="run-detail" v-if="run">
    <div class="detail-header">
      <h3>运行 #{{ run.id }}</h3>
      <button class="btn-close" @click="$emit('close')">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M18 6L6 18M6 6l12 12"/>
        </svg>
      </button>
    </div>

    <div class="detail-body">
      <!-- Status Overview -->
      <div class="status-overview">
        <div class="status-main">
          <span :class="['status-icon', statusClass]">
            <svg v-if="run.status === 'success'" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
              <polyline points="22 4 12 14.01 9 11.01"/>
            </svg>
            <svg v-else-if="run.status === 'failed'" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="10"/>
              <line x1="15" y1="9" x2="9" y2="15"/>
              <line x1="9" y1="9" x2="15" y2="15"/>
            </svg>
            <svg v-else width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="10"/>
              <polyline points="12 6 12 12 16 14"/>
            </svg>
          </span>
          <div class="status-text">
            <span class="status-label">{{ statusText }}</span>
            <span class="status-duration" v-if="run.duration">
              耗时 {{ run.duration.toFixed(1) }}s
            </span>
          </div>
        </div>
        <div class="status-scene">
          场景 #{{ run.scene_id }}
        </div>
      </div>

      <!-- Collision Alert -->
      <div v-if="run.collision" class="collision-alert">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
          <line x1="12" y1="9" x2="12" y2="13"/>
          <line x1="12" y1="17" x2="12.01" y2="17"/>
        </svg>
        <span>检测到碰撞</span>
      </div>

      <!-- Safety Score Gauge -->
      <div class="metric-section">
        <h4>安全评估</h4>
        <div class="risk-gauge-container">
          <div class="risk-gauge">
            <svg viewBox="0 0 100 60" class="gauge-svg">
              <!-- Background arc -->
              <path
                d="M 10 50 A 40 40 0 0 1 90 50"
                fill="none"
                stroke="var(--bg-tertiary)"
                stroke-width="8"
                stroke-linecap="round"
              />
              <!-- Value arc -->
              <path
                :d="gaugeArc"
                fill="none"
                :stroke="scoreColor"
                stroke-width="8"
                stroke-linecap="round"
              />
            </svg>
            <div class="gauge-value">
              <span class="value" :style="{ color: scoreColor }">
                {{ safetyScore != null ? Math.round(safetyScore) : '-' }}
              </span>
              <span class="label">安全分</span>
            </div>
          </div>
          <div class="risk-level">
            <span :class="['risk-badge', riskLevelClass]">{{ riskLevelText }}</span>
            <p class="score-hint">满分100分，分数越高越安全</p>
          </div>
        </div>
      </div>

      <!-- Metrics Grid -->
      <div class="metric-section">
        <h4>详细指标</h4>
        <div class="metrics-grid">
          <div class="metric-card">
            <div class="metric-icon ttc">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="12" cy="12" r="10"/>
                <polyline points="12 6 12 12 16 14"/>
              </svg>
            </div>
            <div class="metric-info">
              <span class="metric-value">{{ formatMetric(metrics?.min_ttc, 's') }}</span>
              <span class="metric-label">最小 TTC</span>
            </div>
            <div class="metric-bar">
              <div class="metric-bar-fill ttc" :style="{ width: ttcPercent + '%' }"></div>
            </div>
          </div>

          <div class="metric-card">
            <div class="metric-icon distance">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M17 3L21 7L17 11"/>
                <path d="M21 7H9"/>
                <path d="M7 21L3 17L7 13"/>
                <path d="M3 17H15"/>
              </svg>
            </div>
            <div class="metric-info">
              <span class="metric-value">{{ formatMetric(metrics?.min_distance, 'm') }}</span>
              <span class="metric-label">最小距离</span>
            </div>
            <div class="metric-bar">
              <div class="metric-bar-fill distance" :style="{ width: distancePercent + '%' }"></div>
            </div>
          </div>

          <div class="metric-card">
            <div class="metric-icon lane">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M4 19V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v14"/>
                <path d="M12 3v18"/>
              </svg>
            </div>
            <div class="metric-info">
              <span class="metric-value">{{ formatMetric(metrics?.lane_departure, 'm') }}</span>
              <span class="metric-label">车道偏离</span>
            </div>
            <div class="metric-bar">
              <div class="metric-bar-fill lane" :style="{ width: lanePercent + '%' }"></div>
            </div>
          </div>

          <div class="metric-card">
            <div class="metric-icon control">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M2 12h4l3-9 6 18 3-9h4"/>
              </svg>
            </div>
            <div class="metric-info">
              <span class="metric-value">{{ formatMetric(metrics?.control_instability) }}</span>
              <span class="metric-label">控制稳定性</span>
            </div>
            <div class="metric-bar">
              <div class="metric-bar-fill control" :style="{ width: controlPercent + '%' }"></div>
            </div>
          </div>
        </div>
      </div>

      <!-- Video Recording -->
      <div class="metric-section" v-if="recording && recording.exists && videoViews.length > 0">
        <h4>仿真录像</h4>
        <div class="video-section">
          <div class="video-tabs">
            <button 
              v-for="viewName in videoViews" 
              :key="viewName"
              :class="['video-tab', { active: activeVideoView === viewName }]"
              @click="activeVideoView = viewName"
            >
              {{ viewNameLabel(viewName) }}
            </button>
          </div>
          <div class="video-container" v-if="activeVideoUrl">
            <video 
              :key="activeVideoUrl"
              :src="activeVideoUrl"
              controls 
              autoplay
              muted
              loop
              preload="auto"
              class="video-player"
              @loadeddata="videoReady = true; videoError = false"
              @canplay="videoReady = true"
              @error="videoReady = false; videoError = true"
            >
              您的浏览器不支持视频播放
            </video>
            <div class="video-overlay video-loading" v-if="!videoReady && !videoError">
              <div class="loading-spinner"></div>
              <p>加载视频中...</p>
            </div>
            <div class="video-overlay video-error" v-else-if="videoError">
              <p>视频加载失败</p>
              <span class="hint">网页播放需要服务器安装 ffmpeg 并转换格式。请先下载后用 PotPlayer 等播放器观看。</span>
              <a v-if="downloadVideoUrl" :href="downloadVideoUrl" class="download-video-btn" :download="`run_${run?.id}_${activeVideoView}.mp4`">
                下载视频
              </a>
            </div>
          </div>
          <div v-else class="video-placeholder">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
              <polygon points="5 3 19 12 5 21 5 3"/>
            </svg>
            <p>暂无录像</p>
          </div>
        </div>
      </div>
      <div class="metric-section" v-else-if="recordingLoading">
        <h4>仿真录像</h4>
        <div class="video-placeholder">
          <div class="loading-spinner"></div>
          <p>加载录像中...</p>
        </div>
      </div>
      <div class="metric-section" v-else-if="recording && !recording.exists">
        <h4>仿真录像</h4>
        <div class="video-placeholder">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <rect x="2" y="2" width="20" height="20" rx="2.18" ry="2.18"/>
            <line x1="7" y1="2" x2="7" y2="22"/>
            <line x1="17" y1="2" x2="17" y2="22"/>
            <line x1="2" y1="12" x2="22" y2="12"/>
            <line x1="2" y1="7" x2="7" y2="7"/>
            <line x1="2" y1="17" x2="7" y2="17"/>
            <line x1="17" y1="17" x2="22" y2="17"/>
            <line x1="17" y1="7" x2="22" y2="7"/>
          </svg>
          <p>该运行没有录像</p>
          <span class="hint">仅在 CARLA 实时模式下产生录像</span>
        </div>
      </div>

      <!-- Scenario Path -->
      <div class="metric-section" v-if="run.generated_scenario_path">
        <h4>场景文件</h4>
        <code class="scenario-path">{{ run.generated_scenario_path }}</code>
      </div>

      <!-- Timestamps -->
      <div class="metric-section timestamps">
        <div class="timestamp-item" v-if="run.created_at">
          <span class="ts-label">创建时间</span>
          <span class="ts-value">{{ formatTime(run.created_at) }}</span>
        </div>
        <div class="timestamp-item" v-if="run.updated_at">
          <span class="ts-label">更新时间</span>
          <span class="ts-value">{{ formatTime(run.updated_at) }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useStore } from '../stores/main'

const store = useStore()

const props = defineProps({
  run: Object
})

defineEmits(['close'])

// Recording state
const recording = ref(null)
const recordingLoading = ref(false)
const activeVideoView = ref('front')
const videoReady = ref(false)
const videoError = ref(false)

// Fetch recording when run changes
watch(() => props.run?.id, async (newId) => {
  if (newId) {
    await loadRecording(newId)
  } else {
    recording.value = null
  }
}, { immediate: true })

async function loadRecording(runId) {
  recordingLoading.value = true
  try {
    const result = await store.fetchRecording(runId)
    if (result.success) {
      recording.value = result.data
      // Set default video view
      if (result.data.videos) {
        const views = Object.keys(result.data.videos).filter(k => !k.includes('_size'))
        if (views.length > 0) {
          activeVideoView.value = views.includes('front') ? 'front' : views[0]
        }
      }
    }
  } catch (e) {
    console.error('Failed to load recording:', e)
  } finally {
    recordingLoading.value = false
  }
}

// 获取可用的视频视角列表（过滤掉 _size_mb 等非视频字段）
const videoViews = computed(() => {
  if (!recording.value?.videos) return []
  return Object.keys(recording.value.videos).filter(key => 
    !key.includes('_size') && typeof recording.value.videos[key] === 'string'
  )
})

const apiBase = computed(() => (store.config.api_base || '').replace(/\/$/, ''))

// 原始视频 URL（用于下载，无 format=web）
const downloadVideoUrl = computed(() => {
  if (!recording.value?.videos) return null
  const url = recording.value.videos[activeVideoView.value]
  if (!url || typeof url !== 'string') return null
  return apiBase.value + (url.startsWith('/') ? url : '/' + url)
})

// 播放用 URL（加 format=web 请求 H.264 转换版）
const activeVideoUrl = computed(() => {
  const base = downloadVideoUrl.value
  if (!base) return null
  const sep = base.includes('?') ? '&' : '?'
  return base + sep + 'format=web'
})

watch(activeVideoUrl, () => {
  videoReady.value = false
  videoError.value = false
})

function viewNameLabel(name) {
  const labels = {
    'front': '前视角',
    'third_person': '第三人称',
    'bird_eye': '鸟瞰图',
  }
  return labels[name] || name
}

const metrics = computed(() => {
  // Metrics might be stored in run directly or in a nested object
  return {
    min_ttc: props.run?.min_ttc,
    min_distance: props.run?.min_distance,
    lane_departure: props.run?.lane_departure,
    control_instability: props.run?.control_instability,
  }
})

// 百分制安全评分 (0-100, 越高越安全)
const safetyScore = computed(() => {
  const score = props.run?.risk_score
  if (score == null) return null
  // 如果是旧的0-1格式，转换为0-100
  if (score <= 1) {
    return (1 - score) * 100
  }
  return score
})

const statusClass = computed(() => {
  const map = {
    success: 'status-success',
    failed: 'status-failed',
    timeout: 'status-timeout',
    running: 'status-running',
    pending: 'status-pending',
  }
  return map[props.run?.status] || 'status-default'
})

const statusText = computed(() => {
  const map = {
    success: '运行成功',
    failed: '运行失败',
    timeout: '运行超时',
    running: '正在运行',
    pending: '等待执行',
  }
  return map[props.run?.status] || props.run?.status
})

// 颜色根据安全评分：越高越绿，越低越红
const scoreColor = computed(() => {
  const score = safetyScore.value
  if (score == null) return 'var(--text-muted)'
  if (score >= 80) return '#4caf50'  // 80+：低风险
  if (score >= 50) return '#ff9800'  // 50-80：中风险
  if (score >= 20) return '#e65100'  // 20-50：较高风险
  return '#f44336'                    // <20：极高风险
})

const riskLevelClass = computed(() => {
  const score = safetyScore.value
  if (score == null) return 'level-unknown'
  if (score >= 80) return 'level-low'
  if (score >= 50) return 'level-medium'
  if (score >= 20) return 'level-high'
  return 'level-critical'
})

const riskLevelText = computed(() => {
  const score = safetyScore.value
  if (score == null) return '未知'
  if (score >= 80) return '低风险'
  if (score >= 50) return '中风险'
  if (score >= 20) return '较高风险'
  return '极高风险'
})

// 仪表盘弧度计算：百分制分数映射到180度
const gaugeArc = computed(() => {
  const score = safetyScore.value || 0
  const angle = Math.min(score / 100, 1) * 180
  const rad = (angle * Math.PI) / 180
  const x = 50 + 40 * Math.cos(Math.PI - rad)
  const y = 50 - 40 * Math.sin(Math.PI - rad)
  const largeArc = angle > 90 ? 1 : 0
  return `M 10 50 A 40 40 0 ${largeArc} 1 ${x} ${y}`
})

// Metric percentages for progress bars
const ttcPercent = computed(() => {
  const val = metrics.value?.min_ttc
  if (val == null || val >= 999) return 100
  return Math.min(100, (val / 10) * 100)
})

const distancePercent = computed(() => {
  const val = metrics.value?.min_distance
  if (val == null || val >= 100) return 100
  return Math.min(100, (val / 20) * 100)
})

const lanePercent = computed(() => {
  const val = metrics.value?.lane_departure
  if (val == null) return 0
  return Math.min(100, (1 - val / 2) * 100)
})

const controlPercent = computed(() => {
  const val = metrics.value?.control_instability
  if (val == null) return 100
  return Math.min(100, (1 - val) * 100)
})

function formatMetric(val, unit = '') {
  if (val == null) return '-'
  if (val >= 999) return '∞'
  return val.toFixed(2) + (unit ? ' ' + unit : '')
}

function formatTime(iso) {
  if (!iso) return '-'
  return new Date(iso).toLocaleString('zh-CN')
}
</script>

<style scoped>
.run-detail {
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

.status-overview {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px;
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
  margin-bottom: 20px;
}

.status-main {
  display: flex;
  align-items: center;
  gap: 12px;
}

.status-icon {
  width: 48px;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
}

.status-icon.status-success { background: rgba(76, 175, 80, 0.15); color: #4caf50; }
.status-icon.status-failed { background: rgba(244, 67, 54, 0.15); color: #f44336; }
.status-icon.status-timeout { background: rgba(255, 152, 0, 0.15); color: #ff9800; }
.status-icon.status-running { background: rgba(33, 150, 243, 0.15); color: #2196f3; }
.status-icon.status-pending { background: var(--bg-secondary); color: var(--text-muted); }

.status-text {
  display: flex;
  flex-direction: column;
}

.status-label {
  font-size: 16px;
  font-weight: 600;
}

.status-duration {
  font-size: 13px;
  color: var(--text-muted);
}

.status-scene {
  font-size: 13px;
  color: var(--text-muted);
}

.collision-alert {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  background: rgba(244, 67, 54, 0.1);
  border: 1px solid rgba(244, 67, 54, 0.3);
  border-radius: var(--radius-md);
  color: #f44336;
  font-weight: 500;
  margin-bottom: 20px;
}

.metric-section {
  margin-bottom: 24px;
}

.metric-section h4 {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
  margin-bottom: 12px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.risk-gauge-container {
  display: flex;
  align-items: center;
  gap: 24px;
  padding: 20px;
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
}

.risk-gauge {
  position: relative;
  width: 140px;
}

.gauge-svg {
  width: 100%;
  height: auto;
}

.gauge-value {
  position: absolute;
  bottom: 5px;
  left: 50%;
  transform: translateX(-50%);
  text-align: center;
}

.gauge-value .value {
  display: block;
  font-size: 28px;
  font-weight: 700;
}

.gauge-value .label {
  font-size: 11px;
  color: var(--text-muted);
}

.risk-level {
  flex: 1;
}

.risk-badge {
  display: inline-block;
  padding: 8px 16px;
  border-radius: var(--radius-md);
  font-weight: 600;
  font-size: 14px;
}

.risk-badge.level-critical { background: rgba(183, 28, 28, 0.18); color: #b71c1c; }
.risk-badge.level-high { background: rgba(230, 81, 0, 0.15); color: #e65100; }
.risk-badge.level-medium { background: rgba(255, 152, 0, 0.15); color: #ff9800; }
.risk-badge.level-low { background: rgba(76, 175, 80, 0.15); color: #4caf50; }
.risk-badge.level-unknown { background: var(--bg-secondary); color: var(--text-muted); }

.score-hint {
  margin-top: 8px;
  font-size: 12px;
  color: var(--text-muted);
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
}

.metric-card {
  padding: 16px;
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
}

.metric-icon {
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-sm);
  margin-bottom: 12px;
}

.metric-icon.ttc { background: rgba(33, 150, 243, 0.15); color: #2196f3; }
.metric-icon.distance { background: rgba(156, 39, 176, 0.15); color: #9c27b0; }
.metric-icon.lane { background: rgba(255, 152, 0, 0.15); color: #ff9800; }
.metric-icon.control { background: rgba(76, 175, 80, 0.15); color: #4caf50; }

.metric-info {
  margin-bottom: 10px;
}

.metric-value {
  display: block;
  font-size: 20px;
  font-weight: 600;
  margin-bottom: 2px;
}

.metric-label {
  font-size: 12px;
  color: var(--text-muted);
}

.metric-bar {
  height: 4px;
  background: var(--bg-secondary);
  border-radius: 2px;
  overflow: hidden;
}

.metric-bar-fill {
  height: 100%;
  border-radius: 2px;
  transition: width 0.3s ease;
}

.metric-bar-fill.ttc { background: #2196f3; }
.metric-bar-fill.distance { background: #9c27b0; }
.metric-bar-fill.lane { background: #ff9800; }
.metric-bar-fill.control { background: #4caf50; }

.scenario-path {
  display: block;
  padding: 12px;
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
  font-size: 12px;
  color: var(--text-secondary);
  word-break: break-all;
}

/* Video Section */
.video-section {
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.video-tabs {
  display: flex;
  gap: 4px;
  padding: 8px;
  background: var(--bg-secondary);
  border-bottom: 1px solid var(--border-color);
}

.video-tab {
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-muted);
  background: transparent;
  border: none;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all 0.15s ease;
}

.video-tab:hover {
  color: var(--text-primary);
  background: var(--bg-tertiary);
}

.video-tab.active {
  color: var(--accent);
  background: var(--accent-light);
}

.video-container {
  position: relative;
  width: 100%;
  background: #000;
}

.video-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  background: rgba(0, 0, 0, 0.7);
  color: #fff;
  font-size: 14px;
}

.video-overlay .hint {
  font-size: 12px;
  opacity: 0.8;
}

.video-overlay.video-error .hint {
  max-width: 320px;
  text-align: center;
}

.video-overlay .download-video-btn {
  margin-top: 8px;
  padding: 8px 16px;
  background: var(--accent);
  color: #fff;
  border-radius: var(--radius-sm);
  text-decoration: none;
  font-size: 13px;
  font-weight: 500;
  transition: opacity 0.2s;
}

.video-overlay .download-video-btn:hover {
  opacity: 0.9;
}

.video-player {
  width: 100%;
  max-height: 400px;
  display: block;
}

.video-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px;
  color: var(--text-muted);
  gap: 12px;
}

.video-placeholder svg {
  opacity: 0.5;
}

.video-placeholder .hint {
  font-size: 11px;
  opacity: 0.7;
}

.loading-spinner {
  width: 32px;
  height: 32px;
  border: 3px solid var(--bg-tertiary);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.timestamps {
  display: flex;
  gap: 24px;
}

.timestamp-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.ts-label {
  font-size: 11px;
  color: var(--text-muted);
}

.ts-value {
  font-size: 13px;
  color: var(--text-secondary);
}
</style>
