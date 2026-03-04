<template>
  <div class="app-layout">
    <!-- Header -->
    <header class="header">
      <div class="header-content">
        <div class="logo">
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 2L2 7l10 5 10-5-10-5z"/>
            <path d="M2 17l10 5 10-5"/>
            <path d="M2 12l10 5 10-5"/>
          </svg>
          <span>DriveForge</span>
        </div>
        <div class="header-subtitle">CARLA 场景编排平台</div>
        <div class="header-actions">
          <button class="btn btn-secondary btn-sm" @click="showConfig = !showConfig">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="3"/>
              <path d="M12 1v4m0 14v4M4.22 4.22l2.83 2.83m9.9 9.9l2.83 2.83M1 12h4m14 0h4M4.22 19.78l2.83-2.83m9.9-9.9l2.83-2.83"/>
            </svg>
            配置
          </button>
        </div>
      </div>
    </header>

    <!-- Config Panel (collapsible) -->
    <Transition name="slide">
      <ConfigPanel v-if="showConfig" @close="showConfig = false" />
    </Transition>

    <!-- Main Content -->
    <main class="main">
      <div class="main-grid" :class="{ 'has-detail': hasDetailOpen }">
        <!-- Left: Scenario Input -->
        <div class="panel panel-input">
          <ScenarioInput />
        </div>
        
        <!-- Center: Results -->
        <div class="panel panel-results">
          <ResultsTabs 
            :selected-scene="selectedScene"
            :selected-run="selectedRun"
            @select-scene="openSceneDetail"
            @select-run="openRunDetail"
          />
        </div>

        <!-- Right: Detail Panel -->
        <Transition name="slide-right">
          <div v-if="hasDetailOpen" class="panel panel-detail">
            <SceneDetail 
              v-if="selectedScene"
              :scene="selectedScene"
              @close="closeDetail"
              @select-run="openRunDetail"
            />
            <RunDetail 
              v-else-if="selectedRun"
              :run="selectedRun"
              @close="closeDetail"
            />
          </div>
        </Transition>
      </div>
    </main>

    <!-- Footer -->
    <footer class="footer">
      <div class="footer-content">
        <span class="footer-status">
          <span class="status-dot" :class="{ connected: store.connected }"></span>
          {{ store.connected ? '已连接' : '未连接' }}
        </span>
        <span class="footer-info">
          LLM: {{ store.config.llm_provider || 'openai' }}
          <template v-if="store.config.llm_model"> | {{ store.config.llm_model }}</template>
          <template v-if="store.config.llm_api_key"> | Key: ****{{ store.config.llm_api_key.slice(-4) }}</template>
          <template v-else> | <span class="text-warning">未配置 Key</span></template>
        </span>
        <span class="footer-stats">
          场景: {{ store.scenes.length }} | 运行: {{ store.runs.length }}
        </span>
        <span class="footer-version">v0.1.0</span>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useStore } from './stores/main'
import ConfigPanel from './components/ConfigPanel.vue'
import ScenarioInput from './components/ScenarioInput.vue'
import ResultsTabs from './components/ResultsTabs.vue'
import SceneDetail from './components/SceneDetail.vue'
import RunDetail from './components/RunDetail.vue'

const store = useStore()
const showConfig = ref(false)
const selectedScene = ref(null)
const selectedRun = ref(null)

const hasDetailOpen = computed(() => selectedScene.value || selectedRun.value)

function openSceneDetail(scene) {
  selectedRun.value = null
  selectedScene.value = scene
}

function openRunDetail(run) {
  selectedScene.value = null
  selectedRun.value = run
}

function closeDetail() {
  selectedScene.value = null
  selectedRun.value = null
}

onMounted(() => {
  store.loadConfig()
  store.fetchServerConfig()
  store.fetchScenes()
  store.fetchRuns()
  store.fetchSceneCategories()

  // Auto refresh runs every 10 seconds (always)
  setInterval(() => {
    store.fetchRuns()
    if (store.loading.pipeline || store.loading.batch) {
      store.fetchScenes()
    }
  }, 10000)
})
</script>

<style scoped>
.app-layout {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}

.header {
  background: var(--bg-secondary);
  border-bottom: 1px solid var(--border-color);
  padding: 0 24px;
  height: 60px;
  flex-shrink: 0;
}

.header-content {
  max-width: 1800px;
  margin: 0 auto;
  height: 100%;
  display: flex;
  align-items: center;
  gap: 24px;
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary);
}

.logo svg {
  color: var(--accent);
}

.header-subtitle {
  font-size: 13px;
  color: var(--text-muted);
  padding-left: 24px;
  border-left: 1px solid var(--border-color);
}

.header-actions {
  margin-left: auto;
}

.main {
  flex: 1;
  padding: 24px;
  overflow: hidden;
}

.main-grid {
  max-width: 1800px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: 380px 1fr;
  gap: 24px;
  height: calc(100vh - 60px - 48px - 48px);
  transition: grid-template-columns 0.3s ease;
}

.main-grid.has-detail {
  grid-template-columns: 380px 1fr 420px;
}

.panel {
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-lg);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.panel-input {
  max-height: 100%;
}

.panel-results {
  min-height: 0;
}

.panel-detail {
  min-height: 0;
}

.footer {
  background: var(--bg-secondary);
  border-top: 1px solid var(--border-color);
  padding: 12px 24px;
  flex-shrink: 0;
}

.footer-content {
  max-width: 1800px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 24px;
  font-size: 12px;
  color: var(--text-muted);
}

.footer-status {
  display: flex;
  align-items: center;
  gap: 6px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--danger);
}

.status-dot.connected {
  background: var(--success);
}

.footer-stats {
  padding: 4px 12px;
  background: var(--bg-tertiary);
  border-radius: var(--radius-sm);
}

.footer-version {
  margin-left: auto;
}

.slide-enter-active,
.slide-leave-active {
  transition: all 0.3s ease;
}

.slide-enter-from,
.slide-leave-to {
  opacity: 0;
  transform: translateY(-10px);
}

.slide-right-enter-active,
.slide-right-leave-active {
  transition: all 0.3s ease;
}

.slide-right-enter-from,
.slide-right-leave-to {
  opacity: 0;
  transform: translateX(20px);
}

@media (max-width: 1200px) {
  .main-grid {
    grid-template-columns: 1fr;
  }
  
  .main-grid.has-detail {
    grid-template-columns: 1fr 400px;
  }
  
  .panel-input {
    display: none;
  }
  
  .header-subtitle {
    display: none;
  }
}

@media (max-width: 768px) {
  .main-grid.has-detail {
    grid-template-columns: 1fr;
  }
  
  .panel-detail {
    position: fixed;
    top: 60px;
    right: 0;
    bottom: 48px;
    width: 100%;
    max-width: 400px;
    z-index: 100;
    box-shadow: -4px 0 20px rgba(0,0,0,0.2);
  }
}
</style>
