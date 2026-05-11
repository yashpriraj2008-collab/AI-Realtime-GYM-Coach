from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def project_root() -> Path:
    """Return repo root directory.

    Assumes this file lives at: services/config/paths.py
    """
    return Path(__file__).resolve().parents[2]


def model_path(model_filename: str) -> Path:
    """Resolve a model asset path inside the repo's ./ml_models directory."""
    p = project_root() / "ml_models" / model_filename
    logger.debug("Resolved model path: %s", p)
    return p


def validate_model_file(path: Path, *, min_size_bytes: int = 1) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Model file not found: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"Model path is not a file: {path}")
    size = path.stat().st_size
    if size < min_size_bytes:
        raise ValueError(f"Model file is empty or corrupted: {path} (size={size} bytes)")

