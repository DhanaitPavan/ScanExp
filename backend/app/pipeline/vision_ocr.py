import base64
import json
from typing import Any

import httpx

from app.analysis.llm_provider import LlmProvider, extract_json_object
from app.core.config import Settings
from app.core.logging import get_logger
from app.pipeline.ocr_engine import OcrImageResult, OcrLineResult, OcrWordResult

logger = get_logger("scanexp.vision_ocr")

_VISION_PROMPT = (
    "You are a Google-Lens-grade OCR transcription engine for product labels (food, cosmetics, medicines, supplements). "
    "Read the entire visible label carefully, including curved, small-print, rotated, or low-contrast text. "
    "Transcribe ONLY the actual printed text visible on the label. "
    "Ignore unrelated packaging background clutter, license/FSSAI numbers, distributor addresses, barcodes, batch/MRP codes, or cut-off brand logos. "
    "Fix obvious character-level distortions only when visually clear (e.g. 'lodlzed' -> 'Iodized', 'Anificial' -> 'Artificial', INS numbers), "
    "preserve exact percentages, parentheticals, and original order, and NEVER invent ingredients or numbers that are not printed. "
    "Return ONLY valid JSON:\n"
    "{\n"
    '  "productName": "product name if clearly printed or empty string",\n'
    '  "ingredientsText": "exact cleaned comma-separated ingredient list or empty string",\n'
    '  "activesText": "active ingredients text if separate or empty string",\n'
    '  "nutritionText": "key nutrition or supplement facts if printed or empty string",\n'
    '  "warningsText": "allergens/warnings/precautions text if visible or empty string",\n'
    '  "directionsText": "directions/usage text if visible or empty string"\n'
    "}"
)

_OCR_REPAIR_PROMPT = (
    "You are a strict post-OCR text cleaner for product ingredient labels. "
    "You will receive noisy raw OCR text extracted from a product label. "
    "Your job is ONLY to:\n"
    "1. Fix obvious OCR character errors in words already present (e.g. 'lodlzed' -> 'Iodized', 'Anificial' -> 'Artificial', ';'/ '?' -> ',').\n"
    "2. Remove obvious non-ingredient packaging noise fragments (e.g. 'Dist.', 'LICENSE', stray single letters, garbled cut-off words like 'Senngsjze').\n"
    "3. Format the ingredient list cleanly as comma-separated items, preserving parentheticals like '(Vanilla)' or '(INS 102, INS 110, INS 122)' and preserving original order.\n"
    "4. NEVER invent or add new ingredients that were not in the raw OCR text.\n"
    "Return ONLY valid JSON:\n"
    '{"ingredientsText": "...", "warningsText": "...", "directionsText": "..."}'
)


def _build_ocr_result_from_sections(data: dict[str, Any], *, engine_name: str, confidence: float) -> OcrImageResult:
    lines: list[OcrLineResult] = []
    sections = [
        ("Product: ", str(data.get("productName") or "").strip()),
        ("Ingredients: ", str(data.get("ingredientsText") or "").strip()),
        ("Active Ingredients: ", str(data.get("activesText") or "").strip()),
        ("Nutrition Facts: ", str(data.get("nutritionText") or "").strip()),
        ("Warnings: ", str(data.get("warningsText") or "").strip()),
        ("Directions: ", str(data.get("directionsText") or "").strip()),
    ]
    for prefix, body in sections:
        if not body:
            continue
        # Avoid double-prefixing if the model already included the heading
        low_body = body.lower()
        if any(
            low_body.startswith(h)
            for h in ("product:", "ingredients:", "active ingredients:", "nutrition facts:", "warnings:", "directions:")
        ):
            line_str = body
        else:
            line_str = f"{prefix}{body}"
        words = [OcrWordResult(text=tok, confidence=confidence) for tok in line_str.split()]
        if words:
            lines.append(OcrLineResult(text=line_str, words=words))

    all_words = [w for line in lines for w in line.words]
    return OcrImageResult(
        engine=engine_name,
        raw_text="\n".join(line.text for line in lines),
        lines=lines,
        words=all_words,
        mean_confidence=confidence if all_words else 0.0,
    )


async def extract_with_vision_llm(
    image_bytes: bytes,
    *,
    settings: Settings,
    mime_type: str = "image/jpeg",
    http_client: httpx.AsyncClient | None = None,
) -> OcrImageResult | None:
    """Use a multimodal vision LLM when configured to read curved/noisy packaging labels."""
    provider = (settings.llm_provider or "none").strip().lower()
    api_key = (settings.llm_api_key or "").strip()
    if provider == "none" or not api_key:
        return None

    b64 = base64.b64encode(image_bytes).decode("ascii")
    data_url = f"data:{mime_type};base64,{b64}"

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=settings.llm_timeout_seconds)
    try:
        if provider in {"groq", "openai", "openai_compatible"}:
            if provider == "groq":
                base_url = (settings.llm_base_url or "https://api.groq.com/openai/v1").rstrip("/")
                primary = (settings.llm_vision_model or "qwen/qwen3.8-27b").strip()
                models_to_try = [primary]
                fallback_model = (settings.llm_model or "").strip()
                if fallback_model and fallback_model != primary:
                    models_to_try.append(fallback_model)
            else:
                base_url = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
                models_to_try = [settings.llm_model or "gpt-4o-mini"]

            last_err: Exception | None = None
            for vision_model in models_to_try:
                try:
                    resp = await client.post(
                        f"{base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        json={
                            "model": vision_model,
                            "temperature": 0.0,
                            "response_format": {"type": "json_object"},
                            "messages": [
                                {
                                    "role": "user",
                                    "content": [
                                        {"type": "text", "text": _VISION_PROMPT},
                                        {"type": "image_url", "image_url": {"url": data_url}},
                                    ],
                                }
                            ],
                        },
                    )
                    resp.raise_for_status()
                    content = resp.json()["choices"][0]["message"]["content"]
                    parsed = extract_json_object(str(content))
                    result = _build_ocr_result_from_sections(parsed, engine_name=f"{provider}_vision", confidence=0.94)
                    if result.words:
                        return result
                except Exception as exc:
                    last_err = exc
                    logger.warning(
                        "Vision OCR model attempt failed",
                        extra={"fields": {"provider": provider, "model": vision_model, "error": str(exc)[:200]}},
                    )
            if last_err is not None:
                raise last_err

        if provider == "gemini":
            base_url = (settings.llm_base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
            model = settings.llm_model or "gemini-2.0-flash"
            resp = await client.post(
                f"{base_url}/models/{model}:generateContent",
                params={"key": api_key},
                json={
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {"text": _VISION_PROMPT},
                                {"inlineData": {"mimeType": "image/png", "data": b64}},
                            ],
                        }
                    ],
                    "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
                },
            )
            resp.raise_for_status()
            content = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            parsed = extract_json_object(str(content))
            result = _build_ocr_result_from_sections(parsed, engine_name="gemini_vision", confidence=0.92)
            return result if result.words else None
    except Exception as exc:
        logger.warning(
            "Vision OCR pass failed; falling back to local OCR",
            extra={"fields": {"provider": provider, "error": exc.__class__.__name__}},
        )
        return None
    finally:
        if owns_client:
            await client.aclose()

    return None


async def repair_ocr_text_with_llm(
    raw_ocr_text: str,
    *,
    llm: LlmProvider,
) -> OcrImageResult | None:
    """Use configured text LLM to clean noisy local OCR output without inventing ingredients."""
    if not llm.is_configured or not raw_ocr_text.strip():
        return None
    try:
        parsed = await llm.generate_json(
            system_prompt=_OCR_REPAIR_PROMPT,
            user_prompt=json.dumps({"rawOcrText": raw_ocr_text}, ensure_ascii=False),
            temperature=0.0,
        )
        result = _build_ocr_result_from_sections(parsed, engine_name=f"{llm.provider_name}_ocr_repair", confidence=0.88)
        return result if result.words else None
    except Exception as exc:
        logger.warning(
            "LLM OCR text repair failed; keeping deterministic cleanup",
            extra={"fields": {"error": exc.__class__.__name__}},
        )
        return None
