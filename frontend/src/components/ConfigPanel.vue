<template>
  <div class="config-overlay" @click.self="$emit('close')">
    <div class="config-panel card">
      <div class="config-header">
        <h3>配置</h3>
        <button class="close-btn" @click="$emit('close')">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M18 6L6 18M6 6l12 12"/>
          </svg>
        </button>
      </div>
      
      <!-- Tab Navigation -->
      <div class="tab-nav">
        <button 
          v-for="tab in tabs" 
          :key="tab.id"
          class="tab-btn"
          :class="{ active: activeTab === tab.id }"
          @click="activeTab = tab.id"
        >
          <component :is="tab.icon" class="tab-icon" />
          <span>{{ tab.name }}</span>
        </button>
      </div>
      
      <div class="config-body">
        <!-- 连接设置 Tab -->
        <div v-show="activeTab === 'connection'" class="tab-content">
          <div class="form-group">
            <label class="label">API 地址</label>
            <input 
              type="text" 
              class="input"
              v-model="localConfig.api_base"
              placeholder="http://localhost:8001"
            />
            <p class="hint">DriveForge 后端服务地址</p>
          </div>
          
          <div class="connection-status">
            <div class="status-indicator" :class="{ connected: store.connected }">
              <span class="status-dot"></span>
              <span>{{ store.connected ? '已连接' : '未连接' }}</span>
            </div>
            <button class="btn btn-sm" @click="testConnection">测试连接</button>
          </div>
        </div>

        <!-- LLM 配置 Tab -->
        <div v-show="activeTab === 'llm'" class="tab-content">
          <div class="form-group">
            <label class="label">提供商</label>
            <div class="provider-grid">
              <button
                v-for="p in defaultProviders"
                :key="p.id"
                class="provider-card"
                :class="{ active: localConfig.llm_provider === p.id }"
                @click="localConfig.llm_provider = p.id"
              >
                <span class="provider-name">{{ p.name }}</span>
                <span class="provider-model">{{ p.default_model || '自定义' }}</span>
              </button>
            </div>
          </div>
          
          <div class="form-group">
            <label class="label">API Key</label>
            <div class="input-with-toggle">
              <input 
                :type="showApiKey ? 'text' : 'password'" 
                class="input"
                v-model="localConfig.llm_api_key"
                :placeholder="apiKeyPlaceholder"
              />
              <button class="toggle-visibility" @click="showApiKey = !showApiKey" type="button">
                <svg v-if="showApiKey" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M17.94 17.94A10.07 10.07 0 0112 20c-7 0-11-8-11-8a18.45 18.45 0 015.06-5.94M9.9 4.24A9.12 9.12 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.16 3.19m-6.72-1.07a3 3 0 11-4.24-4.24"/>
                  <line x1="1" y1="1" x2="23" y2="23"/>
                </svg>
                <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
                  <circle cx="12" cy="12" r="3"/>
                </svg>
              </button>
            </div>
            <p class="hint">{{ apiKeyHint }}</p>
          </div>
          
          <div class="form-row">
            <div class="form-group flex-1">
              <label class="label">模型 <span class="text-muted">(可选)</span></label>
              <input 
                type="text" 
                class="input"
                v-model="localConfig.llm_model"
                :placeholder="modelPlaceholder"
              />
            </div>
          </div>
          
          <div class="form-group">
            <label class="label">Base URL <span class="text-muted">(可选)</span></label>
            <input 
              type="text" 
              class="input"
              v-model="localConfig.llm_base_url"
              placeholder="https://api.example.com/v1"
            />
            <p class="hint">自定义 API 端点，留空使用默认地址</p>
          </div>
        </div>

        <!-- 自动驾驶系统 Tab -->
        <div v-show="activeTab === 'ad'" class="tab-content">
          <div class="form-group">
            <label class="label">自动驾驶系统</label>
            <div class="ad-system-grid">
              <button
                v-for="ad in adSystemOptions"
                :key="ad.id"
                class="ad-system-card"
                :class="{ active: localConfig.ad_system === ad.id }"
                @click="localConfig.ad_system = ad.id"
              >
                <div class="ad-icon">
                  <svg v-if="ad.id === 'autopilot'" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <circle cx="12" cy="12" r="10"/>
                    <path d="M12 6v6l4 2"/>
                  </svg>
                  <svg v-else-if="ad.id === 'apollo'" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M12 2L2 7l10 5 10-5-10-5z"/>
                    <path d="M2 17l10 5 10-5"/>
                    <path d="M2 12l10 5 10-5"/>
                  </svg>
                  <svg v-else width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <rect x="3" y="3" width="18" height="18" rx="2"/>
                    <path d="M9 3v18"/>
                    <path d="M15 3v18"/>
                    <path d="M3 9h18"/>
                    <path d="M3 15h18"/>
                  </svg>
                </div>
                <span class="ad-name">{{ ad.name }}</span>
                <span class="ad-desc">{{ ad.desc }}</span>
              </button>
            </div>
          </div>
          
          <!-- Apollo 配置 -->
          <div v-if="localConfig.ad_system === 'apollo'" class="ad-config-section">
            <h5>Apollo 连接设置</h5>
            
            <!-- 快速选择 -->
            <div class="form-group">
              <label class="label">部署位置</label>
              <div class="deployment-toggle">
                <button 
                  class="deploy-btn" 
                  :class="{ active: !isRemoteApollo }"
                  @click="setLocalApollo"
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <rect x="2" y="3" width="20" height="14" rx="2"/>
                    <path d="M8 21h8"/>
                    <path d="M12 17v4"/>
                  </svg>
                  本地
                </button>
                <button 
                  class="deploy-btn" 
                  :class="{ active: isRemoteApollo }"
                  @click="setRemoteApollo"
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <rect x="2" y="2" width="20" height="8" rx="2"/>
                    <rect x="2" y="14" width="20" height="8" rx="2"/>
                    <path d="M6 6h.01"/>
                    <path d="M6 18h.01"/>
                  </svg>
                  远程服务器
                </button>
              </div>
            </div>
            
            <div class="form-row">
              <div class="form-group flex-2">
                <label class="label">
                  {{ isRemoteApollo ? 'Apollo 服务器 IP' : 'Dreamview 主机' }}
                </label>
                <input 
                  type="text" 
                  class="input"
                  v-model="localConfig.ad_config.dreamview_host"
                  :placeholder="isRemoteApollo ? '192.168.1.100' : 'localhost'"
                />
                <p class="hint" v-if="isRemoteApollo">远程 Apollo 服务器的 IP 地址</p>
              </div>
              <div class="form-group flex-1">
                <label class="label">端口</label>
                <input 
                  type="number" 
                  class="input"
                  v-model.number="localConfig.ad_config.dreamview_port"
                  placeholder="8888"
                />
              </div>
            </div>
            
            <div class="form-group" v-if="isRemoteApollo">
              <label class="label">Cyber Master IP <span class="text-muted">(通常与服务器 IP 相同)</span></label>
              <input 
                type="text" 
                class="input"
                v-model="localConfig.ad_config.cyber_master_ip"
                :placeholder="localConfig.ad_config.dreamview_host || '192.168.1.100'"
              />
            </div>
            
            <div class="form-group" v-if="!isRemoteApollo">
              <label class="label">Apollo Root <span class="text-muted">(本地安装路径)</span></label>
              <input 
                type="text" 
                class="input"
                v-model="localConfig.ad_config.apollo_root"
                placeholder="/apollo"
              />
            </div>
            
            <!-- 远程连接提示 -->
            <div v-if="isRemoteApollo" class="info-box warning">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
                <line x1="12" y1="9" x2="12" y2="13"/>
                <line x1="12" y1="17" x2="12.01" y2="17"/>
              </svg>
              <div class="info-content">
                <div>远程连接注意事项：</div>
                <div class="info-sub">1. 确保远程服务器防火墙开放 8888 端口</div>
                <div class="info-sub">2. 可在浏览器访问 http://{{ localConfig.ad_config.dreamview_host || '远程IP' }}:8888 验证</div>
              </div>
            </div>
            
            <!-- Apollo 连接测试 -->
            <div class="connection-test-section">
              <button 
                class="btn btn-sm" 
                :class="{ 'btn-loading': adCheckLoading }"
                @click="checkApolloConnection"
                :disabled="adCheckLoading"
              >
                <svg v-if="!adCheckLoading" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
                  <polyline points="22 4 12 14.01 9 11.01"/>
                </svg>
                <span v-if="adCheckLoading">检查中...</span>
                <span v-else>测试连接</span>
              </button>
              
              <div v-if="adCheckResult" class="connection-result" :class="adCheckResult.status">
                <div class="result-header">
                  <span class="status-badge" :class="adCheckResult.status">
                    {{ adCheckResult.status === 'connected' ? '已连接' : 
                       adCheckResult.status === 'partial' ? '部分连接' : '未连接' }}
                  </span>
                </div>
                <div class="result-details" v-if="adCheckResult.details">
                  <div class="detail-item" v-if="adCheckResult.details.dreamview">
                    <span class="detail-label">Dreamview:</span>
                    <span :class="adCheckResult.details.dreamview.connected ? 'text-success' : 'text-error'">
                      {{ adCheckResult.details.dreamview.connected ? '可访问' : '不可用' }}
                    </span>
                  </div>
                  <div class="detail-item" v-if="adCheckResult.details.cyber_rt">
                    <span class="detail-label">Cyber RT:</span>
                    <span :class="adCheckResult.details.cyber_rt.connected ? 'text-success' : 'text-error'">
                      {{ adCheckResult.details.cyber_rt.connected ? '已连接' : 
                         adCheckResult.details.cyber_rt.cyber_available ? '初始化失败' : '未安装' }}
                    </span>
                  </div>
                  <div class="detail-item" v-if="adCheckResult.details.modules && Object.keys(adCheckResult.details.modules).length">
                    <span class="detail-label">模块状态:</span>
                    <span class="modules-list">
                      {{ Object.keys(adCheckResult.details.modules).length }} 个模块
                    </span>
                  </div>
                </div>
                <div class="recommendations" v-if="adCheckResult.recommendations && adCheckResult.recommendations.length">
                  <div class="rec-title">建议：</div>
                  <ul>
                    <li v-for="(rec, idx) in adCheckResult.recommendations" :key="idx">{{ rec }}</li>
                  </ul>
                </div>
              </div>
            </div>
            
            <div class="info-box">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="12" cy="12" r="10"/>
                <path d="M12 16v-4"/>
                <path d="M12 8h.01"/>
              </svg>
              <div class="info-content">
                <div>需要 Apollo 7.0+ 环境</div>
                <div class="info-sub">Dreamview 默认端口 8888，可通过 http://localhost:8888 访问</div>
              </div>
            </div>
          </div>
          
          <!-- Autoware 配置 -->
          <div v-if="localConfig.ad_system === 'autoware'" class="ad-config-section">
            <h5>Autoware 配置</h5>
            <div class="form-group">
              <label class="label">Autoware Root</label>
              <input 
                type="text" 
                class="input"
                v-model="localConfig.ad_config.autoware_root"
                placeholder="/autoware"
              />
            </div>
            <div class="form-row">
              <div class="form-group flex-1">
                <label class="label">ROS Domain ID</label>
                <input 
                  type="number" 
                  class="input"
                  v-model.number="localConfig.ad_config.ros_domain_id"
                  placeholder="0"
                />
              </div>
            </div>
            <div class="form-group">
              <label class="label">HD Map Path <span class="text-muted">(可选)</span></label>
              <input 
                type="text" 
                class="input"
                v-model="localConfig.ad_config.map_path"
                placeholder="/path/to/hd_map"
              />
            </div>
            <div class="info-box">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="12" cy="12" r="10"/>
                <path d="M12 16v-4"/>
                <path d="M12 8h.01"/>
              </svg>
              <span>需要 Autoware Universe 和 ROS 2 Humble/Iron</span>
            </div>
          </div>
          
          <!-- Autopilot 说明 -->
          <div v-if="localConfig.ad_system === 'autopilot'" class="ad-config-section">
            <div class="info-box success">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
                <polyline points="22 4 12 14.01 9 11.01"/>
              </svg>
              <span>使用 CARLA 内置的 Traffic Manager 进行自动驾驶，无需额外配置</span>
            </div>
          </div>
        </div>

        <!-- CARLA 配置 Tab -->
        <div v-show="activeTab === 'carla'" class="tab-content">
          <div class="form-row">
            <div class="form-group flex-2">
              <label class="label">CARLA 主机</label>
              <input 
                type="text" 
                class="input"
                v-model="localConfig.carla_host"
                placeholder="localhost"
              />
            </div>
            <div class="form-group flex-1">
              <label class="label">端口</label>
              <input 
                type="number" 
                class="input"
                v-model.number="localConfig.carla_port"
                placeholder="2000"
              />
            </div>
          </div>
          
          <div class="form-group">
            <label class="label">运行模式</label>
            <div class="mode-toggle">
              <button 
                class="mode-btn" 
                :class="{ active: localConfig.carla_mode === 'simulate' }"
                @click="localConfig.carla_mode = 'simulate'"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <rect x="2" y="3" width="20" height="14" rx="2"/>
                  <path d="M8 21h8"/>
                  <path d="M12 17v4"/>
                </svg>
                <span>模拟模式</span>
              </button>
              <button 
                class="mode-btn" 
                :class="{ active: localConfig.carla_mode === 'real' }"
                @click="localConfig.carla_mode = 'real'"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
                  <polyline points="14 2 14 8 20 8"/>
                  <line x1="16" y1="13" x2="8" y2="13"/>
                  <line x1="16" y1="17" x2="8" y2="17"/>
                  <polyline points="10 9 9 9 8 9"/>
                </svg>
                <span>真实模式</span>
              </button>
            </div>
          </div>
          
          <div class="form-group">
            <label class="label">仿真时长 (秒)</label>
            <input 
              type="number" 
              class="input"
              v-model.number="localConfig.carla_sim_duration"
              placeholder="20"
              min="5"
              max="300"
            />
            <p class="hint">单次场景最大运行时间，范围 5-300 秒</p>
          </div>
          
          <div class="info-box" :class="{ warning: localConfig.carla_mode === 'real' }">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="10"/>
              <path d="M12 16v-4"/>
              <path d="M12 8h.01"/>
            </svg>
            <span v-if="localConfig.carla_mode === 'simulate'">
              模拟模式不需要真实 CARLA 服务器，返回基于配置的模拟数据
            </span>
            <span v-else>
              真实模式需要运行 CARLA 服务器，请确保已正确启动
            </span>
          </div>
        </div>
      </div>

      <div class="config-footer">
        <button class="btn btn-secondary" @click="$emit('close')">取消</button>
        <button class="btn btn-primary" @click="save">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/>
            <polyline points="17 21 17 13 7 13 7 21"/>
            <polyline points="7 3 7 8 15 8"/>
          </svg>
          保存配置
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, h } from 'vue'
import { useStore } from '../stores/main'

const emit = defineEmits(['close'])
const store = useStore()

const activeTab = ref('connection')

const tabs = [
  { 
    id: 'connection', 
    name: '连接', 
    icon: {
      render() {
        return h('svg', { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
          h('path', { d: 'M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71' }),
          h('path', { d: 'M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71' })
        ])
      }
    }
  },
  { 
    id: 'llm', 
    name: 'LLM', 
    icon: {
      render() {
        return h('svg', { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
          h('path', { d: 'M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z' })
        ])
      }
    }
  },
  { 
    id: 'ad', 
    name: '自动驾驶', 
    icon: {
      render() {
        return h('svg', { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
          h('path', { d: 'M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2' }),
          h('circle', { cx: 7, cy: 17, r: 2 }),
          h('path', { d: 'M9 17h6' }),
          h('circle', { cx: 17, cy: 17, r: 2 })
        ])
      }
    }
  },
  { 
    id: 'carla', 
    name: 'CARLA', 
    icon: {
      render() {
        return h('svg', { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
          h('rect', { x: 2, y: 3, width: 20, height: 14, rx: 2, ry: 2 }),
          h('line', { x1: 8, y1: 21, x2: 16, y2: 21 }),
          h('line', { x1: 12, y1: 17, x2: 12, y2: 21 })
        ])
      }
    }
  },
]

const localConfig = ref({
  api_base: '',
  llm_provider: 'openai',
  llm_api_key: '',
  llm_model: '',
  llm_base_url: '',
  ad_system: 'autopilot',
  ad_config: {
    apollo_root: '',
    cyber_master_ip: 'localhost',
    dreamview_host: 'localhost',
    dreamview_port: 8888,
    autoware_root: '',
    ros_domain_id: 0,
    map_path: '',
  },
  carla_host: 'localhost',
  carla_port: 2000,
  carla_mode: 'simulate',
  carla_sim_duration: 20,
})

const showApiKey = ref(false)
const adCheckLoading = ref(false)
const adCheckResult = ref(null)

const defaultProviders = [
  { id: 'openai', name: 'OpenAI', default_model: 'gpt-4o-mini' },
  { id: 'deepseek', name: 'DeepSeek', default_model: 'deepseek-chat' },
  { id: 'qwen', name: '通义千问', default_model: 'qwen-turbo' },
  { id: 'doubao', name: '豆包', default_model: 'doubao-pro-32k' },
  { id: 'volcengine', name: '火山引擎', default_model: 'doubao-pro-32k' },
  { id: 'zhipu', name: '智谱 GLM', default_model: 'glm-4-flash' },
  { id: 'custom', name: '自定义', default_model: '' },
]

const adSystemOptions = [
  { id: 'autopilot', name: 'CARLA Autopilot', desc: '内置自动驾驶' },
  { id: 'apollo', name: 'Apollo', desc: '百度自动驾驶' },
  { id: 'autoware', name: 'Autoware', desc: '开源 ROS 2' },
]

// 判断是否是远程 Apollo
const isRemoteApollo = computed(() => {
  const host = localConfig.value.ad_config.dreamview_host
  return host && host !== 'localhost' && host !== '127.0.0.1' && host !== ''
})

function setLocalApollo() {
  localConfig.value.ad_config.dreamview_host = 'localhost'
  localConfig.value.ad_config.cyber_master_ip = 'localhost'
}

function setRemoteApollo() {
  // 如果当前是 localhost，清空以提示用户输入远程 IP
  if (!isRemoteApollo.value) {
    localConfig.value.ad_config.dreamview_host = ''
    localConfig.value.ad_config.cyber_master_ip = ''
  }
}

const modelPlaceholder = computed(() => {
  const p = defaultProviders.find(x => x.id === localConfig.value.llm_provider)
  return p?.default_model ? `默认: ${p.default_model}` : '输入模型名称'
})

const apiKeyPlaceholder = computed(() => {
  const hints = {
    openai: 'sk-...',
    deepseek: 'sk-...',
    qwen: 'sk-... (DashScope)',
    doubao: '字节豆包 API Key',
    volcengine: '火山引擎 Access Key',
    zhipu: '智谱 API Key',
    custom: '自定义 API Key',
  }
  return hints[localConfig.value.llm_provider] || 'API Key'
})

const apiKeyHint = computed(() => {
  const hints = {
    openai: '从 platform.openai.com 获取',
    deepseek: '从 platform.deepseek.com 获取',
    qwen: '从阿里云百炼平台获取 DashScope API Key',
    doubao: '从字节跳动火山引擎获取',
    volcengine: '从火山引擎控制台获取',
    zhipu: '从 open.bigmodel.cn 获取',
    custom: '填入自定义服务的 API Key',
  }
  return hints[localConfig.value.llm_provider] || ''
})

onMounted(() => {
  localConfig.value = { 
    ...localConfig.value,
    ...store.config,
    ad_config: store.config.ad_config || localConfig.value.ad_config
  }
})

async function checkApolloConnection() {
  adCheckLoading.value = true
  adCheckResult.value = null
  
  try {
    const response = await fetch(`${localConfig.value.api_base}/api/ad/check`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ad_system: 'apollo',
        dreamview_host: localConfig.value.ad_config.dreamview_host || 'localhost',
        dreamview_port: localConfig.value.ad_config.dreamview_port || 8888,
        cyber_master_ip: localConfig.value.ad_config.cyber_master_ip || 'localhost',
      }),
    })
    
    if (response.ok) {
      const data = await response.json()
      adCheckResult.value = {
        status: data.overall_status,
        details: data.details,
        recommendations: data.recommendations,
      }
    } else {
      adCheckResult.value = {
        status: 'disconnected',
        details: { error: `HTTP ${response.status}` },
        recommendations: ['无法连接到后端 API'],
      }
    }
  } catch (e) {
    adCheckResult.value = {
      status: 'disconnected',
      details: { error: e.message },
      recommendations: ['检查后端服务是否运行', '检查 API 地址是否正确'],
    }
  } finally {
    adCheckLoading.value = false
  }
}

async function testConnection() {
  try {
    await store.fetchServerConfig()
    alert(store.connected ? '连接成功!' : '连接失败，请检查 API 地址')
  } catch (e) {
    alert('连接失败: ' + e.message)
  }
}

function save() {
  store.updateConfig(localConfig.value)
  store.fetchServerConfig()
  emit('close')
}
</script>

<style scoped>
.config-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding-top: 60px;
  z-index: 1000;
  overflow-y: auto;
}

.config-panel {
  width: 100%;
  max-width: 560px;
  margin-bottom: 40px;
  animation: slideDown 0.2s ease;
}

@keyframes slideDown {
  from {
    opacity: 0;
    transform: translateY(-20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.config-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--border-color);
}

.config-header h3 {
  font-size: 18px;
  font-weight: 600;
}

.close-btn {
  background: transparent;
  color: var(--text-muted);
  padding: 6px;
  border-radius: var(--radius-sm);
}

.close-btn:hover {
  color: var(--text-primary);
  background: var(--bg-tertiary);
}

/* Tab Navigation */
.tab-nav {
  display: flex;
  gap: 4px;
  padding: 12px 0;
  border-bottom: 1px solid var(--border-color);
  margin-bottom: 20px;
}

.tab-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  background: transparent;
  color: var(--text-muted);
  border-radius: var(--radius);
  font-size: 13px;
  font-weight: 500;
  transition: all 0.15s ease;
}

.tab-btn:hover {
  color: var(--text-primary);
  background: var(--bg-tertiary);
}

.tab-btn.active {
  color: var(--primary-color);
  background: rgba(59, 130, 246, 0.1);
}

.tab-icon {
  flex-shrink: 0;
}

/* Tab Content */
.tab-content {
  min-height: 280px;
}

/* Provider Grid */
.provider-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.provider-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 12px 8px;
  background: var(--bg-tertiary);
  border: 1px solid var(--border-color);
  border-radius: var(--radius);
  cursor: pointer;
  transition: all 0.15s ease;
}

.provider-card:hover {
  border-color: var(--primary-color);
}

.provider-card.active {
  border-color: var(--primary-color);
  background: rgba(59, 130, 246, 0.1);
}

.provider-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary);
}

.provider-model {
  font-size: 10px;
  color: var(--text-muted);
}

/* AD System Grid */
.ad-system-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
}

.ad-system-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 16px 12px;
  background: var(--bg-tertiary);
  border: 2px solid var(--border-color);
  border-radius: var(--radius);
  cursor: pointer;
  transition: all 0.15s ease;
}

.ad-system-card:hover {
  border-color: var(--primary-color);
  transform: translateY(-2px);
}

.ad-system-card.active {
  border-color: var(--primary-color);
  background: rgba(59, 130, 246, 0.1);
}

.ad-icon {
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg-secondary);
  border-radius: 50%;
  color: var(--text-secondary);
}

.ad-system-card.active .ad-icon {
  background: var(--primary-color);
  color: white;
}

.ad-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.ad-desc {
  font-size: 11px;
  color: var(--text-muted);
}

/* AD Config Section */
.ad-config-section {
  margin-top: 20px;
  padding: 16px;
  background: var(--bg-tertiary);
  border-radius: var(--radius);
}

.ad-config-section h5 {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 12px;
}

/* Deployment Toggle */
.deployment-toggle {
  display: flex;
  gap: 8px;
}

.deploy-btn {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 10px 12px;
  background: var(--bg-secondary);
  border: 2px solid var(--border-color);
  border-radius: var(--radius);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.deploy-btn:hover {
  border-color: var(--primary-color);
}

.deploy-btn.active {
  border-color: var(--primary-color);
  background: rgba(59, 130, 246, 0.1);
  color: var(--primary-color);
}

/* Form Elements */
.form-row {
  display: flex;
  gap: 12px;
}

.flex-1 {
  flex: 1;
}

.flex-2 {
  flex: 2;
}

.input-with-toggle {
  position: relative;
  display: flex;
  align-items: center;
}

.input-with-toggle .input {
  padding-right: 40px;
}

.toggle-visibility {
  position: absolute;
  right: 10px;
  background: transparent;
  color: var(--text-muted);
  padding: 4px;
  border-radius: var(--radius-sm);
}

.toggle-visibility:hover {
  color: var(--text-primary);
}

/* Mode Toggle */
.mode-toggle {
  display: flex;
  gap: 8px;
}

.mode-btn {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 12px;
  background: var(--bg-tertiary);
  border: 2px solid var(--border-color);
  border-radius: var(--radius);
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.mode-btn:hover {
  border-color: var(--primary-color);
}

.mode-btn.active {
  border-color: var(--primary-color);
  background: rgba(59, 130, 246, 0.1);
  color: var(--primary-color);
}

/* Connection Status */
.connection-status {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px;
  background: var(--bg-tertiary);
  border-radius: var(--radius);
  margin-top: 12px;
}

.status-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-muted);
}

.status-indicator.connected {
  color: var(--success-color);
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--text-muted);
}

.status-indicator.connected .status-dot {
  background: var(--success-color);
  box-shadow: 0 0 8px var(--success-color);
}

.btn-sm {
  padding: 6px 12px;
  font-size: 12px;
}

/* Info Box */
.info-box {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px;
  background: rgba(59, 130, 246, 0.1);
  border-radius: var(--radius);
  margin-top: 12px;
  color: var(--primary-color);
  font-size: 12px;
  line-height: 1.5;
}

.info-box.warning {
  background: rgba(245, 158, 11, 0.1);
  color: var(--warning-color);
}

.info-box.success {
  background: rgba(34, 197, 94, 0.1);
  color: var(--success-color);
}

.info-box svg {
  flex-shrink: 0;
  margin-top: 1px;
}

/* Footer */
.config-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding-top: 16px;
  border-top: 1px solid var(--border-color);
  margin-top: 8px;
}

.config-footer .btn-primary {
  display: flex;
  align-items: center;
  gap: 6px;
}

.hint {
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 4px;
}

/* Connection Test Section */
.connection-test-section {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border-color);
}

.btn-loading {
  opacity: 0.7;
  cursor: wait;
}

.connection-result {
  margin-top: 12px;
  padding: 12px;
  border-radius: var(--radius);
  background: var(--bg-secondary);
  border: 1px solid var(--border-color);
}

.connection-result.connected {
  border-color: var(--success-color);
  background: rgba(34, 197, 94, 0.05);
}

.connection-result.partial {
  border-color: var(--warning-color);
  background: rgba(245, 158, 11, 0.05);
}

.connection-result.disconnected {
  border-color: var(--error-color);
  background: rgba(239, 68, 68, 0.05);
}

.result-header {
  margin-bottom: 8px;
}

.status-badge {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 12px;
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
}

.status-badge.connected {
  background: var(--success-color);
  color: white;
}

.status-badge.partial {
  background: var(--warning-color);
  color: white;
}

.status-badge.disconnected {
  background: var(--error-color);
  color: white;
}

.result-details {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 8px;
}

.detail-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}

.detail-label {
  color: var(--text-muted);
  min-width: 80px;
}

.text-success {
  color: var(--success-color);
}

.text-error {
  color: var(--error-color);
}

.recommendations {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed var(--border-color);
}

.rec-title {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.recommendations ul {
  margin: 0;
  padding-left: 16px;
  font-size: 11px;
  color: var(--text-secondary);
}

.recommendations li {
  margin-bottom: 2px;
}

.info-content {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.info-sub {
  font-size: 11px;
  opacity: 0.8;
}
</style>
