"""
Manual/Autopilot Bridge for CARLA.

This bridge uses CARLA's built-in Traffic Manager autopilot for vehicle control.
Useful for baseline testing or when no external AD system is available.
"""
import logging
import time
from typing import Any, Dict, List, Optional

from .base import ADSystemBridge, SensorFactory

logger = logging.getLogger("driveforge.ad_bridge.manual")


class ManualBridge(ADSystemBridge):
    """
    Bridge using CARLA's built-in autopilot (Traffic Manager).
    
    Configuration:
        use_autopilot: Enable Traffic Manager autopilot
        tm_port: Traffic Manager port
        target_speed: Target speed in km/h
        ignore_lights: Ignore traffic lights probability
        ignore_signs: Ignore traffic signs probability
        distance_to_leading: Distance to leading vehicle
        lane_change_probability: Random lane change probability
    """
    
    def __init__(self, config: dict = None):
        super().__init__(config)
        
        config = config or {}
        self.use_autopilot = config.get("use_autopilot", True)
        self.tm_port = config.get("tm_port", 8000)
        self.target_speed = config.get("target_speed", 30)  # km/h
        self.ignore_lights = config.get("ignore_lights", 0.0)
        self.ignore_signs = config.get("ignore_signs", 0.0)
        self.distance_to_leading = config.get("distance_to_leading", 3.0)
        self.lane_change_probability = config.get("lane_change_probability", 0.0)
        
        self._traffic_manager = None
        self._destination = None
    
    def connect(self) -> bool:
        """No external connection needed for manual/autopilot mode."""
        logger.info("[Manual] Initializing manual/autopilot bridge...")
        self._connected = True
        return True
    
    def disconnect(self) -> None:
        """Cleanup."""
        self._connected = False
        self._traffic_manager = None
        logger.info("[Manual] Disconnected")
    
    def setup_vehicle(self, world, ego_vehicle) -> bool:
        """Setup vehicle with CARLA autopilot."""
        logger.info("[Manual] Setting up vehicle...")
        
        self.world = world
        self.ego_vehicle = ego_vehicle
        
        if self.use_autopilot:
            try:
                # Get Traffic Manager
                client = world.get_client() if hasattr(world, 'get_client') else None
                if client:
                    self._traffic_manager = client.get_trafficmanager(self.tm_port)
                    self._configure_traffic_manager()
                else:
                    logger.warning("[Manual] Could not get client for Traffic Manager")
            except Exception as e:
                logger.warning(f"[Manual] Failed to setup Traffic Manager: {e}")
        
        logger.info("[Manual] Vehicle setup complete")
        return True
    
    def _configure_traffic_manager(self):
        """Configure Traffic Manager settings."""
        if not self._traffic_manager or not self.ego_vehicle:
            return
        
        tm = self._traffic_manager
        vehicle = self.ego_vehicle
        
        try:
            # Global settings
            tm.set_global_distance_to_leading_vehicle(self.distance_to_leading)
            
            # Per-vehicle settings
            # Target speed as percentage difference from speed limit
            # Negative = faster, Positive = slower
            speed_diff = -((self.target_speed - 30) / 30 * 100)
            tm.vehicle_percentage_speed_difference(vehicle, speed_diff)
            
            # Traffic light behavior
            tm.ignore_lights_percentage(vehicle, self.ignore_lights * 100)
            tm.ignore_signs_percentage(vehicle, self.ignore_signs * 100)
            
            # Lane change behavior
            tm.random_left_lanechange_percentage(vehicle, self.lane_change_probability * 100)
            tm.random_right_lanechange_percentage(vehicle, self.lane_change_probability * 100)
            
            # Set synchronous mode if world is in sync mode
            tm.set_synchronous_mode(True)
            
            logger.info(f"[Manual] Traffic Manager configured: speed={self.target_speed}km/h")
            
        except Exception as e:
            logger.warning(f"[Manual] TM configuration error: {e}")
    
    def setup_sensors(self, world, ego_vehicle, sensor_config: List[dict] = None) -> List:
        """Setup basic sensors for monitoring."""
        logger.info("[Manual] Setting up sensors...")
        
        # Default minimal sensor set
        default_sensors = [
            {
                "type": "collision",
                "id": "collision_sensor",
                "location": {"x": 0, "y": 0, "z": 0},
            },
            {
                "type": "lane_invasion",
                "id": "lane_sensor",
                "location": {"x": 0, "y": 0, "z": 0},
            },
        ]
        
        configs = sensor_config or default_sensors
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
        
        logger.info(f"[Manual] Created {len(self.sensors)} sensors")
        return self.sensors
    
    def set_destination(self, destination) -> bool:
        """Set destination for route following (with autopilot)."""
        logger.info(f"[Manual] Setting destination: {destination}")
        
        self._destination = destination
        
        if not self._traffic_manager or not self.ego_vehicle:
            return True
        
        try:
            # Convert destination to CARLA Location
            import carla
            
            if hasattr(destination, 'location'):
                target = destination.location
            elif isinstance(destination, (list, tuple)):
                target = carla.Location(x=destination[0], y=destination[1], z=destination[2] if len(destination) > 2 else 0)
            else:
                logger.warning("[Manual] Unknown destination format")
                return False
            
            # Set route for Traffic Manager
            # Note: TM will follow the route when set_path is used
            # This requires waypoints, so we'll use global planner
            
            map = self.world.get_map()
            start_wp = map.get_waypoint(self.ego_vehicle.get_location())
            end_wp = map.get_waypoint(target)
            
            if start_wp and end_wp:
                # Generate route
                from agents.navigation.global_route_planner import GlobalRoutePlanner
                grp = GlobalRoutePlanner(map, sampling_resolution=2.0)
                route = grp.trace_route(start_wp.transform.location, end_wp.transform.location)
                
                if route:
                    path = [wp.transform.location for wp, _ in route]
                    self._traffic_manager.set_path(self.ego_vehicle, path)
                    logger.info(f"[Manual] Route set with {len(path)} waypoints")
            
            return True
            
        except ImportError:
            logger.warning("[Manual] GlobalRoutePlanner not available")
            return True
        except Exception as e:
            logger.warning(f"[Manual] Failed to set route: {e}")
            return True
    
    def start(self) -> bool:
        """Start autopilot."""
        logger.info("[Manual] Starting autopilot...")
        
        if not self.ego_vehicle:
            logger.error("[Manual] No vehicle set")
            return False
        
        self._running = True
        
        if self.use_autopilot:
            try:
                self.ego_vehicle.set_autopilot(True, self.tm_port)
                logger.info("[Manual] Autopilot enabled")
            except Exception as e:
                logger.error(f"[Manual] Failed to enable autopilot: {e}")
                return False
        
        return True
    
    def stop(self) -> None:
        """Stop autopilot."""
        logger.info("[Manual] Stopping autopilot...")
        
        self._running = False
        
        if self.ego_vehicle:
            try:
                self.ego_vehicle.set_autopilot(False)
                
                # Apply brake
                import carla
                control = carla.VehicleControl()
                control.throttle = 0.0
                control.brake = 1.0
                self.ego_vehicle.apply_control(control)
                
            except Exception as e:
                logger.warning(f"[Manual] Error stopping: {e}")
        
        logger.info("[Manual] Autopilot stopped")
    
    def get_status(self) -> Dict[str, Any]:
        """Get autopilot status."""
        velocity = None
        if self.ego_vehicle:
            try:
                v = self.ego_vehicle.get_velocity()
                velocity = (v.x**2 + v.y**2 + v.z**2) ** 0.5 * 3.6  # m/s to km/h
            except Exception:
                pass
        
        return {
            "system": "Manual/Autopilot",
            "connected": self._connected,
            "running": self._running,
            "use_autopilot": self.use_autopilot,
            "tm_port": self.tm_port,
            "target_speed": self.target_speed,
            "current_speed": round(velocity, 1) if velocity else None,
            "destination": self._destination,
            "sensors": len(self.sensors),
        }
    
    def apply_control(self, throttle: float = 0, steer: float = 0, brake: float = 0) -> None:
        """
        Apply manual control (when autopilot is disabled).
        
        Args:
            throttle: 0.0 to 1.0
            steer: -1.0 (left) to 1.0 (right)
            brake: 0.0 to 1.0
        """
        if not self.ego_vehicle or self.use_autopilot:
            return
        
        try:
            import carla
            control = carla.VehicleControl()
            control.throttle = max(0.0, min(1.0, throttle))
            control.steer = max(-1.0, min(1.0, steer))
            control.brake = max(0.0, min(1.0, brake))
            self.ego_vehicle.apply_control(control)
        except Exception as e:
            logger.error(f"[Manual] Control error: {e}")
