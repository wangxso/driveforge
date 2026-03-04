#!/usr/bin/env bash
# Run orchestrator from repo root so db, scene_parser, scenario_builder, etc. are on path.
set -e
cd "$(dirname "$0")"
export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$(pwd)"
export CARLA_MODE=real
export CARLA_HOST=10.2.8.20
export CARLA_PORT=2000
export APOLLO_DREAMVIEW_HOST=10.1.6.202  # 远程 Apollo IP
export APOLLO_DREAMVIEW_PORT=8888
export APOLLO_CYBER_MASTER_IP=10.1.6.202
exec python -m uvicorn orchestrator.app.main:app --host 0.0.0.0 --port 8001 "$@"
