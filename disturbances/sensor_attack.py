"""
Sensor disturbance (adversarial testing): camera_blur, lidar_dropout, gps_bias.
Module plugin: apply from DSL sensor_disturbance to CARLA sensors.
"""
from typing import Any, Optional

# CARLA sensor attribute names (version-dependent; adjust for 0.9.14)
CAMERA_BLUR_ATTR = "motion_blur_intensity"
LIDAR_DROPOUT_ATTR = "dropoff_general_rate"
# GPS bias is typically applied in simulation layer as position offset, not sensor attr


def apply_camera_blur(camera: Any, intensity: float) -> None:
    """intensity in [0, 1]."""
    if camera is None:
        return
    try:
        camera.set_attribute(CAMERA_BLUR_ATTR, str(max(0, min(1, intensity))))
    except Exception:
        pass


def apply_lidar_dropout(lidar: Any, rate: float) -> None:
    """rate in [0, 1]: dropout fraction."""
    if lidar is None:
        return
    try:
        lidar.set_attribute(LIDAR_DROPOUT_ATTR, str(max(0, min(1, rate))))
    except Exception:
        pass


def apply_gps_bias(gps_sensor_or_actor: Any, bias_meters: float) -> None:
    """
    GPS bias: inject offset in simulation. If no dedicated GPS sensor,
    apply transform/position offset to reported location in your AD stack.
    """
    if gps_sensor_or_actor is None or bias_meters == 0:
        return
    # Store bias for use in position reporting: e.g. report position + (bias_x, bias_y, 0)
    try:
        if hasattr(gps_sensor_or_actor, "set_attribute"):
            gps_sensor_or_actor.set_attribute("bias_x", str(bias_meters))
    except Exception:
        pass


def apply_sensor_disturbance(
    dsl_sensor_disturbance: dict,
    camera: Optional[Any] = None,
    lidar: Optional[Any] = None,
    gps: Optional[Any] = None,
) -> None:
    """
    Apply full sensor_disturbance from DSL. Plugin entry point.
    """
    if not dsl_sensor_disturbance:
        return
    apply_camera_blur(camera, dsl_sensor_disturbance.get("camera_blur", 0))
    apply_lidar_dropout(lidar, dsl_sensor_disturbance.get("lidar_dropout", 0))
    apply_gps_bias(gps, dsl_sensor_disturbance.get("gps_bias", 0))
