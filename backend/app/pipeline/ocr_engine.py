import asyncio
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Protocol

from app.core.logging import get_logger

logger = get_logger("scanexp.ocr")

SUSPICIOUS_OCR_RE = re.compile(r"(?:[A-Za-z]\d[A-Za-z]|\d[A-Za-z]{2,}|[^A-Za-z0-9,.;:%()/&+\-'\s])")

_WINDOWS_OCR_SCRIPT = r"""
param([Parameter(Mandatory=$true)][string]$ImagePath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime] | Out-Null

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await-WinRT($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    try {
        $netTask.Wait(-1) | Out-Null
    } catch {
        $msg = $_.Exception.Message
        if ($_.Exception.InnerException) { $msg = "$msg | $($_.Exception.InnerException.Message)" }
        throw $msg
    }
    return $netTask.Result
}

$fullPath = (Resolve-Path -LiteralPath $ImagePath).Path
$fs = [System.IO.File]::OpenRead($fullPath)
$stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($fs)
$decoder = Await-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$rawBitmap = Await-WinRT ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$stream.Dispose()
$fs.Dispose()
$bitmap = [Windows.Graphics.Imaging.SoftwareBitmap]::Convert(
    $rawBitmap,
    [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8,
    [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied
)
$rawBitmap.Dispose()

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) {
    $lang = New-Object Windows.Globalization.Language('en-US')
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
}
if (-not $engine) {
    throw 'Windows OCR engine could not be initialized.'
}

$result = Await-WinRT ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$lines = @()
foreach ($line in $result.Lines) {
    $words = @()
    foreach ($w in $line.Words) {
        $r = $w.BoundingRect
        $words += @{
            text = [string]$w.Text
            x = [math]::Round([double]$r.X, 1)
            y = [math]::Round([double]$r.Y, 1)
            w = [math]::Round([double]$r.Width, 1)
            h = [math]::Round([double]$r.Height, 1)
        }
    }
    $lines += @{
        text = [string]$line.Text
        words = $words
    }
}
@{
    language = [string]$engine.RecognizerLanguage.LanguageTag
    text = [string]$result.Text
    lines = $lines
} | ConvertTo-Json -Depth 6 -Compress
"""


@dataclass
class OcrWordResult:
    text: str
    confidence: float
    bbox: tuple[float, float, float, float] | None = None
    suggestion: str | None = None


@dataclass
class OcrLineResult:
    text: str
    words: list[OcrWordResult] = field(default_factory=list)
    bbox: tuple[float, float, float, float] | None = None


@dataclass
class OcrImageResult:
    engine: str
    raw_text: str
    lines: list[OcrLineResult] = field(default_factory=list)
    words: list[OcrWordResult] = field(default_factory=list)
    mean_confidence: float = 0.0
    warnings: list[str] = field(default_factory=list)


class OcrEngine(Protocol):
    name: str

    async def extract(self, png_bytes: bytes, *, quality_flags: list[str]) -> OcrImageResult: ...


def _estimate_word_confidence(text: str, quality_flags: list[str]) -> float:
    """Estimate conservative word confidence when an engine does not emit raw probabilities.

    Never returns 1.0 (reserved for explicit user input) and lowers scores when image quality
    is degraded or a token contains suspicious OCR substitution patterns.
    """
    score = 0.90
    if "blurry" in quality_flags:
        score -= 0.14
    if "dark" in quality_flags or "overexposed" in quality_flags:
        score -= 0.12
    if "glare" in quality_flags:
        score -= 0.10
    if "low_contrast" in quality_flags:
        score -= 0.10
    if "low_resolution" in quality_flags:
        score -= 0.12

    stripped = text.strip(" ,.;:()")
    if not stripped:
        return 0.50
    if len(stripped) == 1 and not stripped.isalnum():
        score -= 0.25
    elif SUSPICIOUS_OCR_RE.search(stripped):
        # Allow legitimate printed units like 2%, 500mg, 10IU, E330
        if not re.match(r"^(?:\d+(?:[.,]\d+)?(?:%|mg|mcg|µg|g|ml|iu|kcal)|E\d{3,4}[a-z]?)$", stripped, re.I):
            score -= 0.24

    return round(max(0.25, min(0.95, score)), 2)


def _line_bbox(words: list[OcrWordResult]) -> tuple[float, float, float, float] | None:
    boxes = [w.bbox for w in words if w.bbox is not None]
    if not boxes:
        return None
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[0] + b[2] for b in boxes)
    y1 = max(b[1] + b[3] for b in boxes)
    return (x0, y0, x1 - x0, y1 - y0)


def _sort_lines_reading_order(lines: list[OcrLineResult]) -> list[OcrLineResult]:
    def key_fn(line: OcrLineResult) -> tuple[float, float]:
        if line.bbox is None:
            return (0.0, 0.0)
        # Snap y coordinates into coarse row bands so slightly tilted words stay aligned
        return (round(line.bbox[1] / 12.0) * 12.0, line.bbox[0])

    return sorted(lines, key=key_fn)


class WindowsOcrEngine:
    """Native Windows.Media.Ocr engine invoked cleanly via PowerShell (zero extra binaries)."""

    name = "windows_ocr"

    def __init__(self) -> None:
        self._powershell = shutil.which("powershell") or shutil.which("pwsh")

    @classmethod
    def is_available(cls) -> bool:
        if os.name != "nt":
            return False
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            return False
        try:
            proc = subprocess.run(
                [
                    ps,
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "[Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime] | Out-Null; if ([Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()) { 'OK' } else { 'NO' }",
                ],
                capture_output=True,
                text=True,
                timeout=8,
            )
            return proc.returncode == 0 and "OK" in proc.stdout
        except Exception:
            return False

    def _run_sync(self, png_bytes: bytes, quality_flags: list[str]) -> OcrImageResult:
        if not self._powershell:
            raise RuntimeError("PowerShell is not available for Windows OCR.")

        with tempfile.TemporaryDirectory(prefix="scanexp_ocr_") as tmpdir:
            img_path = Path(tmpdir) / "input.png"
            script_path = Path(tmpdir) / "ocr.ps1"
            img_path.write_bytes(png_bytes)
            script_path.write_text(_WINDOWS_OCR_SCRIPT, encoding="utf-8")

            proc = subprocess.run(
                [
                    self._powershell,
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(script_path),
                    "-ImagePath",
                    str(img_path),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            if proc.returncode != 0:
                stderr = (proc.stderr or "").strip()
                logger.warning("Windows OCR failed", extra={"fields": {"stderr": stderr[:240]}})
                raise RuntimeError(f"Windows OCR failed: {stderr[:160]}")

            raw_out = (proc.stdout or "").strip()
            if not raw_out:
                return OcrImageResult(engine=self.name, raw_text="", lines=[], words=[], mean_confidence=0.0)

            data = json.loads(raw_out)
            raw_lines = data.get("lines") or []
            if isinstance(raw_lines, dict):
                raw_lines = [raw_lines]

            parsed_lines: list[OcrLineResult] = []
            for raw_line in raw_lines:
                raw_words = raw_line.get("words") or []
                if isinstance(raw_words, dict):
                    raw_words = [raw_words]
                words: list[OcrWordResult] = []
                for rw in raw_words:
                    w_text = str(rw.get("text") or "").strip()
                    if not w_text:
                        continue
                    bbox = (
                        float(rw.get("x", 0.0)),
                        float(rw.get("y", 0.0)),
                        float(rw.get("w", 0.0)),
                        float(rw.get("h", 0.0)),
                    )
                    conf = _estimate_word_confidence(w_text, quality_flags)
                    words.append(OcrWordResult(text=w_text, confidence=conf, bbox=bbox))
                words.sort(key=lambda w: (w.bbox[0] if w.bbox else 0.0))
                line_text = " ".join(w.text for w in words).strip()
                if line_text:
                    parsed_lines.append(OcrLineResult(text=line_text, words=words, bbox=_line_bbox(words)))

            ordered_lines = _sort_lines_reading_order(parsed_lines)
            all_words = [w for line in ordered_lines for w in line.words]
            mean_conf = (
                round(sum(w.confidence for w in all_words) / len(all_words), 2)
                if all_words
                else 0.0
            )
            full_text = "\n".join(line.text for line in ordered_lines)
            warnings = [
                "Per-word confidences are estimated from image quality and token patterns (Windows OCR does not emit raw probabilities)."
            ] if all_words else []
            return OcrImageResult(
                engine=self.name,
                raw_text=full_text,
                lines=ordered_lines,
                words=all_words,
                mean_confidence=mean_conf,
                warnings=warnings,
            )

    async def extract(self, png_bytes: bytes, *, quality_flags: list[str]) -> OcrImageResult:
        return await asyncio.to_thread(self._run_sync, png_bytes, quality_flags)


class TesseractOcrEngine:
    """Optional pytesseract engine (recommended for Linux/Docker deployments)."""

    name = "tesseract"

    @classmethod
    def is_available(cls) -> bool:
        if not shutil.which("tesseract"):
            return False
        try:
            import pytesseract  # noqa: F401
            return True
        except ImportError:
            return False

    def _run_sync(self, png_bytes: bytes, quality_flags: list[str]) -> OcrImageResult:
        import io
        from PIL import Image
        import pytesseract

        img = Image.open(io.BytesIO(png_bytes))
        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT, config="--oem 3 --psm 6")
        grouped: dict[tuple[int, int, int], list[OcrWordResult]] = {}
        n = len(data.get("text", []))
        for i in range(n):
            text = str(data["text"][i] or "").strip()
            raw_conf = float(data["conf"][i])
            if not text or raw_conf < 0:
                continue
            conf = round(max(0.0, min(1.0, raw_conf / 100.0)), 2)
            bbox = (
                float(data["left"][i]),
                float(data["top"][i]),
                float(data["width"][i]),
                float(data["height"][i]),
            )
            key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
            grouped.setdefault(key, []).append(OcrWordResult(text=text, confidence=conf, bbox=bbox))

        lines: list[OcrLineResult] = []
        for words in grouped.values():
            words.sort(key=lambda w: (w.bbox[0] if w.bbox else 0.0))
            line_text = " ".join(w.text for w in words).strip()
            if line_text:
                lines.append(OcrLineResult(text=line_text, words=words, bbox=_line_bbox(words)))
        ordered_lines = _sort_lines_reading_order(lines)
        all_words = [w for line in ordered_lines for w in line.words]
        mean_conf = round(sum(w.confidence for w in all_words) / len(all_words), 2) if all_words else 0.0
        return OcrImageResult(
            engine=self.name,
            raw_text="\n".join(line.text for line in ordered_lines),
            lines=ordered_lines,
            words=all_words,
            mean_confidence=mean_conf,
        )

    async def extract(self, png_bytes: bytes, *, quality_flags: list[str]) -> OcrImageResult:
        return await asyncio.to_thread(self._run_sync, png_bytes, quality_flags)


def get_ocr_engine(provider: str = "auto") -> OcrEngine | None:
    """Resolve the configured OCR engine without ever crashing on missing optional backends."""
    choice = (provider or "auto").strip().lower()
    if choice == "none":
        return None
    if choice == "tesseract":
        return TesseractOcrEngine() if TesseractOcrEngine.is_available() else None
    if choice == "windows":
        return WindowsOcrEngine() if WindowsOcrEngine.is_available() else None
    # Auto: prefer Tesseract (real word confidences on Linux/Docker), then Windows native OCR
    if TesseractOcrEngine.is_available():
        return TesseractOcrEngine()
    if WindowsOcrEngine.is_available():
        return WindowsOcrEngine()
    return None
