"""
CARLA Runner with AD System Integration.

Supports running scenarios with external autonomous driving systems:
- Apollo (Baidu)
- Autoware (Open Source)
- CARLA Autopilot (built-in)

Usage:
    from carla_runner.ad_runner import run_scenario_with_ad
    
    result = run_scenario_with_ad(
        scenario_path="path/to/scenario.py",
        ad_system="apollo",  # or "autoware", "autopilot"
        ad_config={
            "apollo_root": "/apollo",
            "cyber_master_ip": "localhost",
        }
    )
"""
import importlib.util
import logging
import math
import os
import random
import time
from typing import Any, Dict, List, Optional

from .ad_bridge import get_ad_bridge, ADSystemBridge

logger = logging.getLogger("driveforge.ad_runner")

# Default configurations
DEFAULT_CARLA_HOST = os.getenv("CARLA_HOST", "localhost")
DEFAULT_CARLA_PORT = int(os.getenv("CARLA_PORT", "2000"))
DEFAULT_SIM_DURATION = int(os.getenv("CARLA_SIM_DURATION", "60"))


def _load_scenario_config(scenario_path: str) -> dict:
    """Load scenario config from generated Python file."""
    try:
        spec = importlib.util.spec_from_file_location("scenario_module", scenario_path)
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if hasattr(module, "get_config"):
                return module.get_config()
    except Exception as e:
        logger.warning(f"Failed to load scenario config: {e}")
    return {}


def run_scenario_with_ad(
    scenario_path: str,
    ad_system: str = "autopilot",
    ad_config: dict = None,
    carla_host: str = None,
    carla_port: int = None,
    timeout_seconds: int = None,
    destination: tuple = None,
) -> Dict[str, Any]:
    """
    Run a CARLA scenario with an autonomous driving system.
    
    Args:
        scenario_path: Path to scenario Python file
        ad_system: AD system to use ("apollo", "autoware", "autopilot")
        ad_config: Configuration for the AD system
        carla_host: CARLA server host
        carla_port: CARLA server port
        timeout_seconds: Maximum simulation duration
        destination: Optional destination as (x, y, z) tuple
        
    Returns:
        Dictionary with:
        - success: bool
        - timeout: bool
        - duration: float
        - metrics: dict with collision, min_ttc, min_distance, etc.
        - ad_status: dict with AD system status
        - log: str
    """
    host = carla_host or DEFAULT_CARLA_HOST
    port = carla_port or DEFAULT_CARLA_PORT
    timeout = timeout_seconds or DEFAULT_SIM_DURATION
    
    logger.info(f"[AD Runner] Starting scenario with {ad_system}")
    logger.info(f"  Scenario: {scenario_path}")
    logger.info(f"  CARLA: {host}:{port}, timeout={timeout}s")
    
    start_time = time.time()
    
    # Initialize metrics
    metrics = {
        "collision": False,
        "min_ttc": float("inf"),
        "min_distance": float("inf"),
        "lane_departure": 0.0,
        "control_instability": 0.0,
    }
    log_lines = []
    
    # Load scenario config
    config = _load_scenario_config(scenario_path)
    logger.info(f"  Config: map={config.get('map')}, ego_speed={config.get('ego_speed')}")
    
    # Import CARLA
    try:
        import carla
    except ImportError:
        error_msg = "carla package not installed"
        logger.error(error_msg)
        return {
            "success": False,
            "timeout": False,
            "duration": time.time() - start_time,
            "metrics": {},
            "ad_status": {},
            "log": error_msg,
        }
    
    # Initialize AD bridge
    ad_bridge = get_ad_bridge(ad_system, ad_config or {})
    logger.info(f"  AD System: {ad_bridge.name}")
    
    # CARLA resources
    client = None
    world = None
    ego_vehicle = None
    npc_vehicles = []
    collision_sensor = None
    collision_history = []
    
    try:
        # Connect to CARLA
        client = carla.Client(host, port)
        client.set_timeout(30.0)
        version = client.get_server_version()
        logger.info(f"  Connected to CARLA {version}")
        log_lines.append(f"CARLA {version}")
        
        # Get world
        world = client.get_world()
        
        # Load map if needed
        current_map = world.get_map().name.split("/")[-1]
        map_name = config.get("map", "Town05")
        
        if current_map != map_name:
            available_maps = [m.split("/")[-1] for m in client.get_available_maps()]
            if map_name in available_maps:
                logger.info(f"  Loading map: {map_name}")
                world = client.load_world(map_name)
                time.sleep(3.0)
            else:
                logger.warning(f"  Map {map_name} not available, using {current_map}")
        
        # Set weather
        weather = carla.WeatherParameters()
        rain = config.get("weather_rain", 0.0)
        if rain > 0:
            weather.precipitation = rain * 100
            weather.precipitation_deposits = rain * 100
            weather.wetness = rain * 80
            world.set_weather(weather)
            logger.info(f"  Weather: rain={rain}")
        
        # Get spawn points
        spawn_points = world.get_map().get_spawn_points()
        if not spawn_points:
            raise RuntimeError("No spawn points available")
        
        # Spawn ego vehicle
        blueprint_library = world.get_blueprint_library()
        ego_bp = blueprint_library.filter("vehicle.tesla.model3")[0]
        ego_transform = random.choice(spawn_points)
        ego_vehicle = world.spawn_actor(ego_bp, ego_transform)
        logger.info(f"  Ego spawned at {ego_transform.location}")
        log_lines.append(f"Ego: {ego_bp.id}")
        
        # Connect to AD system
        if not ad_bridge.connect():
            logger.warning(f"  AD system connection failed, using simulation mode")
        
        # Setup vehicle with AD system
        ad_bridge.setup_vehicle(world, ego_vehicle)
        
        # Setup sensors
        sensor_config = config.get("sensors", None)
        ad_sensors = ad_bridge.setup_sensors(world, ego_vehicle, sensor_config)
        
        # Setup collision sensor for metrics
        collision_bp = blueprint_library.find("sensor.other.collision")
        collision_sensor = world.spawn_actor(
            collision_bp,
            carla.Transform(),
            attach_to=ego_vehicle
        )
        
        def on_collision(event):
            try:
                other_type = event.other_actor.type_id if event.other_actor else "unknown"
            except Exception:
                other_type = "unknown"
            collision_history.append({"type": other_type, "time": time.time() - start_time})
            logger.warning(f"  COLLISION with {other_type}")
        
        collision_sensor.listen(on_collision)
        
        # Spawn NPC traffic
        density = config.get("traffic_density", 0.3)
        num_npcs = int(density * 20)
        vehicle_bps = blueprint_library.filter("vehicle.*")
        tm_port = port + 6000
        traffic_manager = client.get_trafficmanager(tm_port)
        
        for i in range(min(num_npcs, len(spawn_points) - 1)):
            try:
                npc_bp = random.choice(list(vehicle_bps))
                npc_transform = spawn_points[(i + 1) % len(spawn_points)]
                npc = world.spawn_actor(npc_bp, npc_transform)
                npc.set_autopilot(True, tm_port)
                npc_vehicles.append(npc)
            except Exception:
                pass
        
        logger.info(f"  Spawned {len(npc_vehicles)} NPC vehicles")
        
        # Set destination if provided
        if destination:
            ad_bridge.set_destination(destination)
        
        # Start AD system
        if not ad_bridge.start():
            logger.warning("  AD system failed to start, using CARLA autopilot")
            ego_vehicle.set_autopilot(True, tm_port)
        
        # Run simulation
        logger.info(f"  Running simulation for {timeout}s...")
        sim_start = time.time()
        last_log = sim_start
        
        while (time.time() - sim_start) < timeout:
            # Check collision
            if collision_history:
                logger.info("  Stopping due to collision")
                break
            
            # Check ego state
            try:
                actors = world.get_actors([ego_vehicle.id])
                if not actors:
                    logger.warning("  Ego vehicle destroyed")
                    break
                
                ego_transform = ego_vehicle.get_transform()
                ego_velocity = ego_vehicle.get_velocity()
                ego_speed = math.sqrt(
                    ego_velocity.x**2 + ego_velocity.y**2 + ego_velocity.z**2
                )
            except Exception as e:
                logger.warning(f"  Ego state error: {e}")
                break
            
            # Collect metrics
            try:
                all_vehicles = world.get_actors().filter("vehicle.*")
                for vehicle in all_vehicles:
                    if vehicle.id == ego_vehicle.id:
                        continue
                    try:
                        npc_transform = vehicle.get_transform()
                        distance = ego_transform.location.distance(npc_transform.location)
                        
                        if distance < metrics["min_distance"]:
                            metrics["min_distance"] = distance
                        
                        # TTC calculation
                        npc_velocity = vehicle.get_velocity()
                        rel_vel = math.sqrt(
                            (ego_velocity.x - npc_velocity.x)**2 +
                            (ego_velocity.y - npc_velocity.y)**2
                        )
                        if rel_vel > 0.1 and distance > 0:
                            ttc = distance / rel_vel
                            if ttc < metrics["min_ttc"]:
                                metrics["min_ttc"] = ttc
                    except Exception:
                        continue
            except Exception:
                pass
            
            # Lane departure
            try:
                waypoint = world.get_map().get_waypoint(ego_transform.location)
                if waypoint:
                    lane_center = waypoint.transform.location
                    lateral_offset = abs(ego_transform.location.y - lane_center.y)
                    if lateral_offset > metrics["lane_departure"]:
                        metrics["lane_departure"] = lateral_offset
            except Exception:
                pass
            
            # Progress log
            now = time.time()
            if now - last_log >= 5.0:
                elapsed = now - sim_start
                ad_status = ad_bridge.get_status()
                logger.info(
                    f"  [{elapsed:.1f}s/{timeout}s] "
                    f"speed={ego_speed*3.6:.1f}km/h, "
                    f"min_dist={metrics['min_distance']:.1f}m, "
                    f"AD={ad_status.get('running', False)}"
                )
                last_log = now
            
            time.sleep(0.1)
        
        # Finalize metrics
        metrics["collision"] = len(collision_history) > 0
        
        if metrics["min_ttc"] == float("inf"):
            metrics["min_ttc"] = 999.0
        if metrics["min_distance"] == float("inf"):
            metrics["min_distance"] = 100.0
        
        metrics = {k: round(v, 2) if isinstance(v, float) else v for k, v in metrics.items()}
        
        duration = time.time() - start_time
        ad_status = ad_bridge.get_status()
        
        logger.info(f"  Simulation completed in {duration:.2f}s")
        logger.info(f"  Metrics: {metrics}")
        logger.info(f"  AD Status: {ad_status}")
        
        return {
            "success": True,
            "timeout": False,
            "duration": round(duration, 2),
            "metrics": metrics,
            "ad_status": ad_status,
            "log": "\n".join(log_lines),
        }
        
    except Exception as e:
        logger.error(f"  Scenario error: {e}")
        import traceback
        traceback.print_exc()
        
        return {
            "success": False,
            "timeout": False,
            "duration": time.time() - start_time,
            "metrics": metrics,
            "ad_status": ad_bridge.get_status() if ad_bridge else {},
            "log": str(e),
        }
        
    finally:
        # Cleanup
        logger.info("  Cleaning up...")
        
        # Stop AD system
        try:
            ad_bridge.cleanup()
        except Exception as e:
            logger.warning(f"  AD cleanup error: {e}")
        
        # Stop collision sensor
        if collision_sensor:
            try:
                collision_sensor.stop()
                collision_sensor.destroy()
            except Exception:
                pass
        
        # Disable autopilots
        if ego_vehicle:
            try:
                ego_vehicle.set_autopilot(False)
            except Exception:
                pass
        
        for npc in npc_vehicles:
            try:
                npc.set_autopilot(False)
            except Exception:
                pass
        
        time.sleep(0.2)
        
        # Destroy vehicles
        for npc in npc_vehicles:
            try:
                npc.destroy()
            except Exception:
                pass
        
        if ego_vehicle:
            try:
                ego_vehicle.destroy()
            except Exception:
                pass
        
        logger.info("  Cleanup complete")


# Convenience functions for specific AD systems

def run_with_apollo(
    scenario_path: str,
    apollo_root: str = None,
    cyber_master_ip: str = None,
    **kwargs
) -> Dict[str, Any]:
    """Run scenario with Apollo AD system."""
    config = {}
    if apollo_root:
        config["apollo_root"] = apollo_root
    if cyber_master_ip:
        config["cyber_master_ip"] = cyber_master_ip
    
    return run_scenario_with_ad(
        scenario_path=scenario_path,
        ad_system="apollo",
        ad_config=config,
        **kwargs
    )


def run_with_autoware(
    scenario_path: str,
    autoware_root: str = None,
    ros_domain_id: int = None,
    map_path: str = None,
    **kwargs
) -> Dict[str, Any]:
    """Run scenario with Autoware AD system."""
    config = {}
    if autoware_root:
        config["autoware_root"] = autoware_root
    if ros_domain_id is not None:
        config["ros_domain_id"] = ros_domain_id
    if map_path:
        config["map_path"] = map_path
    
    return run_scenario_with_ad(
        scenario_path=scenario_path,
        ad_system="autoware",
        ad_config=config,
        **kwargs
    )


def run_with_autopilot(
    scenario_path: str,
    target_speed: int = 30,
    **kwargs
) -> Dict[str, Any]:
    """Run scenario with CARLA built-in autopilot."""
    return run_scenario_with_ad(
        scenario_path=scenario_path,
        ad_system="autopilot",
        ad_config={"target_speed": target_speed, "use_autopilot": True},
        **kwargs
    )


if __name__ == "__main__":
    # Example usage
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python ad_runner.py <scenario_path> [ad_system]")
        print("  ad_system: apollo, autoware, autopilot (default)")
        sys.exit(1)
    
    scenario = sys.argv[1]
    ad_sys = sys.argv[2] if len(sys.argv) > 2 else "autopilot"
    
    result = run_scenario_with_ad(scenario, ad_system=ad_sys)
    print(f"\nResult: {result}")
