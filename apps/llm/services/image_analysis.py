from __future__ import annotations

import logging

from apps.core.config import KBConfig, get_kb_config

logger = logging.getLogger("apps.llm")


class ImageAnalysisService:
    """Image captioning and OCR using Florence-2."""

    def __init__(self, config: KBConfig | None = None):
        self._config = config or get_kb_config()
        self._model = None
        self._processor = None

    def _load_model(self):
        if self._model is None:
            from transformers import AutoModelForCausalLM, AutoProcessor

            model_id = self._config.image_caption_model
            device = self._config.image_caption_device
            logger.info("Loading image analysis model: %s on %s", model_id, device)
            self._processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)
            self._model = AutoModelForCausalLM.from_pretrained(
                model_id, trust_remote_code=True, attn_implementation="eager"
            ).to(device)
        return self._model, self._processor

    def _run_task(self, image_path: str, task_prompt: str) -> str:
        from PIL import Image as PILImage

        model, processor = self._load_model()
        device = self._config.image_caption_device

        image = PILImage.open(image_path).convert("RGB")
        inputs = processor(text=task_prompt, images=image, return_tensors="pt").to(device)

        generated_ids = model.generate(
            input_ids=inputs["input_ids"],
            pixel_values=inputs["pixel_values"],
            max_new_tokens=512,
            num_beams=1,
            use_cache=False,
        )
        generated_text = processor.batch_decode(generated_ids, skip_special_tokens=False)[0]
        parsed = processor.post_process_generation(
            generated_text, task=task_prompt, image_size=image.size
        )
        return parsed.get(task_prompt, "")

    def caption(self, image_path: str) -> str:
        """Generate a detailed caption for an image."""
        return self._run_task(image_path, "<MORE_DETAILED_CAPTION>")

    def ocr(self, image_path: str) -> str:
        """Extract text from an image."""
        return self._run_task(image_path, "<OCR>")

    def analyze(self, image_path: str) -> dict:
        """Run captioning and OCR, return combined results."""
        caption = self.caption(image_path)
        ocr_text = self.ocr(image_path)
        description = self._build_description(caption, ocr_text)
        return {"caption": caption, "ocr_text": ocr_text, "description": description}

    @staticmethod
    def _build_description(caption: str, ocr_text: str) -> str:
        parts = []
        if caption:
            parts.append(f"Image description: {caption}")
        if ocr_text:
            parts.append(f"Text in image: {ocr_text}")
        return "\n".join(parts)
