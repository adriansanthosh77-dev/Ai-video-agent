# ai_video_agent/image_generator.py
"""
Image generator — Flux.1-schnell on Replicate (best quality, no GPU needed).
Output: 1080x1920 Instagram 9:16 Reels format.
Falls back to high-quality PIL placeholder if no API key.
"""

import io
import time
import logging
import requests
from pathlib import Path
from typing import Dict
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance


NEGATIVE_PROMPT = (
    "blurry, low quality, pixelated, distorted, ugly, bad anatomy, "
    "watermark, text, logo, duplicate, mutation, deformed, "
    "oversaturated, grainy, noise, bad proportions, amateur, "
    "cartoon, illustration, painting, drawing, anime"
)

STYLE_PRESETS = {
    "cinematic": (
        "cinematic photography, 35mm film, shallow depth of field, "
        "dramatic lighting, professional color grading, 8k uhd, photorealistic"
    ),
    "motivational": (
        "dramatic studio lighting, high contrast, bold composition, "
        "inspirational atmosphere, vibrant colors, sharp focus, 8k uhd, photorealistic"
    ),
    "lifestyle": (
        "lifestyle photography, natural golden hour light, warm tones, "
        "authentic candid feel, instagram aesthetic, sharp focus, 8k"
    ),
    "minimal": (
        "minimalist composition, clean background, soft natural lighting, "
        "modern aesthetic, professional photography, sharp focus, 8k"
    ),
    "dramatic": (
        "dramatic cinematic lighting, moody dark atmosphere, "
        "high contrast shadows, epic wide composition, 8k uhd, photorealistic"
    ),
}


class ImageGenerator:

    WIDTH  = 1080
    HEIGHT = 1920

    def __init__(self, config: Dict):
        self.config          = config
        self.logger          = logging.getLogger(__name__)
        self.output_dir      = Path(config.get('output_dir', 'outputs/images'))
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.replicate_token = config.get('replicate_api_token', '').strip()
        self.style_preset    = config.get('style_preset', 'cinematic')
        self.use_replicate   = bool(self.replicate_token)

        if self.use_replicate:
            self.logger.info(f"Image backend: Flux.1-schnell via Replicate | style: {self.style_preset}")
        else:
            self.logger.warning("No replicate_api_token — using enhanced placeholder mode.")

    # ------------------------------------------------------------------ #
    # Public                                                               #
    # ------------------------------------------------------------------ #

    def generate(self, prompt: str, scene_id: int, run_id: str) -> str:
        if self.use_replicate:
            try:
                return self._flux_replicate(prompt, scene_id, run_id)
            except Exception as e:
                self.logger.warning(f"Replicate failed scene {scene_id}: {e}")
        return self.generate_placeholder(prompt, scene_id, run_id)

    def generate_placeholder(self, narration: str, scene_id: int, run_id: str) -> str:
        img  = self._gradient_bg(scene_id)
        img  = self._vignette(img)
        img  = self._text_card(img, narration, scene_id)
        path = self.output_dir / f"{run_id}_scene_{scene_id}.png"
        img.save(str(path), 'PNG')
        return str(path)

    # ------------------------------------------------------------------ #
    # Flux.1-schnell via Replicate                                         #
    # ------------------------------------------------------------------ #

    def _flux_replicate(self, prompt: str, scene_id: int, run_id: str) -> str:
        style   = STYLE_PRESETS.get(self.style_preset, STYLE_PRESETS['cinematic'])
        full_p  = f"{self._clean(prompt)}, {style}"
        headers = {
            "Authorization": f"Token {self.replicate_token}",
            "Content-Type":  "application/json",
        }

        # Flux.1-schnell — fastest Flux model, excellent quality, no GPU needed
        resp = requests.post(
            "https://api.replicate.com/v1/models/black-forest-labs/flux-schnell/predictions",
            headers=headers,
            json={"input": {
                "prompt":              full_p,
                "width":               self.WIDTH,
                "height":              self.HEIGHT,
                "num_outputs":         1,
                "num_inference_steps": 4,     # schnell is optimized for 4 steps
                "output_format":       "png",
                "output_quality":      95,
                "go_fast":             True,
            }},
            timeout=30,
        )
        resp.raise_for_status()
        pred_id  = resp.json()["id"]
        poll_url = f"https://api.replicate.com/v1/predictions/{pred_id}"

        for _ in range(24):           # 24 × 5s = 2 min max
            time.sleep(5)
            r    = requests.get(poll_url, headers=headers, timeout=10)
            r.raise_for_status()
            data = r.json()
            if data["status"] == "succeeded":
                return self._download(data["output"][0], scene_id, run_id)
            if data["status"] == "failed":
                raise RuntimeError(f"Replicate: {data.get('error', 'unknown')}")

        raise RuntimeError("Replicate timed out (2 min)")

    def _download(self, url: str, scene_id: int, run_id: str) -> str:
        r   = requests.get(url, timeout=60)
        r.raise_for_status()
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        img = self._post_process(img)
        p   = self.output_dir / f"{run_id}_scene_{scene_id}.png"
        img.save(str(p), 'PNG')
        self.logger.info(f"Flux image saved: scene {scene_id}")
        return str(p)

    # ------------------------------------------------------------------ #
    # Post-processing                                                      #
    # ------------------------------------------------------------------ #

    def _post_process(self, img: Image.Image) -> Image.Image:
        img = ImageEnhance.Contrast(img).enhance(1.06)
        img = ImageEnhance.Color(img).enhance(1.10)
        img = ImageEnhance.Sharpness(img).enhance(1.12)
        img = self._vignette(img)
        return img

    def _vignette(self, img: Image.Image) -> Image.Image:
        w, h  = img.size
        mask  = Image.new('L', (w, h), 255)
        draw  = ImageDraw.Draw(mask)
        for i in range(80):
            ratio = i / 80
            val   = int(255 * ratio ** 0.6)
            m     = int((1 - ratio) * min(w, h) * 0.52)
            draw.ellipse([m, m, w - m, h - m], fill=val)
        mask  = mask.filter(ImageFilter.GaussianBlur(w // 10))
        black = Image.new('RGB', (w, h), (0, 0, 0))
        return Image.composite(black, img, mask)

    # ------------------------------------------------------------------ #
    # Placeholder                                                          #
    # ------------------------------------------------------------------ #

    _GRADIENTS = [
        ((10, 8,  28),  (45, 40, 95)),
        ((8,  20, 50),  (18, 70, 110)),
        ((35, 8,  8),   (90, 25, 25)),
        ((8,  30, 15),  (18, 75, 45)),
        ((28, 15, 4),   (80, 50, 8)),
        ((4,  15, 35),  (12, 45, 85)),
    ]

    def _gradient_bg(self, scene_id: int) -> Image.Image:
        top, bot = self._GRADIENTS[scene_id % len(self._GRADIENTS)]
        img      = Image.new('RGB', (self.WIDTH, self.HEIGHT))
        draw     = ImageDraw.Draw(img)
        for y in range(self.HEIGHT):
            t = y / self.HEIGHT
            r = int(top[0] + (bot[0] - top[0]) * t)
            g = int(top[1] + (bot[1] - top[1]) * t)
            b = int(top[2] + (bot[2] - top[2]) * t)
            draw.line([(0, y), (self.WIDTH, y)], fill=(r, g, b))
        return img

    def _text_card(self, img: Image.Image, narration: str, scene_id: int) -> Image.Image:
        draw    = ImageDraw.Draw(img)
        w, h    = img.size
        f_large = self._font(72)
        f_small = self._font(36)

        draw.text((60, 80), f"SCENE {scene_id}", font=f_small, fill=(200, 200, 200))

        lines  = self._wrap(narration, 26)
        line_h = 96
        block  = len(lines) * line_h
        y0     = (h - block) // 2
        pad    = 70

        card  = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        cdraw = ImageDraw.Draw(card)
        cdraw.rectangle([(60, y0 - pad), (w - 60, y0 + block + pad)], fill=(0, 0, 0, 150))
        img   = Image.alpha_composite(img.convert('RGBA'), card).convert('RGB')
        draw  = ImageDraw.Draw(img)

        for i, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=f_large)
            tw   = bbox[2] - bbox[0]
            x    = (w - tw) // 2
            y    = y0 + i * line_h
            draw.text((x + 3, y + 3), line, font=f_large, fill=(0, 0, 0, 160))
            draw.text((x, y),         line, font=f_large, fill=(255, 255, 255))

        draw.text((60, h - 110), "[ PREVIEW — add Replicate key for real images ]",
                  font=f_small, fill=(255, 80, 80))
        return img

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _font(self, size: int):
        for fp in [
            "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/calibrib.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]:
            if Path(fp).exists():
                try:
                    return ImageFont.truetype(fp, size)
                except Exception:
                    continue
        return ImageFont.load_default()

    def _clean(self, prompt: str) -> str:
        for old, new in [("beautiful","stunning"),("amazing","breathtaking"),
                         ("awesome","impressive"),("nice","elegant")]:
            prompt = prompt.replace(old, new)
        return prompt.strip()

    def _wrap(self, text: str, width: int) -> list:
        words, lines, cur = text.split(), [], []
        for w in words:
            cur.append(w)
            if len(' '.join(cur)) > width:
                cur.pop(); lines.append(' '.join(cur)); cur = [w]
        if cur:
            lines.append(' '.join(cur))
        return lines
