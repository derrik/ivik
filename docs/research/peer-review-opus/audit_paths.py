"""Locations shared by the review's scripts. Nothing here or in them writes to an existing project file."""
import os, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "out"
WORK = Path(os.environ.get("PEER_REVIEW_WORK", Path(tempfile.gettempdir()) / "ivik-peer-review"))
WORK.mkdir(parents=True, exist_ok=True)
