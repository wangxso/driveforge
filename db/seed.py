"""
Optional seed data for development.
"""
from db.database import SessionLocal, init_db
from db.models import SceneModel

def seed_sample_scene():
    init_db()
    db = SessionLocal()
    try:
        if db.query(SceneModel).count() == 0:
            scene = SceneModel(
                natural_text="雨天十字路口，左侧车辆突然右转",
                dsl_json={
                    "map": "Town05",
                    "junction": True,
                    "weather": {"rain": 0.8},
                    "ego": {"speed": 40},
                    "actors": [
                        {
                            "type": "vehicle",
                            "relative_position": "left",
                            "behavior": "sudden_right_turn",
                            "trigger_distance": 15,
                        }
                    ],
                    "risk_category": "cut_in_conflict",
                },
                prompt_version="v1",
            )
            db.add(scene)
            db.commit()
            print("Seeded sample scene.")
    finally:
        db.close()


if __name__ == "__main__":
    seed_sample_scene()
