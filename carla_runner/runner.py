"""
CARLA Runner: execute scenarios with real CARLA or simulation mode.

Modes:
- CARLA_MODE=real: Connect to real CARLA server and execute scenario
- CARLA_MODE=simulate (default): Return simulated metrics for testing without CARLA
"""
import importlib.util
import logging
import math
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("driveforge.runner")

# Mode: "real" for actual CARLA, "simulate" for mock
CARLA_MODE = os.getenv("CARLA_MODE", "simulate")

# ScenarioRunner path (if using ScenarioRunner CLI)
SCENARIO_RUNNER_PATH = os.getenv("SCENARIO_RUNNER_PATH", "")


def _check_carla_connection(host: str, port: int, timeout: float = 5.0) -> bool:
    """Check if CARLA server is reachable."""
    try:
        import carla
        client = carla.Client(host, port)
        client.set_timeout(timeout)
        client.get_server_version()
        return True
    except Exception as e:
        logger.warning(f"CARLA connection check failed: {e}")
        return False


def _load_scenario_config(scenario_path: str) -> dict:
    """Load scenario config from .osc (OpenSCENARIO 2.0) or legacy .py file."""
    if scenario_path.endswith(".osc"):
        try:
            from scenario_builder.osc2_parser import parse_osc2
            return parse_osc2(scenario_path)
        except Exception as e:
            logger.warning(f"Failed to parse OSC2 file: {e}")
            return {}

    # Legacy .py support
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


def _find_junction_ahead(ego_wp, max_dist: float = 150.0):
    """
    Search forward from ego_wp to find the nearest junction.
    Returns (junction, entry_wp) or (None, None).
    """
    search_wp = ego_wp
    traveled = 0.0
    step = 5.0
    while traveled < max_dist:
        next_wps = search_wp.next(step)
        if not next_wps:
            break
        search_wp = next_wps[0]
        traveled += step
        if search_wp.is_junction:
            junction = search_wp.get_junction()
            if junction:
                return junction, search_wp
    return None, None


def _get_actor_spawn_transform(carla_map, ego_wp, relative_position: str, trigger_distance: float, junction=None):
    """
    Compute a spawn Transform for an actor based on its relative position to ego.
    For junction-related positions (oncoming, crossing), uses the junction object.
    Returns (carla.Transform, description_str) or (None, reason_str).
    """
    try:
        import carla

        if relative_position in ("ahead", "far_ahead"):
            wps = ego_wp.next(trigger_distance + 5)
            if wps:
                return wps[0].transform, f"ahead {trigger_distance}m"
            return None, "no waypoint ahead"

        elif relative_position == "behind":
            wps = ego_wp.previous(trigger_distance + 5)
            if wps:
                return wps[0].transform, f"behind {trigger_distance}m"
            return None, "no waypoint behind"

        elif relative_position == "oncoming":
            # Strategy: find the junction entry waypoint from opposite direction
            if junction is None:
                junction, _ = _find_junction_ahead(ego_wp)

            if junction:
                all_wp_pairs = junction.get_waypoints(carla.LaneType.Driving)
                ego_fwd = ego_wp.transform.get_forward_vector()

                # Find entry waypoints that are roughly opposite to ego's direction
                oncoming_candidates = []
                for entry_wp, exit_wp in all_wp_pairs:
                    entry_fwd = entry_wp.transform.get_forward_vector()
                    # Dot product: -1 = opposite direction, +1 = same direction
                    dot = ego_fwd.x * entry_fwd.x + ego_fwd.y * entry_fwd.y
                    if dot < -0.3:  # Roughly opposite direction (oncoming)
                        oncoming_candidates.append(entry_wp)

                if oncoming_candidates:
                    # Pick the one closest to ego's projected path
                    ego_loc = ego_wp.transform.location
                    oncoming_candidates.sort(
                        key=lambda wp: wp.transform.location.distance(ego_loc)
                    )
                    chosen = oncoming_candidates[0]
                    # Go back from junction entry to spawn the vehicle
                    spawn_wps = chosen.previous(trigger_distance + 5)
                    if spawn_wps:
                        loc = spawn_wps[0].transform.location
                        return spawn_wps[0].transform, f"oncoming via junction @({loc.x:.1f},{loc.y:.1f})"
                    return chosen.transform, f"oncoming at junction entry"

            # Fallback: try left lane (opposite direction)
            left_wp = ego_wp.get_left_lane()
            attempts = 0
            while left_wp and attempts < 5:
                if left_wp.lane_type == carla.LaneType.Driving:
                    # Check if this lane is opposite direction
                    ego_fwd = ego_wp.transform.get_forward_vector()
                    left_fwd = left_wp.transform.get_forward_vector()
                    dot = ego_fwd.x * left_fwd.x + ego_fwd.y * left_fwd.y
                    if dot < 0:  # Opposite direction
                        # Go forward in the left lane's direction (which is backward from ego's view)
                        spawn_wps = left_wp.next(trigger_distance + 5)
                        if spawn_wps:
                            loc = spawn_wps[0].transform.location
                            return spawn_wps[0].transform, f"oncoming left lane @({loc.x:.1f},{loc.y:.1f})"
                left_wp = left_wp.get_left_lane()
                attempts += 1

            return None, "no oncoming lane found"

        elif relative_position in ("left", "adjacent_left", "ahead_left"):
            left_wp = ego_wp.get_left_lane()
            if left_wp and left_wp.lane_type == carla.LaneType.Driving:
                advance_d = trigger_distance if "ahead" in relative_position else 5
                wps = left_wp.next(advance_d)
                if wps:
                    return wps[0].transform, f"left lane +{advance_d}m"
            return None, "no left driving lane"

        elif relative_position in ("right", "adjacent_right", "ahead_right", "parked_right"):
            right_wp = ego_wp.get_right_lane()
            if right_wp and right_wp.lane_type == carla.LaneType.Driving:
                advance_d = trigger_distance if "ahead" in relative_position else 5
                wps = right_wp.next(advance_d)
                if wps:
                    return wps[0].transform, f"right lane +{advance_d}m"
            return None, "no right driving lane"

        elif relative_position in ("crossing_left", "crossing_right"):
            if junction is None:
                junction, _ = _find_junction_ahead(ego_wp)

            if junction:
                all_wp_pairs = junction.get_waypoints(carla.LaneType.Driving)
                ego_fwd = ego_wp.transform.get_forward_vector()

                # Find perpendicular entry waypoints
                perp_left = []
                perp_right = []
                for entry_wp, exit_wp in all_wp_pairs:
                    entry_fwd = entry_wp.transform.get_forward_vector()
                    # Cross product Z: positive = left of ego, negative = right
                    cross_z = ego_fwd.x * entry_fwd.y - ego_fwd.y * entry_fwd.x
                    dot = abs(ego_fwd.x * entry_fwd.x + ego_fwd.y * entry_fwd.y)
                    if dot < 0.5:  # Roughly perpendicular
                        if cross_z > 0:
                            perp_left.append(entry_wp)
                        else:
                            perp_right.append(entry_wp)

                chosen_list = perp_left if "left" in relative_position else perp_right
                if chosen_list:
                    chosen = chosen_list[0]
                    spawn_wps = chosen.previous(trigger_distance + 5)
                    if spawn_wps:
                        loc = spawn_wps[0].transform.location
                        return spawn_wps[0].transform, f"crossing_{relative_position.split('_')[1]} @({loc.x:.1f},{loc.y:.1f})"
                    return chosen.transform, f"crossing at junction"

            return None, "no junction for crossing"

        elif relative_position in ("behind_left", "behind_right"):
            # Behind ego, in adjacent lane
            side_wp = ego_wp.get_left_lane() if "left" in relative_position else ego_wp.get_right_lane()
            if side_wp and side_wp.lane_type == carla.LaneType.Driving:
                wps = side_wp.previous(trigger_distance + 5)
                if wps:
                    return wps[0].transform, f"behind_{relative_position.split('_')[1]} -{trigger_distance}m"
            return None, f"no {relative_position.split('_')[1]} lane behind"

    except Exception as e:
        logger.warning(f"Actor spawn position calc failed ({relative_position}): {e}")
    return None, f"exception: {relative_position}"


def _set_ego_route(carla_map, ego_vehicle, traffic_manager, config: dict):
    """
    Configure the ego vehicle's route through the next junction based on ego.route.
    Returns the junction object if found (for actor spawning), or None.
    """
    try:
        import carla

        ego_route = config.get("ego_route") or "straight"

        # Infer from risk_category if not explicit
        if ego_route == "straight":
            risk_cat = (config.get("risk_category") or "").lower()
            if "left_turn" in risk_cat or "left turn" in risk_cat:
                ego_route = "turn_left"
            elif "right_turn" in risk_cat or "right turn" in risk_cat:
                ego_route = "turn_right"

        ego_wp = carla_map.get_waypoint(ego_vehicle.get_location())
        ego_fwd = ego_wp.transform.get_forward_vector()
        logger.debug(f"  Ego wp: road={ego_wp.road_id}, lane={ego_wp.lane_id}, fwd=({ego_fwd.x:.2f},{ego_fwd.y:.2f})")

        # Find junction ahead
        junction, junction_entry_wp = _find_junction_ahead(ego_wp)
        if not junction:
            logger.info(f"  No junction found ahead for ego route={ego_route}")
            return None

        junction_id = junction.id
        logger.debug(f"  Junction found: id={junction_id}")

        if ego_route == "straight":
            # Default TM routing is fine for straight, but return junction for actor spawning
            logger.info(f"  Ego route: straight (default TM), junction_id={junction_id}")
            return junction

        all_junction_wps = junction.get_waypoints(carla.LaneType.Driving)
        logger.debug(f"  Junction has {len(all_junction_wps)} waypoint pairs")

        # Find the entry waypoint that matches ego's approach direction
        ego_entry_wp = None
        for entry_wp, exit_wp in all_junction_wps:
            entry_fwd = entry_wp.transform.get_forward_vector()
            dot = ego_fwd.x * entry_fwd.x + ego_fwd.y * entry_fwd.y
            if dot > 0.7:  # Same direction as ego
                dist = ego_wp.transform.location.distance(entry_wp.transform.location)
                if dist < 50:
                    ego_entry_wp = entry_wp
                    break

        if not ego_entry_wp:
            logger.info(f"  Could not find ego's entry waypoint to junction")
            return junction

        # Find exit waypoints matching the desired maneuver
        exit_candidates = []
        for entry_wp, exit_wp in all_junction_wps:
            # Only consider paths that start from ego's entry direction
            entry_fwd = entry_wp.transform.get_forward_vector()
            entry_dot = ego_fwd.x * entry_fwd.x + ego_fwd.y * entry_fwd.y
            if entry_dot < 0.5:
                continue

            exit_fwd = exit_wp.transform.get_forward_vector()
            # Cross product Z: positive = left turn, negative = right turn
            cross_z = ego_fwd.x * exit_fwd.y - ego_fwd.y * exit_fwd.x
            dot = ego_fwd.x * exit_fwd.x + ego_fwd.y * exit_fwd.y

            if ego_route == "turn_left" and cross_z > 0.3:
                exit_candidates.append((exit_wp, cross_z))
            elif ego_route == "turn_right" and cross_z < -0.3:
                exit_candidates.append((exit_wp, -cross_z))
            elif ego_route in ("straight", "merge") and dot > 0.6:
                exit_candidates.append((exit_wp, dot))
            elif ego_route == "u_turn" and dot < -0.6:
                exit_candidates.append((exit_wp, -dot))

        if not exit_candidates:
            logger.info(f"  No exit found for ego_route={ego_route}, junction_id={junction_id}")
            return junction

        # Sort by how well it matches the desired turn
        exit_candidates.sort(key=lambda x: x[1], reverse=True)
        chosen_exit = exit_candidates[0][0]
        exit_loc = chosen_exit.transform.location
        logger.debug(f"  Chosen exit: ({exit_loc.x:.1f}, {exit_loc.y:.1f})")

        # Build route: ego current -> junction entry -> chosen exit -> beyond
        route_locs = []

        # Add waypoints leading to junction
        nav_wp = ego_wp
        for _ in range(30):
            next_wps = nav_wp.next(3)
            if not next_wps:
                break
            nav_wp = next_wps[0]
            route_locs.append(nav_wp.transform.location)
            if nav_wp.is_junction:
                break

        # Add exit and beyond
        route_locs.append(chosen_exit.transform.location)
        beyond_wps = chosen_exit.next(50)
        if beyond_wps:
            for wp in beyond_wps[:3]:
                route_locs.append(wp.transform.location)

        if len(route_locs) >= 2:
            traffic_manager.set_path(ego_vehicle, route_locs)
            logger.info(f"  Ego route set: {ego_route} ({len(route_locs)} waypoints, junction_id={junction_id})")
        else:
            logger.info(f"  Route too short ({len(route_locs)} pts), using TM default")

        return junction

    except Exception as e:
        logger.warning(f"  Failed to set ego route: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return None


def _spawn_scenario_actors(
    world,
    carla_map,
    ego_vehicle,
    ego_transform,
    config: dict,
    blueprint_library,
    traffic_manager,
    tm_port: int,
    all_spawn_points: list,
    junction=None,
) -> list:
    """
    Spawn actors defined in the DSL actors array at positions relative to ego.
    Returns list of (actor, actor_cfg) tuples for cleanup.
    """
    try:
        import carla
    except ImportError:
        return []

    actors_cfg = config.get("actors", [])
    if not actors_cfg:
        return []

    spawned = []
    ego_wp = carla_map.get_waypoint(ego_transform.location)
    used_transforms = {ego_transform.location}

    for i, actor_cfg in enumerate(actors_cfg):
        actor_type = actor_cfg.get("type", "vehicle")
        relative_pos = actor_cfg.get("relative_position", "ahead")
        behavior = actor_cfg.get("behavior", "driving")
        trigger_distance = float(actor_cfg.get("trigger_distance", 20))
        speed = actor_cfg.get("speed")

        # ── Select blueprint ──
        model = actor_cfg.get("model")
        if model:
            bp_list = list(blueprint_library.filter(model))

        if not model or not bp_list:
            if actor_type in ("pedestrian", "walker"):
                bp_list = list(blueprint_library.filter("walker.pedestrian.*"))
            elif actor_type == "cyclist":
                bp_list = (list(blueprint_library.filter("vehicle.bh.crossbike")) or
                           list(blueprint_library.filter("vehicle.diamondback.*")) or
                           list(blueprint_library.filter("vehicle.*")))
            elif actor_type == "motorcycle":
                bp_list = (list(blueprint_library.filter("vehicle.harley*")) or
                           list(blueprint_library.filter("vehicle.kawasaki*")) or
                           list(blueprint_library.filter("vehicle.yamaha*")) or
                           list(blueprint_library.filter("vehicle.*")))
            else:
                bp_list = list(blueprint_library.filter("vehicle.*"))

        if not bp_list:
            continue

        bp = random.choice(bp_list)

        # ── Compute spawn transform ──
        spawn_tf, spawn_reason = _get_actor_spawn_transform(
            carla_map, ego_wp, relative_pos, trigger_distance, junction=junction
        )

        # Fallback: unused random spawn point
        if spawn_tf is None:
            logger.debug(f"  Actor {i+1}: position calc failed ({spawn_reason}), trying fallback")
            candidates = [sp for sp in all_spawn_points
                          if sp.location.distance(ego_transform.location) > trigger_distance * 0.5
                          and sp.location not in used_transforms]
            if not candidates:
                logger.warning(f"  Actor {i+1}: no spawn point available, skipping")
                continue
            spawn_tf = random.choice(candidates)

        used_transforms.add(spawn_tf.location)

        try:
            if actor_type in ("pedestrian", "walker"):
                actor = world.try_spawn_actor(bp, spawn_tf)
                if actor is None:
                    continue
                # Attach AI controller for pedestrian navigation
                controller_bp = blueprint_library.find("controller.ai.walker")
                controller = world.spawn_actor(controller_bp, carla.Transform(), attach_to=actor)
                controller.start()
                # Walk in the direction they're facing
                fwd = spawn_tf.get_forward_vector()
                dest = carla.Location(
                    spawn_tf.location.x + fwd.x * 50,
                    spawn_tf.location.y + fwd.y * 50,
                    spawn_tf.location.z,
                )
                controller.go_to_location(dest)
                controller.set_max_speed(speed or 1.5)
                spawned.append((actor, actor_cfg))
                spawned.append((controller, {}))  # add controller for cleanup

            else:
                actor = world.try_spawn_actor(bp, spawn_tf)
                if actor is None:
                    # Retry with a nearby offset
                    offset_tf = carla.Transform(
                        carla.Location(spawn_tf.location.x + random.uniform(-2, 2),
                                       spawn_tf.location.y + random.uniform(-2, 2),
                                       spawn_tf.location.z),
                        spawn_tf.rotation,
                    )
                    actor = world.try_spawn_actor(bp, offset_tf)
                if actor is None:
                    logger.warning(f"  Actor {i+1} ({relative_pos}/{behavior}): spawn failed")
                    continue

                if behavior in ("stopped", "parked", "double_parked"):
                    actor.apply_control(carla.VehicleControl(brake=1.0, hand_brake=True))
                else:
                    actor.set_autopilot(True, tm_port)
                    actor_speed = float(speed) if speed else 40.0
                    traffic_manager.set_desired_speed(actor, actor_speed)
                    traffic_manager.auto_lane_change(actor, False)

                    # Behavior-specific TM config
                    if behavior in ("moving_straight", "crossing", "crossing_at_crosswalk",
                                    "moving_straight", "yield_then_accelerate", "right_turn_on_red"):
                        # Drive straight through junction, ignore signals to ensure passage
                        traffic_manager.ignore_lights_percentage(actor, 100)
                        traffic_manager.ignore_signs_percentage(actor, 100)

                    elif behavior in ("sudden_brake", "decelerating"):
                        traffic_manager.vehicle_percentage_speed_difference(actor, 60)

                    elif behavior in ("tailgating",):
                        traffic_manager.distance_to_leading_vehicle(actor, 0.5)

                    elif behavior in ("cut_in_left",):
                        traffic_manager.auto_lane_change(actor, True)
                        traffic_manager.force_lane_change(actor, False)  # False = left

                    elif behavior in ("cut_in_right",):
                        traffic_manager.auto_lane_change(actor, True)
                        traffic_manager.force_lane_change(actor, True)   # True = right

                    elif behavior in ("run_red_light", "illegal_overtake", "wrong_way_driving"):
                        traffic_manager.ignore_lights_percentage(actor, 100)
                        traffic_manager.ignore_signs_percentage(actor, 100)

                    elif behavior in ("erratic_driving",):
                        traffic_manager.auto_lane_change(actor, True)
                        traffic_manager.ignore_lights_percentage(actor, 80)

                spawned.append((actor, actor_cfg))

            loc = actor.get_location() if hasattr(actor, 'get_location') else spawn_tf.location
            logger.info(
                f"  Actor {i+1} spawned: type={actor_type}, pos={relative_pos}, "
                f"behavior={behavior}, dist={trigger_distance}m, loc=({loc.x:.1f},{loc.y:.1f}), reason={spawn_reason}"
            )

        except Exception as e:
            logger.warning(f"  Actor {i+1} ({relative_pos}/{behavior}): spawn exception: {e}")

    return spawned


def _run_real_carla(
    scenario_path: str,
    host: str,
    port: int,
    timeout_seconds: int,
    run_id: int = None,
    enable_recording: bool = True,
) -> dict[str, Any]:
    """Execute scenario on real CARLA server (synchronous mode)."""
    logger.info(f"[REAL MODE] Connecting to CARLA {host}:{port}")

    FIXED_DT = 0.05  # 20 Hz physics

    start = time.time()
    metrics = {
        "collision": False,
        "min_ttc": float("inf"),
        "min_distance": float("inf"),
        "lane_departure": 0.0,
        "control_instability": 0.0,
    }
    log_lines = []
    recording_result = {}

    try:
        import carla
    except ImportError:
        error_msg = "carla package not installed. Install with: pip install carla"
        logger.error(error_msg)
        return {
            "success": False, "timeout": False,
            "duration": time.time() - start, "metrics": {}, "log": error_msg,
        }

    config = _load_scenario_config(scenario_path)
    logger.info(f"  Scenario config: map={config.get('map')}, ego_speed={config.get('ego_speed')}")

    client = None
    world = None
    ego_vehicle = None
    npc_vehicles = []
    collision_sensor = None
    original_settings = None
    video_recorder = None
    traffic_manager = None

    try:
        # ── Connect ──
        client = carla.Client(host, port)
        client.set_timeout(20.0)
        version = client.get_server_version()
        logger.info(f"  Connected to CARLA {version}")
        log_lines.append(f"Connected to CARLA {version}")

        world = client.get_world()
        original_settings = world.get_settings()

        # ── Load map ──
        current_map = world.get_map().name.split("/")[-1]
        map_name = config.get("map", "Town05")

        if current_map != map_name:
            available_maps = [m.split("/")[-1] for m in client.get_available_maps()]
            if map_name in available_maps:
                logger.info(f"  Loading map: {map_name} (current: {current_map})")
                world = client.load_world(map_name)
                time.sleep(3.0)
            else:
                logger.warning(f"  Map {map_name} not available, using {current_map}")
        else:
            logger.info(f"  Using current map: {current_map}")

        # ── Enable synchronous mode ──
        settings = world.get_settings()
        settings.synchronous_mode = True
        settings.fixed_delta_seconds = FIXED_DT
        world.apply_settings(settings)
        logger.info(f"  Synchronous mode ON (dt={FIXED_DT}s)")

        # ── Traffic Manager (must also be sync) ──
        tm_port = port + 6000
        traffic_manager = client.get_trafficmanager(tm_port)
        traffic_manager.set_synchronous_mode(True)
        traffic_manager.set_random_device_seed(42)

        density = config.get("traffic_density", 0.3)
        aggressiveness = config.get("traffic_aggressiveness", 0.0)

        # Global NPC behaviour
        traffic_manager.set_global_distance_to_leading_vehicle(max(1.5, 5.0 - aggressiveness * 3))

        # ── Weather ──
        weather = carla.WeatherParameters()
        rain = config.get("weather_rain", 0.0)
        if rain > 0:
            weather.precipitation = rain * 100
            weather.precipitation_deposits = rain * 100
            weather.wetness = rain * 80
            world.set_weather(weather)
            logger.info(f"  Weather set: rain={rain}")

        # ── Spawn ego ──
        spawn_points = world.get_map().get_spawn_points()
        if not spawn_points:
            raise RuntimeError("No spawn points available")

        blueprint_library = world.get_blueprint_library()
        ego_bps = blueprint_library.filter("vehicle.tesla.model3")
        if not ego_bps:
            ego_bps = blueprint_library.filter("vehicle.*")
        ego_bp = ego_bps[0]

        ego_transform = random.choice(spawn_points)
        ego_vehicle = world.spawn_actor(ego_bp, ego_transform)
        logger.info(f"  Ego vehicle spawned at {ego_transform.location}")
        log_lines.append(f"Ego spawned: {ego_bp.id}")

        # ── Ego autopilot – lane-following configuration ──
        ego_vehicle.set_autopilot(True, tm_port)
        target_speed = config.get("ego_speed", 40)
        traffic_manager.set_desired_speed(ego_vehicle, target_speed)
        traffic_manager.auto_lane_change(ego_vehicle, False)
        traffic_manager.vehicle_percentage_speed_difference(ego_vehicle, 0)
        traffic_manager.distance_to_leading_vehicle(ego_vehicle, 5.0)
        traffic_manager.ignore_lights_percentage(ego_vehicle, 0)

        # ── Ego route (turn_left / turn_right / etc.) ──
        junction = _set_ego_route(world.get_map(), ego_vehicle, traffic_manager, config)

        # ── Spawn scenario actors from DSL actors array ──
        scenario_actors = _spawn_scenario_actors(
            world=world,
            carla_map=world.get_map(),
            ego_vehicle=ego_vehicle,
            ego_transform=ego_transform,
            config=config,
            blueprint_library=blueprint_library,
            traffic_manager=traffic_manager,
            tm_port=tm_port,
            all_spawn_points=spawn_points,
            junction=junction,
        )
        for actor, _ in scenario_actors:
            npc_vehicles.append(actor)
        logger.info(f"  Spawned {len(scenario_actors)} scenario actors from DSL")

        # ── Background NPC traffic (fills road density) ──
        dsl_actor_count = len(config.get("actors", []))
        num_bg_npcs = max(0, int(density * 15) - dsl_actor_count)
        vehicle_bps = blueprint_library.filter("vehicle.*")
        bg_spawned = 0
        for i in range(min(num_bg_npcs, len(spawn_points) - 1 - len(scenario_actors))):
            npc_bp = random.choice(list(vehicle_bps))
            # Pick a spawn point not too close to ego
            candidates = [sp for sp in spawn_points
                          if sp.location.distance(ego_transform.location) > 30]
            if not candidates:
                break
            npc_transform = random.choice(candidates)
            try:
                npc = world.try_spawn_actor(npc_bp, npc_transform)
                if npc:
                    npc.set_autopilot(True, tm_port)
                    if aggressiveness > 0.3:
                        traffic_manager.vehicle_percentage_speed_difference(
                            npc, -int(aggressiveness * 20)
                        )
                    npc_vehicles.append(npc)
                    bg_spawned += 1
            except Exception:
                pass
        logger.info(f"  Spawned {bg_spawned} background NPC vehicles")

        # ── Collision sensor ──
        collision_bp = blueprint_library.find("sensor.other.collision")
        collision_sensor = world.spawn_actor(
            collision_bp, carla.Transform(), attach_to=ego_vehicle,
        )
        collision_history = []
        def on_collision(event):
            try:
                other_type = event.other_actor.type_id if event.other_actor else "unknown"
            except Exception:
                other_type = "unknown"
            collision_history.append({"other_type": other_type, "frame": event.frame})
            logger.warning(f"  COLLISION detected with {other_type}")
        collision_sensor.listen(on_collision)

        # ── Video recorder ──
        if enable_recording and run_id is not None:
            try:
                from .video_recorder import VideoRecorder
                video_recorder = VideoRecorder(
                    world=world, vehicle=ego_vehicle, run_id=run_id,
                    views=["front", "third_person"],
                    fps=10, save_video=True, save_frames=False, frame_interval=3,
                )
                if video_recorder.setup_cameras():
                    video_recorder.start_recording()
                    logger.info("  Video recording started")
                else:
                    video_recorder = None
                    logger.warning("  Video recording setup failed")
            except Exception as e:
                logger.warning(f"  Video recording not available: {e}")
                video_recorder = None

        # ── Warm-up: let TM plan routes ──
        logger.info("  Warm-up: ticking 30 frames for TM route planning...")
        for _ in range(30):
            world.tick()

        # ── Main simulation loop (synchronous) ──
        sim_duration_cfg = int(os.getenv("CARLA_SIM_DURATION", "20"))
        simulation_duration = min(timeout_seconds, sim_duration_cfg)
        total_ticks = int(simulation_duration / FIXED_DT)
        logger.info(f"  Running simulation for {simulation_duration}s ({total_ticks} ticks, sync mode)...")

        prev_ego_speed = None
        max_speed_change = 0.0
        speed_change_sq_sum = 0.0
        speed_change_count = 0
        last_log_tick = 0
        log_interval_ticks = int(5.0 / FIXED_DT)  # every 5s of sim time

        for tick_idx in range(total_ticks):
            world.tick()

            if collision_history:
                logger.info("  Stopping early due to collision")
                break

            # ── Ego state ──
            try:
                actors = world.get_actors([ego_vehicle.id])
                if not actors or len(actors) == 0:
                    logger.warning("  Ego vehicle no longer exists, stopping simulation")
                    break
                ego_transform = ego_vehicle.get_transform()
                ego_velocity = ego_vehicle.get_velocity()
                ego_speed = math.sqrt(
                    ego_velocity.x**2 + ego_velocity.y**2 + ego_velocity.z**2
                )
                if prev_ego_speed is not None:
                    change = abs(ego_speed - prev_ego_speed)
                    if change > max_speed_change:
                        max_speed_change = change
                    speed_change_sq_sum += change * change
                    speed_change_count += 1
                prev_ego_speed = ego_speed
            except Exception as e:
                logger.warning(f"  Error getting ego state: {e}, stopping simulation")
                break

            # ── Distance / TTC (check every 2nd tick to reduce overhead) ──
            if tick_idx % 2 == 0:
                try:
                    all_vehicles = world.get_actors().filter("vehicle.*")
                    for vehicle in all_vehicles:
                        if vehicle.id == ego_vehicle.id:
                            continue
                        try:
                            npc_loc = vehicle.get_transform().location
                            distance = ego_transform.location.distance(npc_loc)
                            if distance < metrics["min_distance"]:
                                metrics["min_distance"] = distance
                            if distance > 0.1:
                                dx = npc_loc.x - ego_transform.location.x
                                dy = npc_loc.y - ego_transform.location.y
                                inv_d = 1.0 / distance
                                ux, uy = dx * inv_d, dy * inv_d
                                npc_vel = vehicle.get_velocity()
                                closing_speed = (
                                    (ego_velocity.x - npc_vel.x) * ux +
                                    (ego_velocity.y - npc_vel.y) * uy
                                )
                                if closing_speed > 0.3:
                                    ttc = distance / closing_speed
                                    if ttc < metrics["min_ttc"]:
                                        metrics["min_ttc"] = ttc
                        except Exception:
                            continue
                except Exception:
                    pass

            # ── Lane departure ──
            if tick_idx % 2 == 0:
                try:
                    waypoint = world.get_map().get_waypoint(ego_transform.location)
                    if waypoint:
                        wp_loc = waypoint.transform.location
                        fwd = waypoint.transform.get_forward_vector()
                        dx = ego_transform.location.x - wp_loc.x
                        dy = ego_transform.location.y - wp_loc.y
                        lateral_offset = abs(-fwd.y * dx + fwd.x * dy)
                        if lateral_offset > metrics["lane_departure"]:
                            metrics["lane_departure"] = lateral_offset
                except Exception:
                    pass

            # ── Video frames ──
            if video_recorder:
                video_recorder.process_frames()

            # ── Progress log ──
            if tick_idx - last_log_tick >= log_interval_ticks:
                sim_elapsed = tick_idx * FIXED_DT
                logger.info(
                    f"  Progress: {sim_elapsed:.1f}s/{simulation_duration}s, "
                    f"speed={ego_speed * 3.6:.1f}km/h, "
                    f"min_dist={metrics['min_distance']:.1f}m"
                )
                last_log_tick = tick_idx

        # ── Finalise metrics ──
        metrics["collision"] = len(collision_history) > 0

        if metrics["min_ttc"] == float("inf"):
            metrics["min_ttc"] = 999.0
        if metrics["min_distance"] == float("inf"):
            metrics["min_distance"] = 100.0

        rms_change = (
            math.sqrt(speed_change_sq_sum / speed_change_count)
            if speed_change_count > 0 else 0.0
        )
        rms_norm = min(1.0, rms_change / 2.0)
        peak_norm = min(1.0, max_speed_change / 4.0)
        metrics["control_instability"] = round(
            min(1.0, 0.5 * rms_norm + 0.5 * peak_norm), 2
        )

        metrics["min_ttc"] = round(metrics["min_ttc"], 2)
        metrics["min_distance"] = round(metrics["min_distance"], 2)
        metrics["lane_departure"] = round(metrics["lane_departure"], 2)

        if video_recorder:
            recording_result = video_recorder.stop_recording()
            logger.info(f"  Recording result: {recording_result.get('total_frames', 0)} frames")

        duration = time.time() - start
        log_lines.append(f"Simulation completed: {duration:.2f}s")
        log_lines.append(f"Metrics: {metrics}")

        logger.info(f"  Simulation completed successfully in {duration:.2f}s")
        logger.info(f"  Final metrics: collision={metrics['collision']}, min_ttc={metrics['min_ttc']}, min_distance={metrics['min_distance']}")

        return {
            "success": True, "timeout": False,
            "duration": duration, "metrics": metrics,
            "log": "\n".join(log_lines), "recording": recording_result,
        }

    except Exception as e:
        duration = time.time() - start
        logger.exception(f"  CARLA execution failed: {e}")

        if video_recorder:
            try:
                recording_result = video_recorder.stop_recording()
            except Exception:
                pass

        return {
            "success": False, "timeout": False,
            "duration": duration, "metrics": metrics,
            "log": f"Error: {e}", "recording": recording_result,
        }
    finally:
        # Cleanup video recorder first
        if video_recorder:
            try:
                video_recorder.cleanup()
            except Exception as e:
                logger.debug(f"  Video recorder cleanup: {e}")

        logger.debug("  Cleaning up CARLA actors...")

        try:
            if ego_vehicle:
                ego_vehicle.set_autopilot(False)
        except Exception:
            pass

        for npc in npc_vehicles:
            try:
                npc.set_autopilot(False)
            except Exception:
                pass

        time.sleep(0.2)

        try:
            if collision_sensor:
                collision_sensor.stop()
        except Exception as e:
            logger.debug(f"  Collision sensor stop: {e}")

        time.sleep(0.1)

        try:
            if collision_sensor:
                collision_sensor.destroy()
        except Exception as e:
            logger.debug(f"  Collision sensor destroy: {e}")

        for npc in npc_vehicles:
            try:
                npc.destroy()
            except Exception:
                pass

        try:
            if ego_vehicle:
                ego_vehicle.destroy()
        except Exception as e:
            logger.debug(f"  Ego cleanup: {e}")

        # Restore original world settings (async mode, etc.)
        try:
            if original_settings and world:
                world.apply_settings(original_settings)
                logger.debug("  World settings restored")
        except Exception as e:
            logger.debug(f"  Settings restore: {e}")

        # Disable TM sync mode so it doesn't block server
        try:
            if traffic_manager:
                traffic_manager.set_synchronous_mode(False)
        except Exception:
            pass

        logger.debug("  Cleanup complete")


def _run_simulated(
    scenario_path: str,
    host: str,
    port: int,
    timeout_seconds: int,
) -> dict[str, Any]:
    """Simulate scenario execution without CARLA (for testing)."""
    logger.info(f"[SIMULATE MODE] Generating mock metrics for {scenario_path}")
    
    start = time.time()
    
    # Load scenario config to make simulation more realistic
    config = _load_scenario_config(scenario_path)
    
    # Generate realistic-looking random metrics based on scenario
    rain = config.get("weather_rain", 0.0)
    ego_speed = config.get("ego_speed", 40)
    
    # Higher speed and rain increase collision probability
    collision_prob = 0.1 + rain * 0.2 + (ego_speed - 30) / 100
    collision = random.random() < collision_prob
    
    # TTC decreases with higher speed
    base_ttc = 15 - ego_speed / 10
    min_ttc = max(0.5, base_ttc + random.uniform(-3, 3))
    
    # Distance affected by traffic density
    density = config.get("traffic_density", 0.3)
    min_distance = max(1.0, 10 - density * 15 + random.uniform(-2, 2))
    
    # Lane departure
    lane_departure = random.uniform(0, 0.5) * (1 + rain)
    
    # Control instability
    control_instability = random.uniform(0, 0.3) * (1 + rain * 0.5)
    
    if collision:
        min_ttc = random.uniform(0, 1.5)
        min_distance = random.uniform(0, 2.0)
    
    metrics = {
        "collision": collision,
        "min_ttc": round(min_ttc, 2),
        "min_distance": round(min_distance, 2),
        "lane_departure": round(lane_departure, 2),
        "control_instability": round(control_instability, 2),
    }
    
    # Simulate execution time (0.5-2s)
    sim_time = random.uniform(0.5, 2.0)
    time.sleep(min(sim_time, 1.0))  # Cap sleep at 1s
    
    duration = time.time() - start
    
    logger.info(f"  Simulated metrics: collision={collision}, min_ttc={min_ttc:.2f}, min_distance={min_distance:.2f}")
    
    return {
        "success": True,
        "timeout": False,
        "duration": duration,
        "metrics": metrics,
        "log": f"[SIMULATED] Config: {config}\nMetrics: {metrics}",
    }


def run_scenario(
    scenario_path: str,
    host: str = "localhost",
    port: int = 2000,
    timeout_seconds: int = 300,
    run_id: int = None,
    enable_recording: bool = True,
) -> dict[str, Any]:
    """
    Execute scenario. Modes controlled by CARLA_MODE env var:
    - "real": Connect to real CARLA server
    - "simulate" (default): Return simulated metrics
    
    Args:
        scenario_path: 场景文件路径
        host: CARLA 服务器地址
        port: CARLA 服务器端口
        timeout_seconds: 超时时间
        run_id: 运行记录 ID（用于视频录制命名）
        enable_recording: 是否启用视频录制
    
    Returns dict with:
    - success: bool
    - timeout: bool
    - duration: float (seconds)
    - metrics: { collision, min_ttc, min_distance, lane_departure, control_instability }
    - log: str (stdout/stderr)
    - recording: { video_paths, frame_counts, output_dir } (仅 real 模式)
    """
    logger.info(f"run_scenario: path={scenario_path}")
    logger.info(f"  Mode: {CARLA_MODE}, Host: {host}:{port}, Timeout: {timeout_seconds}s, Recording: {enable_recording}")
    
    if not Path(scenario_path).exists():
        logger.error(f"  Scenario file not found: {scenario_path}")
        return {
            "success": False,
            "timeout": False,
            "duration": 0,
            "metrics": {},
            "log": f"Scenario file not found: {scenario_path}",
        }
    
    if CARLA_MODE == "real":
        # Check CARLA connection first
        if not _check_carla_connection(host, port):
            logger.error(f"  Cannot connect to CARLA at {host}:{port}")
            return {
                "success": False,
                "timeout": False,
                "duration": 0,
                "metrics": {},
                "log": f"Cannot connect to CARLA at {host}:{port}. Is CARLA server running?",
            }
        return _run_real_carla(scenario_path, host, port, timeout_seconds, run_id, enable_recording)
    else:
        return _run_simulated(scenario_path, host, port, timeout_seconds)
