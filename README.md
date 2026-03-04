# DriveForge

自然语言 → 场景 DSL → Python 场景 → CARLA 执行 → 评估 → 存档的端到端流水线。

基于 CARLA + ScenarioRunner，支持批量扩展与干扰流/传感器攻击。

## 架构

- **Frontend**：自然语言/批量任务输入
- **Orchestrator**：FastAPI 服务，调度 Parser / Builder / Runner
- **Scene Parser**：LLM 产出 JSON DSL（Schema 校验 + 重试）
- **Scenario Builder**：Jinja2 模板生成 ScenarioRunner Python
- **CARLA Runner Pool**：Docker 多实例、端口/GPU 分配、超时
- **Risk Engine**：TTC、collision、risk_score 等统一评估
- **DB**：PostgreSQL（scenes / runs / metrics）

## 快速开始

### Docker Compose（推荐）

```bash
# 启动全部服务：PostgreSQL + Orchestrator + Frontend
docker-compose up -d

# 或分步启动
docker-compose up -d postgres
docker-compose up -d orchestrator
docker-compose up -d frontend
```

访问地址：
- **前端 UI**: http://localhost:3000
- **API 文档**: http://localhost:8001/docs
- **API 根**: http://localhost:8001

### 本地开发

```bash
# 后端（从仓库根目录，需 Python 3.10+、PostgreSQL）
pip install -r orchestrator/requirements.txt -r db/requirements.txt -r scene_parser/requirements.txt -r scenario_builder/requirements.txt
export PYTHONPATH=.
./run.sh   # 或: uvicorn orchestrator.app.main:app --host 0.0.0.0 --port 8000

# 前端（Vue 3 + Vite）
cd frontend
npm install
npm run dev   # 开发服务器 http://localhost:5173，自动代理 /api 到后端
```

若端口冲突，可在 `docker-compose.yml` 中修改端口映射。

## 环境变量

- `DATABASE_URL`：PostgreSQL 连接串（默认 `postgresql://driveforge:driveforge@localhost:5432/driveforge`）
- `CARLA_HOST` / `CARLA_PORT`：CARLA 实例地址（Runner 用）
- `CARLA_MODE`：CARLA 运行模式（`real` / `simulate`，默认 `simulate`）
- `LOG_LEVEL`：日志级别（`DEBUG` / `INFO` / `WARNING` / `ERROR`，默认 `INFO`）

### 多 LLM 后端（Scene Parser）

通过 `LLM_PROVIDER` 选择后端，并设置对应 API Key（或统一用 `LLM_API_KEY`）：

| 后端 | `LLM_PROVIDER` | API Key 环境变量 | 默认模型 |
|------|----------------|------------------|----------|
| OpenAI | `openai` | `OPENAI_API_KEY` | gpt-4o-mini |
| 通义千问 Qwen | `qwen` | `DASHSCOPE_API_KEY` | qwen-turbo |
| 豆包 Doubao | `doubao` | `DOUBAO_API_KEY` | doubao-pro-32k |
| 火山引擎 | `volcengine` | `VOLC_ACCESS_KEY` | doubao-pro-32k |
| DeepSeek | `deepseek` | `DEEPSEEK_API_KEY` | deepseek-chat |
| 智谱 GLM | `zhipu` | `ZHIPU_API_KEY` | glm-4-flash |
| 自定义 | `custom` | `LLM_API_KEY` | 需设 `LLM_MODEL` |

可选覆盖：`LLM_BASE_URL`、`LLM_MODEL`（自定义 endpoint 或模型名）。  
示例（DeepSeek）：

```bash
export LLM_PROVIDER=deepseek
export DEEPSEEK_API_KEY=sk-...
```

## 目录结构

```
driveforge/
├── frontend/           # 简单 Web UI
├── orchestrator/       # FastAPI
├── scene_parser/       # LLM → JSON DSL
├── scenario_builder/   # DSL → Python
├── carla_runner/       # Runner 池
├── disturbances/       # 交通流 + 传感器攻击
├── risk_engine/        # 风险评估
├── db/                 # 模型与迁移
└── docker-compose.yml
```

## 日志与调试

系统内置了详细的日志记录，便于排查问题：

### 日志级别

设置 `LOG_LEVEL` 环境变量控制日志详细程度：

| 级别 | 说明 |
|------|------|
| `DEBUG` | 最详细，包含所有调试信息（LLM 请求/响应、DSL 内容、SQL 等） |
| `INFO` | 默认，记录关键操作步骤和结果 |
| `WARNING` | 仅警告和错误 |
| `ERROR` | 仅错误 |

```bash
# Docker Compose
LOG_LEVEL=DEBUG docker-compose up -d orchestrator

# 本地开发
export LOG_LEVEL=DEBUG
./run.sh
```

### 日志内容

日志包含以下模块的详细信息：

- **driveforge.main**: HTTP 请求/响应、启动信息
- **driveforge.pipeline**: Pipeline 各阶段执行时间和状态
- **driveforge.batch**: 批量任务进度和采样信息
- **driveforge.llm_backends**: LLM API 调用详情（provider、model、耗时、token 使用）
- **driveforge.parser**: 自然语言解析和 DSL 验证
- **driveforge.generator**: 场景文件生成
- **driveforge.runner**: CARLA 场景执行
- **driveforge.risk**: 风险评分计算
- **driveforge.database**: 数据库连接和操作

### 日志格式示例

```
2026-03-03 15:30:45 | INFO     | driveforge.main | ============================================================
2026-03-03 15:30:45 | INFO     | driveforge.main | DriveForge Orchestrator STARTING
2026-03-03 15:30:45 | INFO     | driveforge.main |   Database: postgresql://driveforge:****@postgres:5432/drive...
2026-03-03 15:30:45 | INFO     | driveforge.main |   LLM Provider: deepseek
2026-03-03 15:30:46 | INFO     | driveforge.pipeline | [1/6] Parsing natural language to DSL...
2026-03-03 15:30:48 | INFO     | driveforge.llm_backends | LLM response received in 2.35s - tokens: prompt=156, completion=89, total=245
2026-03-03 15:30:48 | INFO     | driveforge.parser | DSL validation passed - map=Town05, actors=2
```

### 排查常见问题

1. **LLM 调用失败**: 查看 `driveforge.llm_backends` 日志，检查 API Key 和 provider 配置
2. **Pipeline 超时**: 查看 `driveforge.runner` 日志，检查 CARLA 连接
3. **数据库错误**: 查看 `driveforge.database` 日志，检查连接串和网络

## CARLA 集成

系统支持两种 CARLA 运行模式：

### 模拟模式（默认）

不需要真实 CARLA 服务器，返回基于场景配置的模拟 metrics，适合开发和联调：

```bash
export CARLA_MODE=simulate  # 默认值，可省略
./run.sh
```

### 真实模式

连接真实 CARLA 服务器执行场景：

```bash
# 1. 启动 CARLA 服务器
cd /path/to/carla
./CarlaUE4.sh -RenderOffScreen -quality-level=Low  # 无头模式

# 2. 安装 carla Python 包
pip install carla==0.9.14  # 版本需与服务器匹配

# 3. 启动 DriveForge（真实模式）
export CARLA_MODE=real
export CARLA_HOST=localhost
export CARLA_PORT=2000
./run.sh
```

### 真实模式功能

- 自动加载指定地图（Town01-Town10）
- 设置天气（雨量）
- 生成 Ego 车辆（Tesla Model 3）
- 基于 traffic_density 生成 NPC 车辆
- TrafficManager 控制交通流
- 实时计算碰撞、TTC、最小距离、车道偏离
- 碰撞提前终止（检测到碰撞立即停止）
- 异步模式运行，更稳定

### 真实模式配置

| 环境变量 | 说明 | 默认值 |
|----------|------|--------|
| `CARLA_MODE` | 运行模式 | `simulate` |
| `CARLA_HOST` | CARLA 服务器地址 | `localhost` |
| `CARLA_PORT` | CARLA 端口 | `2000` |
| `CARLA_SIM_DURATION` | 单次仿真时长（秒） | `20` |

### Docker 中使用真实 CARLA

```bash
# 启动 CARLA 容器（需要 NVIDIA GPU）
docker run --gpus all -d --name carla \
  -p 2000-2002:2000-2002 \
  carlasim/carla:0.9.14 \
  /bin/bash -c "./CarlaUE4.sh -RenderOffScreen"

# 启动 DriveForge
CARLA_MODE=real CARLA_HOST=carla docker-compose up -d
```

## 自动驾驶系统集成

DriveForge 支持接入多种自动驾驶系统进行测试：

### 支持的 AD 系统

| 系统 | `AD_SYSTEM` | 说明 |
|------|------------|------|
| CARLA Autopilot | `autopilot` | 使用 CARLA 内置 TrafficManager（默认） |
| Apollo | `apollo` | 百度 Apollo（需要 Cyber RT） |
| Autoware | `autoware` | Autoware Universe（需要 ROS 2） |

### Apollo 集成

Apollo 是百度的开源自动驾驶平台，使用 Cyber RT 进行通信。

#### 本地 Apollo

```bash
# 环境变量配置
export AD_SYSTEM=apollo
export APOLLO_CYBER_MASTER_IP=localhost
export APOLLO_DREAMVIEW_HOST=localhost
export APOLLO_DREAMVIEW_PORT=8888

# 或在前端配置面板中设置
```

#### 远程 Apollo（Apollo 在另一台电脑上）

如果 Apollo 运行在远程服务器（如 `192.168.1.100`），需要：

**1. 远程 Apollo 服务器配置**

```bash
# 在 Apollo 服务器上，确保 Dreamview 绑定到所有网络接口
# 编辑 /apollo/modules/dreamview/conf/hmi_modes/dreamview.pb.txt
# 或启动时指定:
./scripts/bootstrap.sh

# 确保防火墙开放以下端口:
# - 8888: Dreamview Web UI
# - 8998: Cyber RT (如果需要)
# - 9090: WebSocket (实时数据)

# 检查端口监听
sudo netstat -tlnp | grep -E "8888|8998"
```

**2. DriveForge 本地配置**

```bash
# 环境变量方式
export AD_SYSTEM=apollo
export APOLLO_DREAMVIEW_HOST=192.168.1.100   # 远程 Apollo IP
export APOLLO_DREAMVIEW_PORT=8888
export APOLLO_CYBER_MASTER_IP=192.168.1.100

# 启动 DriveForge
./run.sh
```

**3. 前端配置面板**

在「自动驾驶」Tab 中：
- Dreamview 主机: `192.168.1.100`（远程 IP）
- 端口: `8888`
- Cyber Master IP: `192.168.1.100`

**4. 验证远程连接**

```bash
# 测试 Dreamview 是否可访问
curl http://192.168.1.100:8888

# 或在浏览器打开
# http://192.168.1.100:8888
```

#### 网络架构示意

```
┌─────────────────────┐         ┌─────────────────────┐
│   本地电脑           │         │   远程服务器         │
│   (DriveForge)      │         │   (Apollo)          │
│                     │         │                     │
│  ┌───────────────┐  │  HTTP   │  ┌───────────────┐  │
│  │ DriveForge    │──┼────────►│  │ Dreamview     │  │
│  │ Orchestrator  │  │  :8888  │  │ :8888         │  │
│  └───────────────┘  │         │  └───────────────┘  │
│                     │         │                     │
│  ┌───────────────┐  │  Cyber  │  ┌───────────────┐  │
│  │ CARLA         │◄─┼────────►│  │ Planning      │  │
│  │ Simulator     │  │   RT    │  │ Control       │  │
│  └───────────────┘  │         │  └───────────────┘  │
└─────────────────────┘         └─────────────────────┘
```

#### CARLA 与 Apollo 分离部署

如果 CARLA 和 Apollo 在不同机器上：

```bash
# 本地运行 DriveForge + CARLA
export CARLA_HOST=localhost
export CARLA_PORT=2000
export CARLA_MODE=real

# Apollo 在远程
export APOLLO_DREAMVIEW_HOST=192.168.1.100
export APOLLO_CYBER_MASTER_IP=192.168.1.100

# 需要 CARLA-Apollo Bridge 转发数据
# Bridge 可以运行在任一端
```

**要求**：
- Apollo 7.0+ 已安装并运行
- 网络可达（防火墙开放 8888, 8998 端口）
- CARLA-Apollo Bridge（用于传感器数据转发）

**cyber_py 说明**：

`cyber_py` 是 Apollo 内置库，**不能通过 pip 安装**。

- **远程 Apollo 场景**：通常不需要本地安装 cyber_py，DriveForge 通过 HTTP API 与 Dreamview 通信
- **需要 Cyber RT 直接通信**：必须在 Apollo 环境内运行，或配置复杂的网络共享

```bash
# 仅检测状态：不需要 cyber_py（使用 Dreamview HTTP API）
# 直接控制车辆：需要 cyber_py 或 CARLA-Apollo Bridge
```

**传感器配置**（自动设置）：
- 前置 RGB 相机 (1920x1080, 90° FOV)
- Velodyne 128 线激光雷达
- GNSS + IMU
- 前置毫米波雷达

### Autoware 集成

Autoware Universe 是开源自动驾驶软件，使用 ROS 2 进行通信。

```bash
# 环境变量配置
export AD_SYSTEM=autoware
export AUTOWARE_ROOT=/autoware  # Autoware 安装路径
export ROS_DOMAIN_ID=0          # ROS 2 Domain ID

# 或在前端配置面板中设置
```

**要求**：
- Autoware Universe 已安装
- ROS 2 Humble/Iron
- CARLA-ROS Bridge

**传感器配置**（自动设置）：
- 前置 RGB 相机
- Velodyne 64 线激光雷达
- GNSS + IMU

### 代码中使用 AD 系统

```python
from carla_runner.ad_runner import run_scenario_with_ad, run_with_apollo, run_with_autoware

# 使用 Apollo
result = run_with_apollo(
    scenario_path="scenarios/cut_in.py",
    apollo_root="/apollo",
    cyber_master_ip="localhost",
)

# 使用 Autoware
result = run_with_autoware(
    scenario_path="scenarios/cut_in.py",
    autoware_root="/autoware",
    ros_domain_id=0,
    map_path="/path/to/hd_map",
)

# 通用接口
result = run_scenario_with_ad(
    scenario_path="scenarios/cut_in.py",
    ad_system="apollo",  # or "autoware", "autopilot"
    ad_config={
        "apollo_root": "/apollo",
        "cyber_master_ip": "localhost",
    },
    carla_host="localhost",
    carla_port=2000,
    timeout_seconds=60,
)

# 返回值包含 AD 系统状态
print(result["ad_status"])
# {
#     "system": "Apollo",
#     "connected": True,
#     "running": True,
#     "sensors": 5,
#     ...
# }
```

### 自定义 AD 系统

可以通过继承 `ADSystemBridge` 基类添加新的 AD 系统支持：

```python
from carla_runner.ad_bridge.base import ADSystemBridge

class MyADBridge(ADSystemBridge):
    def connect(self) -> bool:
        # 连接到 AD 系统
        pass
    
    def setup_vehicle(self, world, ego_vehicle) -> bool:
        # 设置车辆
        pass
    
    def setup_sensors(self, world, ego_vehicle, sensor_config) -> list:
        # 设置传感器
        pass
    
    def set_destination(self, destination) -> bool:
        # 设置目的地
        pass
    
    def start(self) -> bool:
        # 启动自动驾驶
        pass
    
    def stop(self) -> None:
        # 停止自动驾驶
        pass
    
    def get_status(self) -> dict:
        # 获取状态
        pass
```

### AD 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                      DriveForge                              │
│  ┌─────────┐  ┌─────────────┐  ┌──────────────────────────┐ │
│  │ Frontend │  │ Orchestrator │  │      AD Bridge          │ │
│  └────┬────┘  └──────┬──────┘  │  ┌────────┐ ┌──────────┐ │ │
│       │              │         │  │ Apollo │ │ Autoware │ │ │
│       └──────────────┼─────────┤  └───┬────┘ └────┬─────┘ │ │
│                      │         │      │           │       │ │
│                      │         └──────┼───────────┼───────┘ │
└──────────────────────┼────────────────┼───────────┼─────────┘
                       │                │           │
                       ▼                ▼           ▼
                 ┌─────────┐      ┌─────────┐  ┌─────────┐
                 │  CARLA  │◄─────│Cyber RT │  │  ROS 2  │
                 │ Server  │      │(Apollo) │  │(Autoware│
                 └─────────┘      └─────────┘  └─────────┘
```

## 版本

- CARLA / ScenarioRunner：建议 0.9.14 与对应版本对齐。
- Apollo：建议 7.0+
- Autoware：建议 Autoware Universe (ROS 2 Humble)
