import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import axios from 'axios'

const STORAGE_KEY = 'driveforge_config'

export const useStore = defineStore('main', () => {
  // State
  const config = ref({
    api_base: 'http://localhost:8001',
    llm_provider: 'openai',
    llm_api_key: '',
    llm_model: '',
    llm_base_url: '',
    ad_system: 'autopilot',
    ad_config: {
      // Apollo 配置（支持远程）
      apollo_root: '',
      dreamview_host: 'localhost',
      dreamview_port: 8888,
      cyber_master_ip: 'localhost',
      // Autoware 配置
      autoware_root: '',
      ros_domain_id: 0,
      map_path: '',
    },
    // CARLA 配置
    carla_host: 'localhost',
    carla_port: 2000,
    carla_mode: 'simulate',
    carla_sim_duration: 20,
  })
  const providers = ref([])
  const connected = ref(false)
  const scenes = ref([])
  const runs = ref([])
  const loading = ref({
    pipeline: false,
    batch: false,
    scenes: false,
    runs: false,
  })

  // API client (5 minute timeout for CARLA simulations)
  const api = computed(() => {
    return axios.create({
      baseURL: config.value.api_base,
      timeout: 300000,  // 5 minutes for long CARLA runs
    })
  })

  // Load config from localStorage
  function loadConfig() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY)
      if (saved) {
        const parsed = JSON.parse(saved)
        Object.assign(config.value, parsed)
      }
    } catch (e) {
      console.error('Failed to load config:', e)
    }
  }

  // Save config to localStorage
  function saveConfig() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(config.value))
    } catch (e) {
      console.error('Failed to save config:', e)
    }
  }

  // Update config
  function updateConfig(updates) {
    Object.assign(config.value, updates)
    saveConfig()
  }

  // Fetch server config
  async function fetchServerConfig() {
    try {
      const res = await api.value.get('/api/config/')
      if (res.data.providers) {
        providers.value = res.data.providers
      }
      if (res.data.current && !config.value.llm_provider) {
        config.value.llm_provider = res.data.current.llm_provider || 'openai'
      }
      connected.value = true
    } catch (e) {
      connected.value = false
      console.error('Failed to fetch server config:', e)
    }
  }

  const sceneCategoryFilter = ref(null)

  // Fetch scenes（可选按分类筛选；不传则用 sceneCategoryFilter）
  async function fetchScenes(category = null) {
    loading.value.scenes = true
    const cat = category !== null && category !== undefined ? category : sceneCategoryFilter.value
    try {
      const params = { limit: 50 }
      if (cat) params.category = cat
      const res = await api.value.get('/api/scenes/', { params })
      scenes.value = res.data
      connected.value = true
    } catch (e) {
      connected.value = false
      console.error('Failed to fetch scenes:', e)
    } finally {
      loading.value.scenes = false
    }
  }

  // 场景库分类列表（用于下拉）
  const sceneCategories = ref([])
  async function fetchSceneCategories() {
    try {
      const res = await api.value.get('/api/scenes/categories/list')
      sceneCategories.value = res.data || []
    } catch (e) {
      sceneCategories.value = []
    }
  }

  // 更新场景分类/标签
  async function updateScene(sceneId, payload) {
    try {
      const res = await api.value.patch(`/api/scenes/${sceneId}`, payload)
      const idx = scenes.value.findIndex(s => s.id === sceneId)
      if (idx >= 0) scenes.value[idx] = res.data
      return { success: true, data: res.data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      return { success: false, error: msg }
    }
  }

  // 导出场景为 JSON
  async function exportScene(sceneId) {
    try {
      const res = await api.value.get(`/api/scenes/${sceneId}/export`)
      return { success: true, data: res.data }
    } catch (e) {
      return { success: false, error: e.message }
    }
  }

  // 导入场景
  async function importScenes(payload) {
    try {
      const res = await api.value.post('/api/scenes/import', payload)
      await fetchScenes()
      await fetchSceneCategories()
      return { success: true, data: res.data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      return { success: false, error: msg }
    }
  }

  // Fetch runs
  async function fetchRuns(sceneId = null) {
    loading.value.runs = true
    try {
      const params = { limit: 100 }
      if (sceneId) params.scene_id = sceneId
      const res = await api.value.get('/api/runs/', { params })
      runs.value = res.data
      connected.value = true
    } catch (e) {
      connected.value = false
      console.error('Failed to fetch runs:', e)
    } finally {
      loading.value.runs = false
    }
  }

  // Build AD config for API calls
  function buildAdConfig() {
    const cfg = config.value
    if (cfg.ad_system === 'autopilot') {
      return null  // Use default autopilot
    }
    
    const adConfig = {}
    if (cfg.ad_system === 'apollo') {
      if (cfg.ad_config.apollo_root) adConfig.apollo_root = cfg.ad_config.apollo_root
      if (cfg.ad_config.cyber_master_ip) adConfig.cyber_master_ip = cfg.ad_config.cyber_master_ip
    } else if (cfg.ad_system === 'autoware') {
      if (cfg.ad_config.autoware_root) adConfig.autoware_root = cfg.ad_config.autoware_root
      if (cfg.ad_config.ros_domain_id !== undefined) adConfig.ros_domain_id = cfg.ad_config.ros_domain_id
      if (cfg.ad_config.map_path) adConfig.map_path = cfg.ad_config.map_path
    }
    
    return Object.keys(adConfig).length > 0 ? adConfig : null
  }

  // Run single pipeline
  async function runPipeline(naturalText, map = undefined, scenarioMode = undefined) {
    loading.value.pipeline = true
    try {
      const body = {
        natural_text: naturalText,
        map: map || undefined,
        scenario_mode: scenarioMode || undefined,
        llm_provider: config.value.llm_provider,
        llm_api_key: config.value.llm_api_key || undefined,
        llm_model: config.value.llm_model || undefined,
        llm_base_url: config.value.llm_base_url || undefined,
        ad_system: config.value.ad_system || undefined,
        ad_config: buildAdConfig(),
      }
      const res = await api.value.post('/api/pipeline/', body)
      await fetchScenes()
      await fetchRuns()
      return { success: true, data: res.data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      return { success: false, error: msg }
    } finally {
      loading.value.pipeline = false
    }
  }

  // Run batch pipeline (background execution with polling)
  async function runBatch(naturalText, numSamples, paramRanges = null, map = undefined) {
    loading.value.batch = true
    try {
      const body = {
        natural_text: naturalText,
        map: map || undefined,
        num_samples: numSamples,
        param_ranges: paramRanges,
        llm_provider: config.value.llm_provider,
        llm_api_key: config.value.llm_api_key || undefined,
        llm_model: config.value.llm_model || undefined,
        llm_base_url: config.value.llm_base_url || undefined,
        ad_system: config.value.ad_system || undefined,
        ad_config: buildAdConfig(),
      }
      const res = await api.value.post('/api/batch/', body)
      const batchRunIds = res.data.run_ids || []
      await fetchScenes()
      await fetchRuns()

      // Keep polling until all batch runs reach a terminal status
      if (batchRunIds.length > 0) {
        const poll = setInterval(async () => {
          await fetchRuns()
          const allDone = batchRunIds.every(rid => {
            const r = runs.value.find(run => run.id === rid)
            return r && r.status !== 'pending' && r.status !== 'running'
          })
          if (allDone) {
            clearInterval(poll)
            loading.value.batch = false
          }
        }, 3000)
      } else {
        loading.value.batch = false
      }

      return { success: true, data: res.data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      loading.value.batch = false
      return { success: false, error: msg }
    }
  }

  // Delete a single scene (and its runs)
  async function deleteScene(sceneId) {
    try {
      await api.value.delete(`/api/scenes/${sceneId}`)
      await fetchScenes()
      await fetchRuns()
      return { success: true }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      return { success: false, error: msg }
    }
  }

  // Delete a single run
  async function deleteRun(runId) {
    try {
      await api.value.delete(`/api/runs/${runId}`)
      await fetchRuns()
      return { success: true }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      return { success: false, error: msg }
    }
  }

  // Delete all scenes (with confirmation)
  async function deleteAllScenes() {
    try {
      await api.value.delete('/api/scenes/', { params: { confirm: true } })
      await fetchScenes()
      await fetchRuns()
      return { success: true }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      return { success: false, error: msg }
    }
  }

  // Delete all runs (with confirmation) or runs for a specific scene
  async function deleteAllRuns(sceneId = null) {
    try {
      const params = sceneId ? { scene_id: sceneId } : { confirm: true }
      await api.value.delete('/api/runs/', { params })
      await fetchRuns()
      return { success: true }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      return { success: false, error: msg }
    }
  }

  // Re-run an existing scene (skip LLM, reuse DSL)
  async function rerunScene(sceneId) {
    loading.value.pipeline = true
    try {
      const body = {
        scene_id: sceneId,
        ad_system: config.value.ad_system || undefined,
        ad_config: buildAdConfig(),
      }
      const res = await api.value.post('/api/pipeline/rerun', body)
      await fetchScenes()
      await fetchRuns()
      return { success: true, data: res.data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      return { success: false, error: msg }
    } finally {
      loading.value.pipeline = false
    }
  }

  // Fetch recording info for a run
  async function fetchRecording(runId) {
    try {
      const res = await api.value.get(`/api/recordings/${runId}`)
      return { success: true, data: res.data }
    } catch (e) {
      return { success: false, error: e.message }
    }
  }

  // Retry interrupted runs (status was 'running' when server crashed)
  async function retryInterruptedRuns(sceneId = null) {
    loading.value.batch = true
    try {
      const params = sceneId ? { scene_id: sceneId } : {}
      const res = await api.value.post('/api/batch/retry-interrupted', null, { params })
      await fetchRuns()

      // Poll until done
      const runIds = res.data.run_ids || []
      if (runIds.length > 0) {
        const poll = setInterval(async () => {
          await fetchRuns()
          const allDone = runIds.every(rid => {
            const r = runs.value.find(run => run.id === rid)
            return r && r.status !== 'pending' && r.status !== 'running'
          })
          if (allDone) {
            clearInterval(poll)
            loading.value.batch = false
          }
        }, 3000)
      } else {
        loading.value.batch = false
      }

      return { success: true, data: res.data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      loading.value.batch = false
      return { success: false, error: msg }
    }
  }

  // Reset run status (without executing)
  async function resetRunStatus(runId = null, sceneId = null, fromStatus = 'running', toStatus = 'pending') {
    try {
      const params = { from_status: fromStatus, to_status: toStatus }
      if (runId) params.run_id = runId
      if (sceneId) params.scene_id = sceneId
      const res = await api.value.post('/api/batch/reset-status', null, { params })
      await fetchRuns()
      return { success: true, data: res.data }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message
      return { success: false, error: msg }
    }
  }

  return {
    config,
    providers,
    connected,
    scenes,
    runs,
    loading,
    sceneCategoryFilter,
    sceneCategories,
    loadConfig,
    saveConfig,
    updateConfig,
    fetchServerConfig,
    fetchScenes,
    fetchSceneCategories,
    fetchRuns,
    runPipeline,
    runBatch,
    rerunScene,
    updateScene,
    exportScene,
    importScenes,
    deleteScene,
    deleteRun,
    deleteAllScenes,
    deleteAllRuns,
    fetchRecording,
    retryInterruptedRuns,
    resetRunStatus,
  }
})
