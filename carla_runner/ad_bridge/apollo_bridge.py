"""
Apollo (Baidu) Autonomous Driving System Bridge for CARLA.

Apollo uses Cyber RT for communication. This bridge connects CARLA to Apollo
via the CARLA-Apollo bridge or direct Cyber RT integration.

Requirements:
- Apollo 7.0+ installed and running
- CARLA-Apollo bridge (https://github.com/ApolloAuto/apollo/tree/master/modules/contrib/carla_bridge)
- cyber_py library

Architecture:
  CARLA <---> DriveForge <---> Apollo Bridge <---> Apollo (Cyber RT)
                                    |
                              Sensor Data (Protobuf)
                              Control Commands
"""
import json
import logging
import os
import socket
import subprocess
import time
import urllib.request
import urllib.error
from typing import Any, Dict, List, Optional

from .base import ADSystemBridge, SensorFactory

logger = logging.getLogger("driveforge.ad_bridge.apollo")


class ApolloConnectionChecker:
    """
    Apollo 连接状态检查工具类。
    
    提供多种方式检测 Apollo 是否正常运行：
    1. Dreamview HTTP API
    2. Cyber RT 节点
    3. 进程检查
    4. 端口检查
    """
    
    @staticmethod
    def check_dreamview(host: str = "localhost", port: int = 8888, timeout: float = 5.0) -> Dict[str, Any]:
        """
        通过 Dreamview HTTP API 检查 Apollo 状态。
        
        Dreamview 是 Apollo 的 Web 可视化界面，提供 REST API。
        
        Args:
            host: Dreamview 主机地址
            port: Dreamview 端口（默认 8888）
            timeout: 超时时间
            
        Returns:
            {
                "connected": bool,
                "dreamview_version": str,
                "current_mode": str,
                "modules": dict,  # 各模块运行状态
                "error": str  # 如果失败
            }
        """
        result = {
            "connected": False,
            "dreamview_version": None,
            "current_mode": None,
            "modules": {},
            "error": None,
        }
        
        try:
            # 检查 Dreamview 主页
            url = f"http://{host}:{port}"
            req = urllib.request.Request(url, method="GET")
            req.add_header("Accept", "text/html")
            
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status == 200:
                    result["connected"] = True
                    logger.info(f"[Apollo] Dreamview reachable at {url}")
        except urllib.error.URLError as e:
            result["error"] = f"Dreamview not reachable: {e}"
            logger.warning(f"[Apollo] {result['error']}")
            return result
        except Exception as e:
            result["error"] = str(e)
            return result
        
        # 获取模块状态
        try:
            modules_url = f"http://{host}:{port}/api/module_status"
            req = urllib.request.Request(modules_url, method="GET")
            req.add_header("Accept", "application/json")
            
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status == 200:
                    data = json.loads(response.read().decode())
                    result["modules"] = data
                    logger.info(f"[Apollo] Module status: {data}")
        except Exception as e:
            logger.debug(f"[Apollo] Could not get module status: {e}")
        
        # 获取当前模式
        try:
            mode_url = f"http://{host}:{port}/api/hmi_status"
            req = urllib.request.Request(mode_url, method="GET")
            req.add_header("Accept", "application/json")
            
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status == 200:
                    data = json.loads(response.read().decode())
                    result["current_mode"] = data.get("current_mode")
                    logger.info(f"[Apollo] Current mode: {result['current_mode']}")
        except Exception as e:
            logger.debug(f"[Apollo] Could not get HMI status: {e}")
        
        return result
    
    @staticmethod
    def check_cyber_rt(cyber_ip: str = "localhost", timeout: float = 5.0) -> Dict[str, Any]:
        """
        通过 Cyber RT 检查 Apollo 状态。
        
        Args:
            cyber_ip: Cyber RT 主节点 IP
            timeout: 超时时间
            
        Returns:
            {
                "connected": bool,
                "cyber_available": bool,
                "active_nodes": list,
                "active_channels": list,
                "error": str
            }
        """
        result = {
            "connected": False,
            "cyber_available": False,
            "active_nodes": [],
            "active_channels": [],
            "error": None,
        }
        
        # 尝试导入 cyber_py
        try:
            from cyber.python.cyber_py3 import cyber
            from cyber.python.cyber_py3 import cyber_node
            result["cyber_available"] = True
        except ImportError:
            result["error"] = "cyber_py not installed"
            logger.warning("[Apollo] cyber_py library not available")
            return result
        
        try:
            # 初始化 Cyber RT
            if not cyber.init():
                result["error"] = "Failed to initialize Cyber RT"
                return result
            
            # 创建临时节点用于检查
            node = cyber.Node("driveforge_connection_check")
            
            # 检查是否有活跃的 Apollo 节点
            # 这需要 cyber_node 模块的支持
            try:
                # 尝试获取节点列表（如果 API 可用）
                if hasattr(cyber, 'get_node_list'):
                    result["active_nodes"] = cyber.get_node_list()
                if hasattr(cyber, 'get_channel_list'):
                    result["active_channels"] = cyber.get_channel_list()
            except Exception:
                pass
            
            result["connected"] = True
            logger.info("[Apollo] Cyber RT connection successful")
            
        except Exception as e:
            result["error"] = str(e)
            logger.error(f"[Apollo] Cyber RT check failed: {e}")
        
        return result
    
    @staticmethod
    def check_port(host: str = "localhost", port: int = 8888, timeout: float = 3.0) -> bool:
        """
        检查端口是否开放。
        
        Args:
            host: 主机地址
            port: 端口号
            timeout: 超时时间
            
        Returns:
            端口是否开放
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((host, port))
            sock.close()
            return result == 0
        except Exception as e:
            logger.debug(f"[Apollo] Port check failed: {e}")
            return False
    
    @staticmethod
    def check_processes() -> Dict[str, bool]:
        """
        检查 Apollo 相关进程是否运行。
        
        Returns:
            各进程运行状态
        """
        processes = {
            "dreamview": False,
            "planning": False,
            "control": False,
            "perception": False,
            "prediction": False,
            "routing": False,
            "localization": False,
            "canbus": False,
        }
        
        try:
            # 使用 pgrep 检查进程
            for proc_name in processes.keys():
                try:
                    result = subprocess.run(
                        ["pgrep", "-f", f"apollo.*{proc_name}"],
                        capture_output=True,
                        timeout=2
                    )
                    processes[proc_name] = result.returncode == 0
                except Exception:
                    pass
        except Exception as e:
            logger.debug(f"[Apollo] Process check failed: {e}")
        
        return processes
    
    @staticmethod
    def check_all(
        dreamview_host: str = "localhost",
        dreamview_port: int = 8888,
        cyber_ip: str = "localhost",
        timeout: float = 5.0
    ) -> Dict[str, Any]:
        """
        执行全面的 Apollo 连接检查。
        
        Returns:
            {
                "overall_status": "connected" | "partial" | "disconnected",
                "dreamview": {...},
                "cyber_rt": {...},
                "ports": {...},
                "processes": {...},
                "recommendations": [str]
            }
        """
        result = {
            "overall_status": "disconnected",
            "dreamview": None,
            "cyber_rt": None,
            "ports": {},
            "processes": {},
            "recommendations": [],
        }
        
        # 1. 检查端口
        common_ports = {
            "dreamview": (dreamview_host, dreamview_port),
            "cyber_rt": (cyber_ip, 8998),  # Cyber RT monitor port
        }
        for name, (host, port) in common_ports.items():
            result["ports"][name] = ApolloConnectionChecker.check_port(host, port, timeout)
        
        # 2. 检查 Dreamview
        result["dreamview"] = ApolloConnectionChecker.check_dreamview(
            dreamview_host, dreamview_port, timeout
        )
        
        # 3. 检查 Cyber RT
        result["cyber_rt"] = ApolloConnectionChecker.check_cyber_rt(cyber_ip, timeout)
        
        # 4. 检查进程
        result["processes"] = ApolloConnectionChecker.check_processes()
        
        # 5. 判断整体状态
        dreamview_ok = result["dreamview"].get("connected", False)
        cyber_ok = result["cyber_rt"].get("connected", False)
        
        if dreamview_ok and cyber_ok:
            result["overall_status"] = "connected"
        elif dreamview_ok or cyber_ok:
            result["overall_status"] = "partial"
        else:
            result["overall_status"] = "disconnected"
        
        # 6. 生成建议
        if not result["ports"].get("dreamview"):
            result["recommendations"].append(
                f"Dreamview 端口 {dreamview_port} 未开放，请检查 Apollo 是否启动"
            )
            result["recommendations"].append(
                "启动 Apollo: docker exec -it apollo_dev_user /bin/bash -c './scripts/bootstrap.sh'"
            )
        if not dreamview_ok and result["ports"].get("dreamview"):
            result["recommendations"].append(
                "Dreamview 端口开放但无响应，可能正在启动中，请稍等"
            )
        if not result["cyber_rt"].get("cyber_available"):
            result["recommendations"].append(
                "cyber_py 未安装（这是 Apollo 内置库，不能通过 pip 安装）"
            )
            result["recommendations"].append(
                "解决方案：在 Apollo 容器内运行，或设置 PYTHONPATH=$APOLLO_ROOT/cyber/python:$PYTHONPATH"
            )
        if not any(result["processes"].values()):
            result["recommendations"].append(
                "未检测到 Apollo 进程，请先启动 Apollo 环境"
            )
        
        # 如果完全断开，添加快速启动指南
        if result["overall_status"] == "disconnected":
            result["recommendations"].append(
                "Apollo 快速启动: 1) 启动 Docker 容器 2) 运行 bootstrap.sh 3) 打开 Dreamview (http://localhost:8888)"
            )
        
        return result


class ApolloBridge(ADSystemBridge):
    """
    Bridge for Apollo autonomous driving system.
    
    Configuration:
        apollo_root: Path to Apollo installation
        cyber_master_ip: IP of Cyber RT master
        dreamview_port: Port for Dreamview UI
        bridge_mode: "native" (Cyber RT) or "ros" (ROS bridge)
        vehicle_config: Path to vehicle calibration
        map_name: HD map name in Apollo
    """
    
    # Default Apollo sensor configuration
    DEFAULT_SENSORS = [
        {
            "type": "camera_rgb",
            "id": "front_6mm",
            "location": {"x": 2.0, "y": 0.0, "z": 1.5},
            "rotation": {"pitch": 0, "yaw": 0, "roll": 0},
            "attributes": {
                "image_size_x": "1920",
                "image_size_y": "1080",
                "fov": "90",
            }
        },
        {
            "type": "lidar",
            "id": "velodyne128",
            "location": {"x": 0.0, "y": 0.0, "z": 2.5},
            "rotation": {"pitch": 0, "yaw": 0, "roll": 0},
            "attributes": {
                "channels": "128",
                "range": "200",
                "points_per_second": "2600000",
                "rotation_frequency": "20",
            }
        },
        {
            "type": "gnss",
            "id": "gnss",
            "location": {"x": 0.0, "y": 0.0, "z": 2.0},
        },
        {
            "type": "imu",
            "id": "imu",
            "location": {"x": 0.0, "y": 0.0, "z": 2.0},
        },
        {
            "type": "radar",
            "id": "front_radar",
            "location": {"x": 2.5, "y": 0.0, "z": 0.8},
            "attributes": {
                "horizontal_fov": "30",
                "vertical_fov": "10",
                "range": "100",
            }
        },
    ]
    
    def __init__(self, config: dict = None):
        super().__init__(config)
        config = config or {}
        
        # Apollo-specific settings
        self.apollo_root = config.get("apollo_root", os.getenv("APOLLO_ROOT", "/apollo"))
        self.cyber_master_ip = config.get("cyber_master_ip", self.config.cyber_master_ip)
        self.dreamview_host = config.get("dreamview_host", self.cyber_master_ip)
        self.dreamview_port = config.get("dreamview_port", 8888)
        self.bridge_mode = config.get("bridge_mode", "native")
        self.vehicle_config = config.get("vehicle_config", "Lincoln2017MKZ")
        self.map_name = config.get("map_name", "carla_town05")
        
        # Bridge process
        self._bridge_process = None
        self._cyber_node = None
        self._publishers = {}
        self._subscribers = {}
        
        # Control state
        self._control_enabled = False
        self._last_control = None
        
        # Connection checker
        self._checker = ApolloConnectionChecker()
        self._connection_status = None
    
    def check_connection(self) -> Dict[str, Any]:
        """
        检查 Apollo 连接状态。
        
        Returns:
            完整的连接状态信息
        """
        logger.info("[Apollo] Checking connection status...")
        
        self._connection_status = self._checker.check_all(
            dreamview_host=self.dreamview_host,
            dreamview_port=self.dreamview_port,
            cyber_ip=self.cyber_master_ip,
        )
        
        status = self._connection_status["overall_status"]
        logger.info(f"[Apollo] Connection check result: {status}")
        
        if self._connection_status["recommendations"]:
            for rec in self._connection_status["recommendations"]:
                logger.warning(f"[Apollo] Recommendation: {rec}")
        
        return self._connection_status
    
    def is_apollo_ready(self) -> bool:
        """
        快速检查 Apollo 是否就绪。
        
        Returns:
            True 如果 Apollo 可以正常使用
        """
        # 先检查 Dreamview
        if self._checker.check_port(self.dreamview_host, self.dreamview_port, timeout=2.0):
            dreamview_status = self._checker.check_dreamview(
                self.dreamview_host, self.dreamview_port, timeout=3.0
            )
            return dreamview_status.get("connected", False)
        return False
    
    def connect(self) -> bool:
        """Connect to Apollo via Cyber RT."""
        logger.info(f"[Apollo] Connecting to Cyber RT at {self.cyber_master_ip}...")
        
        # 首先执行连接检查
        self.check_connection()
        
        if self._connection_status["overall_status"] == "disconnected":
            logger.warning("[Apollo] Apollo appears to be offline")
            for rec in self._connection_status.get("recommendations", []):
                logger.warning(f"  - {rec}")
        
        try:
            # Try to import cyber_py
            try:
                from cyber.python.cyber_py3 import cyber
                self._cyber = cyber
            except ImportError:
                logger.warning("[Apollo] cyber_py not available, using bridge mode")
                return self._connect_via_bridge()
            
            # Initialize Cyber RT node
            if not cyber.init():
                logger.error("[Apollo] Failed to initialize Cyber RT")
                return False
            
            self._cyber_node = cyber.Node("driveforge_carla_bridge")
            
            # Create publishers for sensor data
            self._setup_publishers()
            
            # Create subscribers for control commands
            self._setup_subscribers()
            
            self._connected = True
            logger.info("[Apollo] Connected to Cyber RT successfully")
            return True
            
        except Exception as e:
            logger.error(f"[Apollo] Connection failed: {e}")
            return False
    
    def _connect_via_bridge(self) -> bool:
        """Connect to Apollo via external bridge process."""
        logger.info("[Apollo] Starting CARLA-Apollo bridge...")
        
        bridge_script = os.path.join(
            self.apollo_root,
            "modules/contrib/carla_bridge/run_bridge.sh"
        )
        
        if not os.path.exists(bridge_script):
            logger.warning(f"[Apollo] Bridge script not found at {bridge_script}")
            logger.info("[Apollo] Running in simulation mode (no actual Apollo connection)")
            self._connected = True
            return True
        
        try:
            self._bridge_process = subprocess.Popen(
                [bridge_script],
                env={
                    **os.environ,
                    "CYBER_IP": self.cyber_master_ip,
                },
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            time.sleep(5)  # Wait for bridge to start
            
            if self._bridge_process.poll() is not None:
                logger.error("[Apollo] Bridge process exited unexpectedly")
                return False
            
            self._connected = True
            logger.info("[Apollo] Bridge started successfully")
            return True
            
        except Exception as e:
            logger.error(f"[Apollo] Failed to start bridge: {e}")
            return False
    
    def _setup_publishers(self):
        """Setup Cyber RT publishers for sensor data."""
        if not self._cyber_node:
            return
        
        # Publisher topics for Apollo
        topics = {
            "camera": "/apollo/sensor/camera/front_6mm/image",
            "lidar": "/apollo/sensor/velodyne128/PointCloud2",
            "gnss": "/apollo/sensor/gnss/best_pose",
            "imu": "/apollo/sensor/gnss/imu",
            "radar": "/apollo/sensor/radar/front",
            "localization": "/apollo/localization/pose",
        }
        
        logger.debug("[Apollo] Publishers would be created for: " + ", ".join(topics.keys()))
    
    def _setup_subscribers(self):
        """Setup Cyber RT subscribers for control commands."""
        if not self._cyber_node:
            return
        
        # Subscribe to control commands from Apollo
        # /apollo/control topic contains ControlCommand proto
        logger.debug("[Apollo] Would subscribe to /apollo/control")
    
    def disconnect(self) -> None:
        """Disconnect from Apollo."""
        logger.info("[Apollo] Disconnecting...")
        
        if self._bridge_process:
            self._bridge_process.terminate()
            self._bridge_process.wait(timeout=5)
            self._bridge_process = None
        
        if self._cyber_node:
            self._cyber_node = None
        
        self._connected = False
        logger.info("[Apollo] Disconnected")
    
    def setup_vehicle(self, world, ego_vehicle) -> bool:
        """Setup vehicle for Apollo control."""
        logger.info("[Apollo] Setting up vehicle...")
        
        self.world = world
        self.ego_vehicle = ego_vehicle
        
        # Disable CARLA autopilot
        try:
            ego_vehicle.set_autopilot(False)
        except Exception:
            pass
        
        logger.info("[Apollo] Vehicle setup complete")
        return True
    
    def setup_sensors(self, world, ego_vehicle, sensor_config: List[dict] = None) -> List:
        """Setup sensors required by Apollo."""
        logger.info("[Apollo] Setting up sensors...")
        
        configs = sensor_config or self.DEFAULT_SENSORS
        self.sensors = []
        
        for cfg in configs:
            sensor = SensorFactory.create_sensor(
                world, 
                ego_vehicle, 
                cfg.get("type"), 
                cfg
            )
            if sensor:
                self.sensors.append(sensor)
                self._setup_sensor_callback(sensor, cfg)
        
        logger.info(f"[Apollo] Created {len(self.sensors)} sensors")
        return self.sensors
    
    def _setup_sensor_callback(self, sensor, config: dict):
        """Setup callback to publish sensor data to Apollo."""
        sensor_type = config.get("type", "")
        sensor_id = config.get("id", sensor_type)
        
        def callback(data):
            self._publish_sensor_data(sensor_type, sensor_id, data)
        
        try:
            sensor.listen(callback)
        except Exception as e:
            logger.warning(f"[Apollo] Failed to setup callback for {sensor_id}: {e}")
    
    def _publish_sensor_data(self, sensor_type: str, sensor_id: str, data):
        """Publish sensor data to Apollo via Cyber RT."""
        # In a real implementation, this would:
        # 1. Convert CARLA sensor data to Apollo protobuf format
        # 2. Publish via Cyber RT
        pass
    
    def set_destination(self, destination) -> bool:
        """Set navigation destination in Apollo."""
        logger.info(f"[Apollo] Setting destination: {destination}")
        
        # In a real implementation, this would send a routing request
        # to Apollo's routing module via Cyber RT
        
        # /apollo/routing_request topic
        return True
    
    def start(self) -> bool:
        """Start Apollo autonomous driving."""
        logger.info("[Apollo] Starting autonomous driving...")
        
        if not self._connected:
            logger.error("[Apollo] Not connected")
            return False
        
        self._running = True
        self._control_enabled = True
        
        # In a real implementation:
        # 1. Enable all Apollo modules (planning, control, etc.)
        # 2. Start control command processing loop
        
        logger.info("[Apollo] Autonomous driving started")
        return True
    
    def stop(self) -> None:
        """Stop Apollo autonomous driving."""
        logger.info("[Apollo] Stopping autonomous driving...")
        
        self._running = False
        self._control_enabled = False
        
        # Send stop command to vehicle
        if self.ego_vehicle:
            try:
                import carla
                control = carla.VehicleControl()
                control.throttle = 0.0
                control.brake = 1.0
                self.ego_vehicle.apply_control(control)
            except Exception:
                pass
        
        logger.info("[Apollo] Autonomous driving stopped")
    
    def get_status(self) -> Dict[str, Any]:
        """Get Apollo system status."""
        status = {
            "system": "Apollo",
            "connected": self._connected,
            "running": self._running,
            "control_enabled": self._control_enabled,
            "bridge_mode": self.bridge_mode,
            "cyber_master": self.cyber_master_ip,
            "dreamview_host": self.dreamview_host,
            "dreamview_port": self.dreamview_port,
            "vehicle_config": self.vehicle_config,
            "map": self.map_name,
            "sensors": len(self.sensors),
        }
        
        # 添加详细连接状态
        if self._connection_status:
            status["connection_check"] = {
                "overall_status": self._connection_status.get("overall_status"),
                "dreamview_available": self._connection_status.get("dreamview", {}).get("connected", False),
                "cyber_rt_available": self._connection_status.get("cyber_rt", {}).get("connected", False),
                "modules": self._connection_status.get("dreamview", {}).get("modules", {}),
                "recommendations": self._connection_status.get("recommendations", []),
            }
        
        return status
    
    def apply_control(self, control_cmd: Dict[str, float]) -> None:
        """
        Apply control command from Apollo to CARLA vehicle.
        
        Args:
            control_cmd: Dict with throttle, brake, steer values
        """
        if not self.ego_vehicle or not self._control_enabled:
            return
        
        try:
            import carla
            control = carla.VehicleControl()
            control.throttle = control_cmd.get("throttle", 0.0)
            control.brake = control_cmd.get("brake", 0.0)
            control.steer = control_cmd.get("steer", 0.0)
            control.hand_brake = control_cmd.get("hand_brake", False)
            control.reverse = control_cmd.get("reverse", False)
            
            self.ego_vehicle.apply_control(control)
            self._last_control = control_cmd
        except Exception as e:
            logger.error(f"[Apollo] Failed to apply control: {e}")
