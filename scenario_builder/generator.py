"""
Scenario Builder: DSL (dict) → OpenSCENARIO 2.0 (.osc) file.

Supports two generation modes:
1. "simple" (default) - Use Jinja2 templates for basic OSC2 generation
2. "minitsc" - Use scenario type selector + same Jinja2 template (no external dependency)
"""
import logging
import os
from datetime import datetime
from pathlib import Path
import re

import json
from jinja2 import Environment, FileSystemLoader, select_autoescape

logger = logging.getLogger("driveforge.generator")

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
GENERATED_DIR = Path(__file__).resolve().parent / "generated_scenarios"
GENERATED_DIR.mkdir(parents=True, exist_ok=True)

# Generation mode: "simple" (Jinja2) or "minitsc" (scenario type selector, self-contained)
# Can be overridden via environment variable
GENERATION_MODE = os.getenv("DRIVEFORGE_SCENARIO_MODE", "simple")


def _tojson(obj):
    return json.dumps(obj, ensure_ascii=False)


_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(),
)
_env.filters["tojson"] = _tojson


def _safe_filename(name: str) -> str:
    return re.sub(r"[^\w\-]", "_", name)[:80]


def _generate_simple(dsl: dict, scene_id: int | None, suffix: str) -> str | None:
    """Generate OSC2 using simple Jinja2 template."""
    try:
        template = _env.get_template("scenario.osc.j2")
        logger.debug("  Using template: scenario.osc.j2")
    except Exception as e:
        logger.error(f"  OSC2 template not found: {e}")
        return None

    try:
        content = template.render(dsl=dsl)
        logger.debug(f"  Template rendered successfully, {len(content)} chars")
    except Exception as e:
        logger.error(f"  Template render failed: {e}")
        return None

    risk = dsl.get("risk_category", "scenario")
    safe = _safe_filename(risk)
    ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    scene_part = f"_scene{scene_id}" if scene_id is not None else ""
    filename = f"{safe}{scene_part}{suffix}_{ts}.osc"
    out_path = GENERATED_DIR / filename
    out_path.write_text(content, encoding="utf-8")

    logger.info(f"Scenario file generated (simple OSC2): {out_path}")
    return str(out_path)


def _generate_minitsc(dsl: dict, scene_id: int | None, suffix: str) -> str | None:
    """Generate OSC2 using scenario type selector + same Jinja2 template (no external dependency)."""
    try:
        from scenario_builder.minitsc_adapter import generate_minitsc_scenario
        result = generate_minitsc_scenario(dsl, scene_id)
        if result:
            logger.info(f"Scenario file generated (rich type): {result}")
        return result
    except ImportError as e:
        logger.warning(f"Scenario selector not available: {e}, falling back to simple mode")
        return _generate_simple(dsl, scene_id, suffix)
    except Exception as e:
        logger.error(f"Rich scenario generation failed: {e}, falling back to simple mode")
        return _generate_simple(dsl, scene_id, suffix)


def generate_scenario_file(
    dsl: dict,
    scene_id: int | None = None,
    suffix: str = "",
    mode: str | None = None,
) -> str | None:
    """
    Generate OpenSCENARIO 2.0 file from DSL.

    Args:
        dsl: Scenario DSL dictionary
        scene_id: Optional scene ID for filename
        suffix: Optional filename suffix
        mode: "simple" (Jinja2) 或 "minitsc"（智能场景类型，自包含），None 则用环境变量或 "simple"

    Returns:
        Path to generated .osc file, or None on failure.
    """
    effective_mode = mode or GENERATION_MODE

    logger.debug(f"generate_scenario_file: scene_id={scene_id}, suffix={suffix}, mode={effective_mode}")
    logger.debug(f"  DSL: map={dsl.get('map')}, risk_category={dsl.get('risk_category')}, actors={len(dsl.get('actors', []))}")

    if effective_mode == "minitsc":
        return _generate_minitsc(dsl, scene_id, suffix)
    else:
        return _generate_simple(dsl, scene_id, suffix)


def list_generated() -> list[str]:
    """List generated scenario file paths (.osc and legacy .py)."""
    osc_files = list(GENERATED_DIR.glob("*.osc"))
    py_files = list(GENERATED_DIR.glob("*.py"))
    return [str(p) for p in sorted(osc_files + py_files, key=lambda p: p.stat().st_mtime, reverse=True)]
