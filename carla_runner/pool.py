"""
CARLA Runner Pool: manage port list, GPU assignment, acquire/release.
One container = one CARLA instance; Orchestrator assigns port and optional GPU.
"""
import os
import threading
from typing import Optional

# Default: ports 2000, 2002, 2004, ... (CARLA uses port and port+1 for traffic manager)
DEFAULT_PORTS = [2000 + i * 2 for i in range(8)]
DEFAULT_GPU_DEVICES = ["0", "1"]  # CUDA_VISIBLE_DEVICES


class RunnerSlot:
    def __init__(self, port: int, gpu: Optional[str] = None):
        self.port = port
        self.gpu = gpu
        self.busy = False
        self.run_id: Optional[int] = None


class RunnerPool:
    def __init__(
        self,
        ports: Optional[list[int]] = None,
        gpu_devices: Optional[list[str]] = None,
    ):
        ports = ports or [int(p) for p in os.getenv("CARLA_PORTS", "").split(",") if p.strip()] or DEFAULT_PORTS
        gpu_devices = gpu_devices or os.getenv("CARLA_GPU_DEVICES", "").split(",") or DEFAULT_GPU_DEVICES
        gpu_devices = [g.strip() for g in gpu_devices if g.strip()]
        self._slots = [RunnerSlot(port, gpu_devices[i % len(gpu_devices)] if gpu_devices else None) for i, port in enumerate(ports)]
        self._lock = threading.Lock()

    def acquire(self, run_id: Optional[int] = None) -> Optional[tuple[int, Optional[str]]]:
        """Acquire a free slot. Returns (port, gpu_device) or None."""
        with self._lock:
            for slot in self._slots:
                if not slot.busy:
                    slot.busy = True
                    slot.run_id = run_id
                    return (slot.port, slot.gpu)
        return None

    def release(self, port: int) -> None:
        with self._lock:
            for slot in self._slots:
                if slot.port == port:
                    slot.busy = False
                    slot.run_id = None
                    return

    def release_by_run_id(self, run_id: int) -> None:
        with self._lock:
            for slot in self._slots:
                if slot.run_id == run_id:
                    slot.busy = False
                    slot.run_id = None
                    return

    def status(self) -> list[dict]:
        with self._lock:
            return [
                {"port": s.port, "gpu": s.gpu, "busy": s.busy, "run_id": s.run_id}
                for s in self._slots
            ]


# Singleton for orchestrator to use
_default_pool: Optional[RunnerPool] = None


def get_pool() -> RunnerPool:
    global _default_pool
    if _default_pool is None:
        _default_pool = RunnerPool()
    return _default_pool
