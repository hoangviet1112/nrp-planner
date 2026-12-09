import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "backend"))
os.environ["NRP_WEBDATA"] = tempfile.mkdtemp(prefix="nrp-webdata-")
