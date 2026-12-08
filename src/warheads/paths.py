"""Where the game keeps its settings and generated files."""
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "wayland-warheads" / "settings.json"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "wayland-warheads"
