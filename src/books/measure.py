"""Asset measurement (A01, seam S4) — STUB until WP06.

`measure` has its final signature; WP06 replaces it with A01 (length → difficulty → complexity →
completion time, confidence) and the A10 blend. Until then it returns None, and the card shows
0 minutes left for unmeasured assets.
"""

from src.models.schemas import AssetMeasure
from src.models.tables import AssetRow


def measure(asset: AssetRow, text: str) -> AssetMeasure | None:
    """Measure one asset from its plain text (A01, S4). Stub: None until WP06."""
    return None
