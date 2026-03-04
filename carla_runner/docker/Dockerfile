# CARLA + ScenarioRunner worker. Build from repo root or from carla_runner/docker with context.
# Base: use official CARLA image when available; here we use a minimal runner that calls CARLA client.
FROM python:3.11-slim

WORKDIR /app

# Install minimal deps; in production replace with CARLA 0.9.14 + ScenarioRunner base image
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx \
    && rm -rf /var/lib/apt/lists/*

# Copy scenario_builder output and runner code so worker can execute generated scenarios
COPY carla_runner /app/carla_runner
COPY scenario_builder/generated_scenarios /app/generated_scenarios

ENV PYTHONPATH=/app
ENV CARLA_PORT=2000
ENV GPU_DEVICE=0

# When CARLA server is running in another container, use scenario_runner.py entrypoint
# CMD ["python", "-m", "carla_runner.runner", ...]
CMD ["python", "-c", "print('CARLA worker ready; set SCENARIO_RUNNER_SCRIPT and run scenarios')"]
