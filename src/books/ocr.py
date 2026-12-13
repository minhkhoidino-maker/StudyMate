"""Reading pictures: OCR, shapes, a give-up rule, AI only when needed (A03, v2 WP19, D11, D12).

Engines (small offline ML models, not LLMs, D11): PaddleOCR finds the text lines, VietOCR reads
each line (Vietnamese diacritics and handwriting), RapidOCR when PaddleOCR or VietOCR is not
installed. OpenCV finds boxes and lines for diagrams and tables. All of them are optional
(`requirements-ocr.txt`) and loaded the first time a picture is read; without them the picture
goes to the AI fallback. The pure functions below decide the reading order, table rows,
"A → B" diagram lines, the image type, the give-up rule and the confidence.
Spec: docs/v2/04 Algorithms/A03 OCR and image understanding.md.
"""

import hashlib
import io
import re
import threading
from statistics import mean

T_MEAN = 0.80  # mean line confidence needed (spec: 80 of 100)
T_WORD, T_LOW_SHARE = 0.60, 0.20  # at most 20 % of lines under 0.60
T_DICT = 0.85  # share of real words
T_LINKED = 0.7  # share of arrows tied to two boxes
T_TEXT_AREA = 0.10  # below this the picture is mostly drawing
NEAR = 18  # pixels: an arrow end touches a box
MAX_SIDE = 2000  # larger pictures are scaled down first
_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_VOWELS = set("aeiouyàáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")

# A line: (text, confidence 0–1, (x0, y0, x1, y1)); a box: (x0, y0, x1, y1);
# a segment: (x0, y0, x1, y1, head) with head 0 = no arrow head, 1 = at (x0, y0), 2 = at (x1, y1)
Line = tuple[str, float, tuple[float, float, float, float]]
Box = tuple[float, float, float, float]
Segment = tuple[float, float, float, float, int]


# --- Pure parts --------------------------------------------------------------------------------


def _centre(box: Box) -> tuple[float, float]:
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def rows(lines: list[Line]) -> list[list[Line]]:
    """Lines grouped into rows (their centres within half a line height), top to bottom, each
    row left to right (A03 step 5)."""
    if not lines:
        return []
    height = sorted(b[3] - b[1] for _, _, b in lines)[len(lines) // 2] or 1
    found: list[list[Line]] = []
    for line in sorted(lines, key=lambda one: _centre(one[2])[1]):
        y = _centre(line[2])[1]
        if found and abs(_centre(found[-1][0][2])[1] - y) <= height / 2:
            found[-1].append(line)
        else:
            found.append([line])
    return [sorted(row, key=lambda one: one[2][0]) for row in found]


def reading_order(lines: list[Line]) -> str:
    """The text in reading order: rows top to bottom, words left to right."""
    return "\n".join(" ".join(one[0] for one in row) for row in rows(lines))


def table_markdown(lines: list[Line]) -> list[str]:
    """A table as Markdown rows, one row of cells per text row."""
    return ["| " + " | ".join(one[0] for one in row) + " |" for row in rows(lines)]


def real_word_share(text: str) -> float:
    """Share of the words that look like real words or numbers (a stand-in for the VI/EN word
    lists: letters with a vowel, or a number, not too long)."""
    words = _WORD.findall(text.lower())
    if not words:
        return 0.0
    good = sum(
        1
        for w in words
        if w.isdigit()
        or (w.isalpha() and (len(w) == 1 or (len(w) <= 20 and any(ch in _VOWELS for ch in w))))
    )
    return good / len(words)


def _inside(point: tuple[float, float], box: Box, pad: float = 0) -> bool:
    return box[0] - pad <= point[0] <= box[2] + pad and box[1] - pad <= point[1] <= box[3] + pad


def diagram(
    lines: list[Line], boxes: list[Box], segments: list[Segment]
) -> tuple[list[str], float]:
    """ "A → B" lines from the text inside boxes and the arrows between them, and the share of
    arrows that could be tied to two boxes (A03 steps 4–5)."""
    names = []
    for box in boxes:
        inside = [one for one in lines if _inside(_centre(one[2]), box)]
        names.append(reading_order(inside).replace("\n", " ").strip())
    found, linked, arrows = [], 0, 0
    ends_of = [
        [
            next((n for n, box in enumerate(boxes) if _inside(p, box, NEAR)), None)
            for p in ((s[0], s[1]), (s[2], s[3]))
        ]
        for s in segments
    ]
    joined = [s for s, e in zip(segments, ends_of, strict=True) if None not in e and e[0] != e[1]]
    for (x0, y0, x1, y1, head), ends in zip(segments, ends_of, strict=True):
        if ends[0] is not None and ends[0] == ends[1]:
            continue  # a box's own border, not an arrow
        if None in ends and any(_on(x0, y0, j) and _on(x1, y1, j) for j in joined):
            continue  # a piece of an arrow already found
        arrows += 1
        if None in ends:
            continue
        linked += 1
        a, b = (ends[1], ends[0]) if head == 1 else (ends[0], ends[1])
        if names[a] and names[b]:
            found.append(f"{names[a]} → {names[b]}" if head else f"{names[a]} — {names[b]}")
    share = linked / arrows if arrows else 1.0
    return _unique_links(found), share


def _on(x: float, y: float, seg: Segment, tol: float = 6) -> bool:
    """Is the point on the segment (within `tol` pixels)?"""
    x0, y0, x1, y1, _ = seg
    dx, dy = x1 - x0, y1 - y0
    length = (dx * dx + dy * dy) ** 0.5 or 1
    t = ((x - x0) * dx + (y - y0) * dy) / (length * length)
    if not -0.05 <= t <= 1.05:
        return False
    return abs(dy * (x - x0) - dx * (y - y0)) / length <= tol


def _unique_links(found: list[str]) -> list[str]:
    """One line per pair of boxes; a direction found by any segment wins over none."""
    kept: dict[frozenset, str] = {}
    for link in found:
        a, _, b = link.partition(" → ") if " → " in link else link.partition(" — ")
        key = frozenset((a, b))
        if key not in kept or (" → " in link and " — " in kept[key]):
            kept[key] = link
    return list(kept.values())


def grid_share(boxes: list[Box], gap: float = 8) -> float:
    """Share of boxes that touch another one: table cells touch, diagram boxes stand apart."""
    if len(boxes) < 2:
        return 0.0

    def touch(a: Box, b: Box) -> bool:
        side = abs(a[2] - b[0]) < gap or abs(b[2] - a[0]) < gap
        side = side and a[1] < b[3] and b[1] < a[3]
        stack = abs(a[3] - b[1]) < gap or abs(b[3] - a[1]) < gap
        return side or (stack and a[0] < b[2] and b[0] < a[2])

    return sum(any(touch(a, b) for b in boxes if b is not a) for a in boxes) / len(boxes)


def image_type(
    text_share: float, boxes: int, long_lines: int, colours: float, grid: float = 0.0
) -> str:
    """A cheap guess from measurements (A03 step 2): empty, photo, chart, table, diagram,
    printed. `grid` = share of boxes touching another (table cells)."""
    if text_share == 0 and boxes == 0 and long_lines == 0:
        return "photo" if colours > 0.3 else "empty"
    if (boxes >= 2 and grid >= 0.6) or (long_lines >= 6 and boxes <= 1):
        return "table"
    if boxes >= 2:
        return "diagram"
    if colours > 0.3 and text_share < T_TEXT_AREA:
        return "chart" if long_lines >= 2 else "photo"
    return "printed"


def give_up(lines: list[Line], text_share: float, kind: str, linked_share: float) -> list[str]:
    """Why OCR hands the picture to AI; empty = OCR's reading is kept (A03 step 6, A11)."""
    reasons = []
    if kind in ("chart", "photo") or (kind == "diagram" and linked_share < T_LINKED):
        reasons.append(f"type:{kind}")
    if not lines:
        return [*reasons, "no_text"] if kind != "empty" else reasons
    scores = [one[1] for one in lines]
    if mean(scores) < T_MEAN:
        reasons.append("low_confidence")
    if sum(s < T_WORD for s in scores) / len(scores) > T_LOW_SHARE:
        reasons.append("many_low_lines")
    if real_word_share(" ".join(one[0] for one in lines)) < T_DICT:
        reasons.append("few_real_words")
    if 0 < text_share < T_TEXT_AREA and kind not in ("printed", "table", "diagram"):
        reasons.append("mostly_drawing")  # a diagram's drawing is read by its own rule
    return reasons


def confidence(lines: list[Line], structure: float) -> float:
    """mean confidence × real-word share × structure score (A03 confidence)."""
    if not lines:
        return 0.0
    text = " ".join(one[0] for one in lines)
    return round(mean(one[1] for one in lines) * real_word_share(text) * structure, 3)


def same_numbers(a: str, b: str) -> bool:
    """AI may not change the numbers OCR read (A03 AI check)."""
    return sorted(_NUMBER.findall(a)) == sorted(_NUMBER.findall(b))


# --- Engines (optional, loaded once) -----------------------------------------------------------

_lock = threading.Lock()
_engines: dict[str, object] = {}
_tried = False


def _load() -> dict[str, object]:
    """PaddleOCR (detection), VietOCR (recognition), RapidOCR (both) — whatever is installed."""
    global _tried
    with _lock:
        if _tried:
            return _engines
        _tried = True
        try:
            from paddleocr import PaddleOCR

            _engines["paddle"] = PaddleOCR(
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                lang="vi",
                enable_mkldnn=False,  # Paddle 3.x on Windows CPU fails with oneDNN
            )
        except Exception:  # noqa: BLE001 - not installed or cannot start: the next engine
            pass
        try:
            from vietocr.tool.config import Cfg
            from vietocr.tool.predictor import Predictor

            cfg = Cfg.load_config_from_name("vgg_transformer")
            cfg["device"], cfg["predictor"]["beamsearch"] = "cpu", False
            _engines["viet"] = Predictor(cfg)
        except Exception:  # noqa: BLE001
            pass
        if "paddle" not in _engines:
            try:
                from rapidocr import RapidOCR

                _engines["rapid"] = RapidOCR()
            except Exception:  # noqa: BLE001
                pass
        return _engines


def use_engines(engines: dict[str, object]) -> None:
    """Use these engines instead of loading the installed ones (tests, benchmarks)."""
    global _tried
    with _lock:
        _engines.clear()
        _engines.update(engines)
        _tried = True


def available() -> list[str]:
    """Names of the engines this server can use."""
    return sorted(_load())


def _detect(image) -> list[Line]:
    """Text lines of a PIL image with the installed engines."""
    import numpy as np

    engines = _load()
    array = np.array(image)
    lines: list[Line] = []
    if "paddle" in engines:
        result = engines["paddle"].predict(array[:, :, ::-1])[0].json["res"]
        for text, score, box in zip(
            result["rec_texts"], result["rec_scores"], result["rec_boxes"], strict=False
        ):
            lines.append((text, float(score), tuple(float(v) for v in box)))
    elif "rapid" in engines:
        result = engines["rapid"](array)
        for text, score, poly in zip(
            result.txts or (), result.scores or (), result.boxes if result.boxes is not None
            else (), strict=False,
        ):  # fmt: skip
            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            lines.append((text, float(score), (min(xs), min(ys), max(xs), max(ys))))
    if "viet" in engines and lines:
        reader = engines["viet"]
        better = []
        for text, score, box in lines:
            crop = image.crop((box[0] - 4, box[1] - 4, box[2] + 4, box[3] + 4))
            read, prob = reader.predict(crop, return_prob=True)
            better.append((read, float(prob), box) if read.strip() else (text, score, box))
        lines = better
    return lines


def _shapes(image) -> tuple[list[Box], list[Segment], int, float]:
    """Boxes, line segments (with arrow heads), long lines and colour variety, with OpenCV;
    nothing when OpenCV is not installed."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return [], [], 0, 0.0
    rgb = np.array(image)
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    _, binary = cv2.threshold(grey, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    area = grey.shape[0] * grey.shape[1]
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    boxes: list[Box] = []
    for contour in contours:
        poly = cv2.approxPolyDP(contour, 0.02 * cv2.arcLength(contour, True), True)
        x, y, w, h = cv2.boundingRect(poly)
        if len(poly) == 4 and 0.005 * area < w * h < 0.5 * area:
            boxes.append((float(x), float(y), float(x + w), float(y + h)))
    boxes = _distinct(boxes)
    found = cv2.HoughLinesP(binary, 1, np.pi / 180, 80, minLineLength=40, maxLineGap=6)
    segments: list[Segment] = []
    long_lines = 0
    for x0, y0, x1, y1 in found[:, 0] if found is not None else []:
        long_lines += max(abs(x1 - x0), abs(y1 - y0)) > 0.3 * min(grey.shape)
        heads = [_ink(binary, x0, y0, 12), _ink(binary, x1, y1, 12)]
        head = 0 if abs(heads[0] - heads[1]) < 0.08 else (1 if heads[0] > heads[1] else 2)
        segments.append((float(x0), float(y0), float(x1), float(y1), head))
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    colours = float((hsv[:, :, 1] > 60).mean())
    return boxes, segments, long_lines, colours


def _distinct(boxes: list[Box]) -> list[Box]:
    kept: list[Box] = []
    for box in sorted(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True):
        if not any(abs(box[0] - k[0]) < 8 and abs(box[1] - k[1]) < 8 for k in kept):
            kept.append(box)
    return kept


def _ink(binary, x: float, y: float, r: int = 7) -> float:
    """Share of dark pixels around a line end: an arrow head has more."""
    h, w = binary.shape
    x0, x1 = max(0, int(x) - r), min(w, int(x) + r)
    y0, y1 = max(0, int(y) - r), min(h, int(y) + r)
    window = binary[y0:y1, x0:x1]
    return float((window > 0).mean()) if window.size else 0.0


def read(data: bytes) -> dict:
    """Read one picture with the local engines (A03 steps 1–6). Returns text, diagram lines,
    type, confidence, the give-up reasons and the engines used; no AI here."""
    from PIL import Image, ImageOps

    image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    if max(image.size) > MAX_SIDE:
        image.thumbnail((MAX_SIDE, MAX_SIDE))
    elif max(image.size) < 600:  # small pictures read better enlarged
        scale = 600 / max(image.size)
        image = image.resize((int(image.width * scale), int(image.height * scale)))
    engines = _load()
    lines = _detect(image) if engines else []
    boxes, segments, long_lines, colours = _shapes(image)
    area = image.width * image.height
    text_share = sum((b[2] - b[0]) * (b[3] - b[1]) for _, _, b in lines) / area if area else 0
    kind = image_type(text_share, len(boxes), long_lines, colours, grid_share(boxes))
    if kind == "diagram":  # an arrow head read as a letter outside every box is not text
        lines = [
            one for one in lines
            if len(one[0].strip()) > 1 or any(_inside(_centre(one[2]), box) for box in boxes)
        ]  # fmt: skip
    diagram_lines, linked = diagram(lines, boxes, segments) if kind == "diagram" else ([], 1.0)
    text = "\n".join(table_markdown(lines)) if kind == "table" else reading_order(lines)
    reasons = give_up(lines, text_share, kind, linked) if engines else ["no_engine"]
    return {
        "text": text,
        "diagram_lines": diagram_lines,
        "image_type": kind,
        "confidence": confidence(lines, linked if kind == "diagram" else 1.0),
        "reasons": reasons,
        "engines": sorted(engines),
    }


# --- The database: image assets ----------------------------------------------------------------

READ_EVERY_MIN = 2  # lazy job: image assets not read yet
READ_PER_RUN = 3


def _file(db, asset):
    from src.books.files import MIME_TYPES
    from src.models.tables import StoredFileRow

    file_id = (asset.content or {}).get("file_id")
    row = db.get(StoredFileRow, file_id) if file_id else None
    if row is None or row.file_type not in MIME_TYPES:
        return None, None
    from pathlib import Path

    path = Path(row.storage_path)
    return (path.read_bytes(), MIME_TYPES[row.file_type]) if path.exists() else (None, None)


def _ask_ai(db, user, data: bytes, mime: str, kind: str, found: dict):
    """The referee asks AI only when OCR is unsure or gave up; AI wins only with more real words
    and, when OCR could read, the same numbers (A03 AI check, A17)."""
    from src.ai.llm import LLMClient, load_prompt
    from src.models.schemas import OcrResult
    from src.referee import review

    prompt = "read_diagram" if kind in ("diagram", "chart") else "read_handwriting"

    def ask(client: LLMClient) -> str:
        return client.read_image(load_prompt(prompt), data, mime, OcrResult).text

    gave_up = bool(found["reasons"])
    return review(
        db,
        user,
        "A03",
        {"image": hashlib.sha256(data).hexdigest(), "kind": kind},
        found["text"],
        0.0 if gave_up else found["confidence"],
        ask,
        hard_checks=None if gave_up else (lambda text: same_numbers(found["text"], text)),
        metric=lambda text: real_word_share(text) if text and text.strip() else 0.0,
        same=lambda a, b: " ".join(a.split()) == " ".join(b.split()),
        tier="cheap",
    )


_reading: set[int] = set()  # picture assets being read right now in this server
_reading_lock = threading.Lock()


def _read(content: dict | None) -> bool:
    return bool((content or {}).get("read_by") or (content or {}).get("unreadable"))


def read_asset(db, user, asset_id: int, only_new: bool = False):
    """Read an image asset now: OCR first, AI only when needed; the result is saved as a new
    version of the asset (A03). Commits. `only_new` (the upload's read and the lazy job): skip
    a picture that is already read or being read, so the two never save the same version."""
    from src.books.assets import get_asset_for

    asset = get_asset_for(db, user, asset_id, "edit")
    if asset.format != "image":
        from src.core.errors import AppError

        raise AppError("VALIDATION_ERROR", "Only picture assets are read", 422)
    if only_new and _read(asset.content):
        return asset
    with _reading_lock:
        if only_new and asset_id in _reading:
            return asset
        _reading.add(asset_id)
    try:
        return _read_and_save(db, user, asset, only_new)
    finally:
        with _reading_lock:
            _reading.discard(asset_id)


def _read_and_save(db, user, asset, only_new: bool):
    """The slow part of `read_asset`: read the picture, then save the reading onto the asset as
    it is now (someone may have saved a version meanwhile; then try once more)."""
    from sqlalchemy.exc import IntegrityError

    from src.books.assets import update_asset
    from src.models.schemas import AssetUpdate, ChangedBy, ImageContent

    data, mime = _file(db, asset)
    if data is None:
        reading = {"read_by": None, "unreadable": True}
    else:
        found = read(data)
        decision = _ask_ai(db, user, data, mime, found["image_type"], found)
        text = decision.result or ""
        by_ai = decision.used_ai
        reading = {
            "ocr_text": text[:100_000],
            "diagram_lines": [] if by_ai else found["diagram_lines"][:500],
            "image_type": found["image_type"],
            "read_by": "ai" if by_ai else "ocr",
            "read_confidence": found["confidence"],
            "unreadable": not text.strip() and bool(found["reasons"]),
        }
    for attempt in (1, 2):
        db.refresh(asset)  # the row as it is now, not as it was before the slow read
        if only_new and _read(asset.content):
            return asset  # another reader finished first
        content = ImageContent.model_validate({**(asset.content or {}), **reading})
        try:
            return update_asset(
                db, user, asset.id, AssetUpdate(content=content),
                changed_by=ChangedBy.algorithm, live_save=True,
            )  # fmt: skip
        except IntegrityError:  # the same version number was saved by someone else
            db.rollback()
            if attempt == 2:
                raise
    return asset


def _register_job() -> None:
    from datetime import datetime, timedelta

    from sqlalchemy import select

    from src.core import jobs
    from src.models.tables import AssetRow

    @jobs.register("a03_read_images", every=timedelta(minutes=READ_EVERY_MIN))
    def read_new_images(db, user, now: datetime) -> None:
        """Pictures added to Books are read a few at a time, so an upload never waits for OCR."""
        rows = db.scalars(
            select(AssetRow).where(
                AssetRow.user_id == user.id,
                AssetRow.format == "image",
                AssetRow.deleted_at.is_(None),
            )
        ).all()
        waiting = [
            r for r in rows
            if not (r.content or {}).get("read_by") and not (r.content or {}).get("unreadable")
            and (r.content or {}).get("file_id")
        ][:READ_PER_RUN]  # fmt: skip
        for row in waiting:
            read_asset(db, user, row.id, only_new=True)


_register_job()
