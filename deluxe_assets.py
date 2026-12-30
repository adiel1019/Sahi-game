"""Deluxe game sprites. Kept as compact, versioned WebP assets in the repo."""
from pathlib import Path
import base64

_ROOT = Path(__file__).resolve().parent / "art" / "deluxe"
DELUXE_ASSETS = {
    "/assets/deluxe-atlas.webp": ("image/webp", base64.b64encode((_ROOT / "deluxe-atlas.webp").read_bytes()).decode("ascii")),
    "/assets/deluxe-hero.webp": ("image/webp", base64.b64encode((_ROOT / "hero.webp").read_bytes()).decode("ascii")),
    "/assets/deluxe-crest.webp": ("image/webp", base64.b64encode((_ROOT / "crest.webp").read_bytes()).decode("ascii")),
}
