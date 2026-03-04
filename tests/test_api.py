"""Tests for FastAPI endpoints: scenes and runs CRUD.

Uses SQLite in-memory database to avoid PostgreSQL dependency.
"""
import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import sessionmaker

from db.models import Base
from db.database import get_db
from orchestrator.app.main import app

_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_TestSession = sessionmaker(autocommit=False, autoflush=False, bind=_engine)


def _override_get_db():
    db = _TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_get_db


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=_engine)
    yield
    Base.metadata.drop_all(bind=_engine)


@pytest.fixture
def client():
    return TestClient(app)


# ═══════════════════════ Scenes API ═══════════════════════

class TestScenesAPI:
    def test_list_scenes_empty(self, client):
        resp = client.get("/api/scenes/")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_create_scene(self, client):
        body = {
            "natural_text": "rainy intersection",
            "dsl_json": {"map": "Town01", "ego": {"speed": 30}, "actors": [{"type": "vehicle"}]},
        }
        resp = client.post("/api/scenes/", json=body)
        assert resp.status_code == 200
        data = resp.json()
        assert data["natural_text"] == "rainy intersection"
        assert data["id"] > 0

    def test_get_scene(self, client):
        body = {
            "natural_text": "test scene",
            "dsl_json": {"ego": {}, "actors": []},
        }
        create_resp = client.post("/api/scenes/", json=body)
        scene_id = create_resp.json()["id"]

        resp = client.get(f"/api/scenes/{scene_id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == scene_id

    def test_get_scene_not_found(self, client):
        resp = client.get("/api/scenes/9999")
        assert resp.status_code == 404

    def test_update_scene_category(self, client):
        body = {
            "natural_text": "test",
            "dsl_json": {"ego": {}, "actors": []},
        }
        scene_id = client.post("/api/scenes/", json=body).json()["id"]

        resp = client.patch(f"/api/scenes/{scene_id}", json={"category": "highway"})
        assert resp.status_code == 200
        assert resp.json()["category"] == "highway"

    def test_delete_scene(self, client):
        body = {
            "natural_text": "to delete",
            "dsl_json": {"ego": {}, "actors": []},
        }
        scene_id = client.post("/api/scenes/", json=body).json()["id"]

        resp = client.delete(f"/api/scenes/{scene_id}")
        assert resp.status_code == 200

        resp = client.get(f"/api/scenes/{scene_id}")
        assert resp.status_code == 404

    def test_list_categories(self, client):
        for cat in ["highway", "intersection", "highway"]:
            client.post("/api/scenes/", json={
                "natural_text": f"scene in {cat}",
                "dsl_json": {"ego": {}, "actors": []},
                "category": cat,
            })
        resp = client.get("/api/scenes/categories/list")
        assert resp.status_code == 200
        cats = resp.json()
        assert "highway" in cats
        assert "intersection" in cats

    def test_filter_by_category(self, client):
        for cat in ["urban", "rural"]:
            client.post("/api/scenes/", json={
                "natural_text": f"in {cat}",
                "dsl_json": {"ego": {}, "actors": []},
                "category": cat,
            })
        resp = client.get("/api/scenes/", params={"category": "urban"})
        assert resp.status_code == 200
        scenes = resp.json()
        assert all(s["category"] == "urban" for s in scenes)

    def test_export_import_scene(self, client):
        body = {
            "natural_text": "exportable",
            "dsl_json": {"map": "Town05", "ego": {"speed": 50}, "actors": [{"type": "vehicle"}]},
        }
        scene_id = client.post("/api/scenes/", json=body).json()["id"]

        export_resp = client.get(f"/api/scenes/{scene_id}/export")
        assert export_resp.status_code == 200
        export_data = export_resp.json()
        assert "scene" in export_data

        import_resp = client.post("/api/scenes/import", json=export_data)
        assert import_resp.status_code == 200
        assert import_resp.json()["imported"] >= 1


# ═══════════════════════ Runs API ═══════════════════════

class TestRunsAPI:
    def _create_scene(self, client):
        resp = client.post("/api/scenes/", json={
            "natural_text": "run test",
            "dsl_json": {"ego": {}, "actors": []},
        })
        return resp.json()["id"]

    def test_list_runs_empty(self, client):
        resp = client.get("/api/runs/")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_create_run(self, client):
        scene_id = self._create_scene(client)
        resp = client.post("/api/runs/", json={
            "scene_id": scene_id,
            "generated_scenario_path": "/tmp/test.osc",
        })
        assert resp.status_code == 200
        assert resp.json()["scene_id"] == scene_id
        assert resp.json()["status"] == "pending"

    def test_get_run(self, client):
        scene_id = self._create_scene(client)
        run_id = client.post("/api/runs/", json={
            "scene_id": scene_id,
            "generated_scenario_path": "/tmp/test.osc",
        }).json()["id"]

        resp = client.get(f"/api/runs/{run_id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == run_id

    def test_get_run_not_found(self, client):
        resp = client.get("/api/runs/9999")
        assert resp.status_code == 404

    def test_update_run(self, client):
        scene_id = self._create_scene(client)
        run_id = client.post("/api/runs/", json={
            "scene_id": scene_id,
            "generated_scenario_path": "/tmp/test.osc",
        }).json()["id"]

        resp = client.patch(f"/api/runs/{run_id}", json={
            "status": "success",
            "risk_score": 85.5,
            "collision": False,
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "success"
        assert resp.json()["risk_score"] == 85.5

    def test_delete_run(self, client):
        scene_id = self._create_scene(client)
        run_id = client.post("/api/runs/", json={
            "scene_id": scene_id,
            "generated_scenario_path": "/tmp/test.osc",
        }).json()["id"]

        resp = client.delete(f"/api/runs/{run_id}")
        assert resp.status_code == 200

        resp = client.get(f"/api/runs/{run_id}")
        assert resp.status_code == 404

    def test_filter_runs_by_scene_id(self, client):
        s1 = self._create_scene(client)
        s2 = self._create_scene(client)
        client.post("/api/runs/", json={"scene_id": s1, "generated_scenario_path": "/tmp/a.osc"})
        client.post("/api/runs/", json={"scene_id": s2, "generated_scenario_path": "/tmp/b.osc"})

        resp = client.get("/api/runs/", params={"scene_id": s1})
        runs = resp.json()
        assert all(r["scene_id"] == s1 for r in runs)
