<template>
  <div class="scenario-input">
    <div class="panel-header">
      <h2>场景生成</h2>
    </div>

    <div class="panel-body">
      <!-- Mode Toggle -->
      <div class="mode-toggle">
        <button 
          :class="['toggle-btn', { active: mode === 'single' }]"
          @click="mode = 'single'"
        >
          单条执行
        </button>
        <button 
          :class="['toggle-btn', { active: mode === 'batch' }]"
          @click="mode = 'batch'"
        >
          批量扩展
        </button>
      </div>

      <!-- Natural Language Input -->
      <div class="form-group">
        <label class="label">自然语言描述</label>
        <textarea 
          class="input"
          v-model="naturalText"
          placeholder="例：雨天十字路口，左侧车辆突然右转"
          rows="4"
        ></textarea>
      </div>

      <!-- Scenario generation type -->
      <div class="form-group">
        <label class="label">场景生成类型</label>
        <select class="input" v-model="selectedScenarioMode">
          <option v-for="opt in scenarioModeOptions" :key="opt.id" :value="opt.id">
            {{ opt.name }}
          </option>
        </select>
        <p v-if="selectedScenarioMode === 'minitsc'" class="form-hint">根据描述自动选择场景类型并补全参数</p>
      </div>

      <!-- Map selection -->
      <div class="form-group">
        <label class="label">地图</label>
        <select class="input" v-model="selectedMap">
          <option value="">默认 / 随机</option>
          <option v-for="m in CARLA_MAPS" :key="m" :value="m">{{ m }}</option>
        </select>
      </div>

      <!-- Batch Options -->
      <Transition name="fade">
        <div v-if="mode === 'batch'" class="batch-options">
          <div class="form-group">
            <label class="label">采样数量</label>
            <input 
              type="number" 
              class="input"
              v-model.number="numSamples"
              min="1"
              max="100"
            />
          </div>
          
          <div class="param-ranges">
            <label class="label">参数范围 <span class="text-muted">(可选)</span></label>
            <div class="range-row" v-for="(range, key) in paramRanges" :key="key">
              <span class="range-label">{{ rangeLabels[key] }}</span>
              <input type="number" class="input range-input" v-model.number="range[0]" :step="rangeSteps[key]" />
              <span class="range-sep">~</span>
              <input type="number" class="input range-input" v-model.number="range[1]" :step="rangeSteps[key]" />
              <button class="range-remove" @click="removeRange(key)">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M18 6L6 18M6 6l12 12"/>
                </svg>
              </button>
            </div>
            <div class="add-range">
              <select class="input" v-model="newRangeKey" style="flex:1">
                <option value="">添加参数...</option>
                <option v-for="opt in availableRanges" :key="opt.key" :value="opt.key">
                  {{ opt.label }}
                </option>
              </select>
              <button class="btn btn-secondary btn-sm" @click="addRange" :disabled="!newRangeKey">
                添加
              </button>
            </div>
          </div>
        </div>
      </Transition>

      <!-- Status Message -->
      <div v-if="statusMsg" :class="['status-msg', statusType]">
        {{ statusMsg }}
      </div>
    </div>

    <div class="panel-footer">
      <button 
        class="btn btn-primary"
        :disabled="!naturalText.trim() || isLoading"
        @click="execute"
      >
        <svg v-if="isLoading" class="spin" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M12 2v4m0 12v4M4.93 4.93l2.83 2.83m8.48 8.48l2.83 2.83M2 12h4m12 0h4M4.93 19.07l2.83-2.83m8.48-8.48l2.83-2.83"/>
        </svg>
        <span v-else>
          {{ mode === 'single' ? '执行流水线' : '提交批量任务' }}
        </span>
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useStore } from '../stores/main'

const store = useStore()

const CARLA_MAPS = ['Town01', 'Town02', 'Town03', 'Town04', 'Town05', 'Town06', 'Town07']

const mode = ref('single')
const naturalText = ref('')
const selectedMap = ref('')
const selectedScenarioMode = ref('simple')

const scenarioModeOptions = [
  { id: 'simple', name: '简单模式' },
  { id: 'minitsc', name: '智能场景类型' },
]
const numSamples = ref(10)
const paramRanges = ref({})
const newRangeKey = ref('')
const statusMsg = ref('')
const statusType = ref('')

const rangeLabels = {
  speed: '车速 (km/h)',
  rain: '降雨强度',
  trigger_distance: '触发距离 (m)',
}

const rangeSteps = {
  speed: 5,
  rain: 0.1,
  trigger_distance: 1,
}

const rangeDefaults = {
  speed: [30, 60],
  rain: [0.4, 0.9],
  trigger_distance: [10, 25],
}

const availableRanges = computed(() => {
  return Object.keys(rangeLabels)
    .filter(k => !(k in paramRanges.value))
    .map(k => ({ key: k, label: rangeLabels[k] }))
})

const isLoading = computed(() => store.loading.pipeline || store.loading.batch)

function addRange() {
  if (newRangeKey.value && rangeDefaults[newRangeKey.value]) {
    paramRanges.value[newRangeKey.value] = [...rangeDefaults[newRangeKey.value]]
    newRangeKey.value = ''
  }
}

function removeRange(key) {
  delete paramRanges.value[key]
}

async function execute() {
  if (!naturalText.value.trim()) return
  
  statusMsg.value = ''
  statusType.value = ''

  const map = selectedMap.value ? selectedMap.value : undefined
  const scenarioMode = selectedScenarioMode.value === 'simple' ? undefined : selectedScenarioMode.value
  let result
  if (mode.value === 'single') {
    result = await store.runPipeline(naturalText.value, map, scenarioMode)
  } else {
    const ranges = Object.keys(paramRanges.value).length > 0 ? paramRanges.value : null
    result = await store.runBatch(naturalText.value, numSamples.value, ranges, map)
  }

  if (result.success) {
    statusType.value = 'success'
    if (mode.value === 'single') {
      statusMsg.value = `Scene ${result.data.scene_id} Run ${result.data.run_id} 状态: ${result.data.status}`
    } else {
      statusMsg.value = `Scene ${result.data.scene_id} 已创建 ${result.data.run_ids.length} 个运行任务`
    }
  } else {
    statusType.value = 'error'
    statusMsg.value = `失败: ${result.error}`
  }
}
</script>

<style scoped>
.scenario-input {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.panel-header {
  padding: 16px 20px;
  border-bottom: 1px solid var(--border-color);
}

.panel-header h2 {
  font-size: 15px;
  font-weight: 600;
}

.panel-body {
  flex: 1;
  padding: 20px;
  overflow-y: auto;
}

.panel-footer {
  padding: 16px 20px;
  border-top: 1px solid var(--border-color);
}

.panel-footer .btn {
  width: 100%;
}

.mode-toggle {
  display: flex;
  background: var(--bg-tertiary);
  border-radius: var(--radius-md);
  padding: 4px;
  margin-bottom: 20px;
}

.toggle-btn {
  flex: 1;
  padding: 8px 16px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
  background: transparent;
  border-radius: var(--radius-sm);
}

.toggle-btn.active {
  background: var(--accent);
  color: white;
}

.toggle-btn:hover:not(.active) {
  color: var(--text-primary);
}

.form-hint {
  margin-top: 6px;
  font-size: 12px;
  color: var(--text-muted);
}

.batch-options {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border-color);
}

.param-ranges {
  margin-top: 16px;
}

.range-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.range-label {
  font-size: 13px;
  color: var(--text-secondary);
  min-width: 100px;
}

.range-input {
  width: 80px;
  text-align: center;
}

.range-sep {
  color: var(--text-muted);
}

.range-remove {
  background: transparent;
  color: var(--text-muted);
  padding: 4px;
  border-radius: var(--radius-sm);
}

.range-remove:hover {
  color: var(--danger);
  background: var(--danger-light);
}

.add-range {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.status-msg {
  margin-top: 16px;
  padding: 12px;
  border-radius: var(--radius-md);
  font-size: 13px;
}

.status-msg.success {
  background: var(--success-light);
  color: var(--success);
}

.status-msg.error {
  background: var(--danger-light);
  color: var(--danger);
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.fade-enter-active,
.fade-leave-active {
  transition: all 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
  transform: translateY(-10px);
}
</style>
