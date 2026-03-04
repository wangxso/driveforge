FROM python:3.11-slim

WORKDIR /app

# Install system deps for psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy whole repo so we can import db, scene_parser, scenario_builder, carla_runner, risk_engine
COPY . /app/
RUN pip install --no-cache-dir -r orchestrator/requirements.txt
RUN pip install --no-cache-dir -r db/requirements.txt

# Optional: install submodules if they have requirements
RUN if [ -f scene_parser/requirements.txt ]; then pip install -r scene_parser/requirements.txt; fi
RUN if [ -f scenario_builder/requirements.txt ]; then pip install -r scenario_builder/requirements.txt; fi
RUN if [ -f carla_runner/requirements.txt ]; then pip install -r carla_runner/requirements.txt; fi
RUN if [ -f risk_engine/requirements.txt ]; then pip install -r risk_engine/requirements.txt; fi

ENV PYTHONPATH=/app
EXPOSE 8000
CMD ["uvicorn", "orchestrator.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
