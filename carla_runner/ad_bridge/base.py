"""
Base class for Autonomous Driving System Bridge.
"""
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger("driveforge.ad_bridge")


@dataclass
class ADSystemConfig:
    """Configuration for AD system connection."""
    # Connection settings
    host: str = "localhost"
    port: int = 9090
    
    # ROS/Cyber RT settings (for Apollo/Autoware)
    ros_master_uri: str = "http://localhost:11311"
    cyber_master_ip: str = "localhost"
    
    # Vehicle settings
    vehicle_role_name: str = "ego_vehicle"
    
    # Sensor configuration
    sensors: List[Dict[str, Any]] = field(default_factory=list)
    
    # Control settings
    control_frequency: float = 20.0  # Hz
    
    # Timeout
    connection_timeout: float = 30.0
    
    # Custom settings
    extra: Dict[str, Any] = field(default_factory=dict)


class ADSystemBridge(ABC):
    """
    Abstract base class for AD system integration with CARLA.
    
    Implement this class to add support for new AD systems.
    """
    
    def __init__(self, config: dict = None):
        self.config = ADSystemConfig(**config) if config else ADSystemConfig()
        self.world = None
        self.ego_vehicle = None
        self.sensors = []
        self._connected = False
        self._running = False
    
    @property
    def name(self) -> str:
        """Name of the AD system."""
        return self.__class__.__name__.replace("Bridge", "")
    
    @property
    def is_connected(self) -> bool:
        """Check if connected to AD system."""
        return self._connected
    
    @abstractmethod
    def connect(self) -> bool:
        """
        Connect to the AD system.
        
        Returns:
            True if connection successful
        """
        pass
    
    @abstractmethod
    def disconnect(self) -> None:
        """Disconnect from the AD system."""
        pass
    
    @abstractmethod
    def setup_vehicle(self, world, ego_vehicle) -> bool:
        """
        Setup the ego vehicle with AD system control.
        
        Args:
            world: CARLA world object
            ego_vehicle: CARLA vehicle actor
            
        Returns:
            True if setup successful
        """
        pass
    
    @abstractmethod
    def setup_sensors(self, world, ego_vehicle, sensor_config: List[dict]) -> List:
        """
        Setup sensors required by the AD system.
        
        Args:
            world: CARLA world object
            ego_vehicle: CARLA vehicle actor
            sensor_config: List of sensor configurations
            
        Returns:
            List of sensor actors
        """
        pass
    
    @abstractmethod
    def set_destination(self, destination) -> bool:
        """
        Set navigation destination for the AD system.
        
        Args:
            destination: carla.Transform or (x, y, z) tuple
            
        Returns:
            True if destination set successfully
        """
        pass
    
    @abstractmethod
    def start(self) -> bool:
        """
        Start the AD system control loop.
        
        Returns:
            True if started successfully
        """
        pass
    
    @abstractmethod
    def stop(self) -> None:
        """Stop the AD system control loop."""
        pass
    
    @abstractmethod
    def get_status(self) -> Dict[str, Any]:
        """
        Get current status of the AD system.
        
        Returns:
            Dictionary with status information
        """
        pass
    
    def cleanup(self) -> None:
        """Cleanup all resources."""
        logger.info(f"[{self.name}] Cleaning up...")
        
        self.stop()
        
        # Destroy sensors
        for sensor in self.sensors:
            try:
                if hasattr(sensor, 'stop'):
                    sensor.stop()
                if hasattr(sensor, 'destroy'):
                    sensor.destroy()
            except Exception as e:
                logger.warning(f"[{self.name}] Sensor cleanup error: {e}")
        self.sensors.clear()
        
        self.disconnect()
        
        self.world = None
        self.ego_vehicle = None
        logger.info(f"[{self.name}] Cleanup complete")


class SensorFactory:
    """Factory for creating CARLA sensors."""
    
    @staticmethod
    def create_sensor(world, vehicle, sensor_type: str, config: dict):
        """
        Create a sensor and attach to vehicle.
        
        Args:
            world: CARLA world
            vehicle: Vehicle to attach sensor to
            sensor_type: Type of sensor (camera, lidar, gnss, imu, etc.)
            config: Sensor configuration
            
        Returns:
            Sensor actor
        """
        try:
            import carla
        except ImportError:
            logger.error("carla package not installed")
            return None
        
        bp_library = world.get_blueprint_library()
        
        # Sensor type mapping
        sensor_bp_map = {
            "camera": "sensor.camera.rgb",
            "camera_rgb": "sensor.camera.rgb",
            "camera_depth": "sensor.camera.depth",
            "camera_semantic": "sensor.camera.semantic_segmentation",
            "lidar": "sensor.lidar.ray_cast",
            "lidar_semantic": "sensor.lidar.ray_cast_semantic",
            "radar": "sensor.other.radar",
            "gnss": "sensor.other.gnss",
            "imu": "sensor.other.imu",
            "collision": "sensor.other.collision",
            "lane_invasion": "sensor.other.lane_invasion",
        }
        
        bp_name = sensor_bp_map.get(sensor_type, sensor_type)
        bp = bp_library.find(bp_name)
        
        if not bp:
            logger.error(f"Sensor blueprint not found: {bp_name}")
            return None
        
        # Apply attributes
        for key, value in config.get("attributes", {}).items():
            if bp.has_attribute(key):
                bp.set_attribute(key, str(value))
        
        # Create transform
        loc = config.get("location", {})
        rot = config.get("rotation", {})
        transform = carla.Transform(
            carla.Location(
                x=loc.get("x", 0),
                y=loc.get("y", 0),
                z=loc.get("z", 2.5)
            ),
            carla.Rotation(
                pitch=rot.get("pitch", 0),
                yaw=rot.get("yaw", 0),
                roll=rot.get("roll", 0)
            )
        )
        
        # Spawn sensor
        sensor = world.spawn_actor(bp, transform, attach_to=vehicle)
        logger.debug(f"Created sensor: {sensor_type} at {transform.location}")
        
        return sensor
