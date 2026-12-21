from dataclasses import dataclass, field
import io
import warnings

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

# Supported formats for active image processing & OCR
SUPPORTED_OCR_FORMATS: dict[str, str] = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}

# Guard against decompression bombs (40 megapixels max)
Image.MAX_IMAGE_PIXELS = 40_000_000
MAX_PROCESSED_DIMENSION = 2800
MIN_READABLE_DIMENSION = 1100
LOW_RES_THRESHOLD = 600


class ImageProcessingError(ValueError):
    """Raised when an uploaded image fails integrity or format verification."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ImageQualityReport:
    width: int
    height: int
    original_format: str
    detected_mime: str
    orientation_corrected: bool
    blur_score: float
    mean_brightness: float
    contrast_std: float
    glare_ratio: float
    flags: list[str] = field(default_factory=list)


@dataclass
class PreparedImage:
    """Validated, EXIF-stripped, orientation-corrected image and OCR variants."""

    preview_png: bytes
    ocr_enhanced_png: bytes
    ocr_threshold_png: bytes | None
    vision_jpeg: bytes
    dhash: str
    quality: ImageQualityReport


def compute_dhash(gray: np.ndarray, hash_size: int = 8) -> str:
    """Compute a 64-bit difference perceptual hash for near-duplicate image detection."""
    resized = cv2.resize(gray, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    bits = diff.flatten().astype(np.uint8)
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    return f"{value:0{hash_size * hash_size // 4}x}"


def hamming_distance(hash_a: str, hash_b: str) -> int:
    if len(hash_a) != len(hash_b):
        return 999
    return bin(int(hash_a, 16) ^ int(hash_b, 16)).count("1")


def _encode_png(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _encode_cv_png(array: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".png", array)
    if not ok:
        raise ImageProcessingError("encode_failed", "Failed to encode preprocessed image.")
    return encoded.tobytes()


def _decode_and_verify(raw_bytes: bytes) -> tuple[Image.Image, str, str, bool]:
    """Decode image fully to verify integrity, correct EXIF orientation, and strip metadata."""
    if not raw_bytes:
        raise ImageProcessingError("empty_image", "Uploaded image file is empty.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw_bytes)) as probe:
                fmt = (probe.format or "").upper()
                if fmt not in SUPPORTED_OCR_FORMATS:
                    raise ImageProcessingError(
                        "unsupported_format",
                        f"Format '{fmt or 'unknown'}' is not supported for image processing. Use JPEG, PNG, or WebP.",
                    )
                probe.verify()

            with Image.open(io.BytesIO(raw_bytes)) as img:
                exif = img.getexif()
                raw_orientation = exif.get(274, 1) if exif else 1
                orientation_corrected = raw_orientation != 1
                transposed = ImageOps.exif_transpose(img)
                transposed.load()
                rgb = transposed.convert("RGB")
                # Creating a fresh RGB image drops all EXIF/GPS/XMP metadata completely
                clean = Image.frombytes("RGB", rgb.size, rgb.tobytes())
                return clean, fmt, SUPPORTED_OCR_FORMATS[fmt], orientation_corrected
    except ImageProcessingError:
        raise
    except Image.DecompressionBombError as exc:
        raise ImageProcessingError(
            "image_too_large_pixels",
            "Image resolution exceeds the safe processing limit.",
        ) from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ImageProcessingError(
            "corrupt_image",
            "Uploaded image is corrupted, truncated, or cannot be decoded.",
        ) from exc


def _assess_quality(gray: np.ndarray, width: int, height: int, orientation_corrected: bool) -> tuple[list[str], float, float, float, float]:
    flags: list[str] = []
    if orientation_corrected:
        flags.append("orientation_corrected")
    if min(width, height) < LOW_RES_THRESHOLD:
        flags.append("low_resolution")

    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_brightness = float(gray.mean())
    contrast_std = float(gray.std())
    clipped_white = float((gray >= 248).mean())
    glare_ratio = clipped_white

    if blur_score < 60.0:
        flags.append("blurry")
    if mean_brightness < 65.0:
        flags.append("dark")
    if mean_brightness > 235.0:
        flags.append("overexposed")
    elif clipped_white > 0.35 and contrast_std > 25.0:
        # High white ratio on clean labels is normal (white paper background).
        # Only flag glare when bright regions form large irregular blobs over mid-tones.
        _, bright_mask = cv2.threshold(gray, 250, 255, cv2.THRESH_BINARY)
        num_labels, _, stats, _ = cv2.connectedComponentsWithStats(bright_mask)
        total_area = max(1, gray.shape[0] * gray.shape[1])
        largest_blob = max((stats[i, cv2.CC_STAT_AREA] for i in range(1, num_labels)), default=0)
        if 0.04 < (largest_blob / total_area) < 0.45 and contrast_std < 65.0:
            flags.append("glare")
    if contrast_std < 28.0:
        flags.append("low_contrast")

    return flags, blur_score, mean_brightness, contrast_std, glare_ratio


def _resize_for_ocr(gray: np.ndarray) -> np.ndarray:
    h, w = gray.shape[:2]
    min_dim = min(h, w)
    max_dim = max(h, w)

    if max_dim > MAX_PROCESSED_DIMENSION:
        scale = MAX_PROCESSED_DIMENSION / max_dim
        return cv2.resize(gray, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)

    if min_dim < MIN_READABLE_DIMENSION and max_dim < 2200:
        scale = min(2.5, MIN_READABLE_DIMENSION / max(1, min_dim))
        if max_dim * scale > MAX_PROCESSED_DIMENSION:
            scale = MAX_PROCESSED_DIMENSION / max_dim
        if scale > 1.05:
            return cv2.resize(gray, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_CUBIC)
    return gray


def _estimate_and_correct_skew(gray: np.ndarray) -> np.ndarray:
    """Correct minor document tilt (±1° to ±15°) without rotating upright or blank images."""
    if gray.std() < 15.0:
        return gray
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if coords.shape[0] < 300:
        return gray
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    elif angle > 45:
        angle = 90 - angle
    else:
        angle = -angle
    if abs(angle) < 1.0 or abs(angle) > 15.0:
        return gray
    h, w = gray.shape[:2]
    center = (w // 2, h // 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        gray,
        matrix,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def _normalize_illumination(gray: np.ndarray) -> np.ndarray:
    """Flatten uneven shadows and curved-packaging gradients into a uniform background."""
    ksize = max(31, (min(gray.shape[:2]) // 18) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
    background = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel)
    background = cv2.GaussianBlur(background, (0, 0), sigmaX=max(7.0, ksize / 4.0))
    background = np.clip(background, 1, 255).astype(np.uint8)
    return cv2.divide(gray, background, scale=255)


def _prepare_vision_jpeg(clean_rgb: Image.Image, flags: list[str]) -> bytes:
    """Create a crisp, contrast-normalized, size-bounded JPEG for Vision LLM OCR."""
    vision_img = clean_rgb
    if max(clean_rgb.size) > 2048:
        vision_img = clean_rgb.copy()
        vision_img.thumbnail((2048, 2048), Image.Resampling.LANCZOS)

    bgr = cv2.cvtColor(np.array(vision_img), cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clip = 2.4 if any(f in flags for f in ("low_contrast", "dark", "glare")) else 1.5
    l_enhanced = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8)).apply(l_chan)
    # Mild unsharp mask on luminance only so text edges pop without color artifacts
    l_blur = cv2.GaussianBlur(l_enhanced, (0, 0), sigmaX=0.9)
    l_sharp = cv2.addWeighted(l_enhanced, 1.22, l_blur, -0.22, 0)
    merged = cv2.cvtColor(cv2.merge((l_sharp, a_chan, b_chan)), cv2.COLOR_LAB2BGR)
    ok, encoded = cv2.imencode(".jpg", merged, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    if not ok:
        return _encode_png(vision_img)
    return encoded.tobytes()


def _enhance_for_ocr(gray: np.ndarray, flags: list[str]) -> tuple[np.ndarray, np.ndarray | None]:
    scaled = _resize_for_ocr(gray)
    # Apply gentle denoising only when image is noisy/dark to preserve crisp small label fonts
    denoised = cv2.bilateralFilter(scaled, d=5, sigmaColor=40, sigmaSpace=40) if "dark" in flags or "blurry" in flags else scaled

    # Normalize uneven shadows/curvature before CLAHE when lighting is degraded
    if any(f in flags for f in ("dark", "low_contrast", "glare")):
        denoised = _normalize_illumination(denoised)

    # Local contrast enhancement (CLAHE) improves uneven lighting and glossy packaging
    clahe = cv2.createCLAHE(clipLimit=2.2 if ("low_contrast" in flags or "dark" in flags) else 1.5, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)

    # Gentle unsharp mask to sharpen thin small-print lettering without ringing halos
    blurred = cv2.GaussianBlur(enhanced, (0, 0), sigmaX=1.0)
    sharpened = cv2.addWeighted(enhanced, 1.22, blurred, -0.22, 0)

    # Ensure dark-on-light polarity (invert if predominantly dark background label)
    if float(sharpened.mean()) < 105.0:
        sharpened = cv2.bitwise_not(sharpened)

    # Add a clean white border so edge-adjacent label text is never clipped by OCR engines
    sharpened = cv2.copyMakeBorder(sharpened, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)

    # Build adaptive threshold fallback for difficult lighting / low contrast
    needs_threshold = any(f in flags for f in ("low_contrast", "dark", "glare"))
    thresholded: np.ndarray | None = None
    if needs_threshold:
        block = 31 if min(sharpened.shape[:2]) >= 800 else 21
        thresholded = cv2.adaptiveThreshold(
            sharpened,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            block,
            11,
        )

    return sharpened, thresholded


def prepare_image_for_ocr(raw_bytes: bytes) -> PreparedImage:
    """Validate, strip metadata, fix orientation, evaluate quality, and preprocess an image."""
    clean_rgb, fmt, mime, orientation_corrected = _decode_and_verify(raw_bytes)
    width, height = clean_rgb.size

    rgb_np = np.array(clean_rgb)
    gray = cv2.cvtColor(rgb_np, cv2.COLOR_RGB2GRAY)

    flags, blur_score, mean_brightness, contrast_std, glare_ratio = _assess_quality(
        gray, width, height, orientation_corrected
    )

    dhash = compute_dhash(gray)

    # Generate safe capped preview PNG (no EXIF)
    preview = clean_rgb
    if max(width, height) > 1600:
        preview = clean_rgb.copy()
        preview.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    preview_png = _encode_png(preview)

    enhanced, thresholded = _enhance_for_ocr(gray, flags)
    # Apply subtle deskew only if angle is clearly meaningful
    enhanced = _estimate_and_correct_skew(enhanced)

    ocr_enhanced_png = _encode_cv_png(enhanced)
    ocr_threshold_png = _encode_cv_png(thresholded) if thresholded is not None else None
    vision_jpeg = _prepare_vision_jpeg(clean_rgb, flags)

    quality = ImageQualityReport(
        width=width,
        height=height,
        original_format=fmt,
        detected_mime=mime,
        orientation_corrected=orientation_corrected,
        blur_score=round(blur_score, 2),
        mean_brightness=round(mean_brightness, 2),
        contrast_std=round(contrast_std, 2),
        glare_ratio=round(glare_ratio, 4),
        flags=flags,
    )
    return PreparedImage(
        preview_png=preview_png,
        ocr_enhanced_png=ocr_enhanced_png,
        ocr_threshold_png=ocr_threshold_png,
        vision_jpeg=vision_jpeg,
        dhash=dhash,
        quality=quality,
    )
