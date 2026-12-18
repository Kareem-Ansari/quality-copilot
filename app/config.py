"""Settings in one place. Each can be overridden with an environment variable."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
INDEX_DIR = ROOT / "index"
DB_PATH = os.getenv("COPILOT_DB", str(ROOT / "plant.db"))

# Any OpenAI-compatible server: llama.cpp's llama-server while building, vLLM for bigger runs
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8080/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5-3b-instruct")
LLM_API_KEY = os.getenv("LLM_API_KEY", "not-needed")

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")

# The defect log ends on 14 Dec 2026, so "today" is fixed to the day after.
# A fixed date keeps questions like "yesterday" reproducible in the evaluation.
TODAY = os.getenv("COPILOT_TODAY", "2026-12-15")

DEFECT_TYPES = ["crazing", "inclusion", "patches", "pitted surface", "rolled-in scale", "scratches"]
LINES = ["L1", "L2", "L3"]
SEVERITIES = ["minor", "major", "critical"]
