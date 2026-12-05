"""App package for backend/mcp, leaving the official top-level mcp package intact."""

from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[1] / "mcp")]
