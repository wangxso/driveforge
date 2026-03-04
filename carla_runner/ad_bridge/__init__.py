"""
Autonomous Driving System Bridge for CARLA.

Supports:
- Apollo (Baidu)
- Autoware (Open Source)
- Custom AD systems via plugin interface
"""
from .base import ADSystemBridge, ADSystemConfig
from .apollo_bridge import ApolloBridge
from .autoware_bridge import AutowareBridge
from .manual_bridge import ManualBridge

__all__ = [
    "ADSystemBridge",
    "ADSystemConfig",
    "ApolloBridge",
    "AutowareBridge",
    "ManualBridge",
    "get_ad_bridge",
]


def get_ad_bridge(ad_system: str, config: dict = None) -> ADSystemBridge:
    """
    Factory function to get AD system bridge.
    
    Args:
        ad_system: "apollo", "autoware", "manual", or custom
        config: System-specific configuration
    
    Returns:
        ADSystemBridge instance
    """
    bridges = {
        "apollo": ApolloBridge,
        "autoware": AutowareBridge,
        "manual": ManualBridge,
        "autopilot": ManualBridge,  # CARLA built-in autopilot
    }
    
    bridge_class = bridges.get(ad_system.lower(), ManualBridge)
    return bridge_class(config or {})
