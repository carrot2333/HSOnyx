"""Pluggable OCR engine supporting RapidOCR, EasyOCR, Tesseract, and Null fallback."""

from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np
from PIL import Image

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


@dataclass
class OCRResult:
    text: str
    confidence: float
    bbox: tuple[int, int, int, int] | None = None  # x1, y1, x2, y2


def preprocess_for_ocr(image: np.ndarray, upscale: float = 2.0, invert: bool = False) -> np.ndarray:
    """Prepare a small Hearthstone UI crop (card title, mana gem, HP) for OCR."""
    if image.size == 0:
        return image
    if cv2 is not None:
        if image.ndim == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        if upscale and upscale != 1.0:
            h, w = gray.shape[:2]
            gray = cv2.resize(gray, (max(1, int(w * upscale)), max(1, int(h * upscale))), interpolation=cv2.INTER_CUBIC)
        gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
        if invert:
            gray = cv2.bitwise_not(gray)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    # Pure NumPy / Pillow fallback
    if image.ndim == 3:
        # BGR -> luminance
        gray_f = 0.114 * image[:, :, 0] + 0.587 * image[:, :, 1] + 0.299 * image[:, :, 2]
        gray = np.clip(gray_f, 0, 255).astype(np.uint8)
    else:
        gray = image.copy()
    if upscale and upscale != 1.0:
        h, w = gray.shape[:2]
        pil = Image.fromarray(gray).resize(
            (max(1, int(w * upscale)), max(1, int(h * upscale))), resample=Image.BICUBIC
        )
        gray = np.array(pil, dtype=np.uint8)
    gmin, gmax = int(gray.min()), int(gray.max())
    if gmax > gmin:
        gray = ((gray.astype(np.float32) - gmin) * (255.0 / (gmax - gmin))).astype(np.uint8)
    if invert:
        gray = 255 - gray
    return np.stack([gray, gray, gray], axis=-1)


def extract_first_int(text: str) -> int | None:
    """Extract the first integer found in OCR text, handling common glyph confusions."""
    translated = (
        text.replace("O", "0")
        .replace("o", "0")
        .replace("I", "1")
        .replace("l", "1")
        .replace("|", "1")
        .replace("S", "5")
        .replace("B", "8")
    )
    m = re.search(r"\d+", translated)
    if not m:
        return None
    try:
        return int(m.group(0))
    except ValueError:
        return None


class OCREngine(ABC):
    """Abstract OCR interface."""

    @abstractmethod
    def read_text(self, image: np.ndarray) -> list[OCRResult]:
        """Extract text lines from a BGR numpy image."""

    def read_joined(self, image: np.ndarray, min_confidence: float = 0.0) -> tuple[str, float]:
        results = [r for r in self.read_text(image) if r.confidence >= min_confidence and r.text.strip()]
        if not results:
            return "", 0.0
        joined = " ".join(r.text.strip() for r in results)
        avg_conf = sum(r.confidence for r in results) / len(results)
        return joined, avg_conf

    def read_number(self, image: np.ndarray, retry_invert: bool = True) -> int | None:
        if image.size == 0:
            return None
        # Keep upscale bounded so Retina 2x crops aren't blown up past ~220px
        max_side = max(image.shape[:2])
        upscale = min(3.0, max(1.0, 180.0 / max(1, max_side)))
        pre = preprocess_for_ocr(image, upscale=upscale)
        text, _ = self.read_joined(pre)
        val = extract_first_int(text)
        if val is None and retry_invert:
            text_inv, _ = self.read_joined(preprocess_for_ocr(image, upscale=upscale, invert=True))
            val = extract_first_int(text_inv)
        return val


class NullOCREngine(OCREngine):
    """Fallback no-op OCR engine for environments without OCR models installed."""

    def read_text(self, image: np.ndarray) -> list[OCRResult]:
        return []


class RapidOCREngine(OCREngine):
    """Lightweight offline OCR via rapidocr-onnxruntime (great for EN & ZH on Win/Mac)."""

    def __init__(self) -> None:
        from rapidocr_onnxruntime import RapidOCR

        self._engine = RapidOCR()

    def read_text(self, image: np.ndarray) -> list[OCRResult]:
        if image.size == 0:
            return []
        # Hearthstone UI and card text are always horizontal upright (0°);
        # disabling the angle classifier speeds up every OCR pass cleanly.
        try:
            raw, _ = self._engine(image, use_cls=False)
        except TypeError:
            raw, _ = self._engine(image)
        if not raw:
            return []
        results: list[OCRResult] = []
        for item in raw:
            box, text, conf = item[0], str(item[1]), float(item[2])
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            bbox = (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)))
            results.append(OCRResult(text=text, confidence=conf, bbox=bbox))
        return results


class EasyOCREngine(OCREngine):
    """EasyOCR backend."""

    def __init__(self, languages: list[str] | None = None) -> None:
        import easyocr

        langs = languages or ["ch_tra", "en"]
        self._reader = easyocr.Reader(langs, gpu=False, verbose=False)

    def read_text(self, image: np.ndarray) -> list[OCRResult]:
        if image.size == 0:
            return []
        raw = self._reader.readtext(image)
        results: list[OCRResult] = []
        for box, text, conf in raw:
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            bbox = (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)))
            results.append(OCRResult(text=str(text), confidence=float(conf), bbox=bbox))
        return results


class TesseractOCREngine(OCREngine):
    """pytesseract backend."""

    def __init__(self, lang: str = "eng+chi_tra") -> None:
        import pytesseract

        self._tess = pytesseract
        self._lang = lang

    def read_text(self, image: np.ndarray) -> list[OCRResult]:
        if image.size == 0:
            return []
        rgb = image[:, :, ::-1] if image.ndim == 3 else image
        text = self._tess.image_to_string(Image.fromarray(rgb), lang=self._lang, config="--psm 6")
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return [OCRResult(text=line, confidence=0.75) for line in lines]


def create_ocr_engine(backend: str = "auto", languages: list[str] | None = None) -> OCREngine:
    """Instantiate the requested OCR backend with graceful fallback."""
    backend = backend.lower().strip()
    if backend == "none":
        return NullOCREngine()

    candidates = (
        ["rapidocr", "easyocr", "tesseract"] if backend == "auto" else [backend]
    )
    for name in candidates:
        try:
            if name == "rapidocr":
                engine = RapidOCREngine()
                logger.info("Using RapidOCR backend.")
                return engine
            if name == "easyocr":
                engine = EasyOCREngine(languages=languages)
                logger.info("Using EasyOCR backend.")
                return engine
            if name == "tesseract":
                engine = TesseractOCREngine()
                logger.info("Using Tesseract backend.")
                return engine
        except Exception as exc:  # pragma: no cover
            logger.warning("OCR backend '%s' unavailable: %s", name, exc)

    logger.warning("No OCR backend could be initialized; falling back to NullOCREngine.")
    return NullOCREngine()
