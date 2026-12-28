"""Обробка фото товарів для ZARTY SHOP: опційне видалення фону (rembg) + чистий білий фон #FFFFFF."""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

try:
    from PIL import Image, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


class ProductImageProcessor:
    """Нормалізує фото товарів на чистий білий фон (#FFFFFF) для акуратної вітрини."""

    def __init__(
        self,
        *,
        remove_bg: bool = False,
        rembg_model: str = "u2net",
        white_canvas: bool = True,
        canvas_size: Tuple[int, int] = (1000, 1250),
        padding_ratio: float = 0.08,
        jpeg_quality: int = 92,
    ) -> None:
        self.remove_bg = remove_bg
        self.rembg_model = rembg_model
        self.white_canvas = white_canvas
        self.canvas_size = canvas_size
        self.padding_ratio = padding_ratio
        self.jpeg_quality = jpeg_quality
        self._rembg_session = None

        if self.remove_bg:
            if not HAS_PIL:
                raise RuntimeError("Для --remove-bg необхідно встановити Pillow: pip install Pillow")
            try:
                from rembg import new_session, remove  # noqa: F401
            except ImportError as exc:
                raise RuntimeError(
                    "Для автоматичного очищення фону (--remove-bg) встановіть бібліотеки:\n"
                    "  pip install -r import_script/requirements.txt"
                ) from exc
            logger.info("Ініціалізація моделі rembg (%s)...", self.rembg_model)
            self._rembg_session = new_session(self.rembg_model)

    def process_image(self, src_path: Path, dst_path: Path) -> Path:
        """Обробляє одне зображення та повертає шлях збереженого файлу."""
        dst_path.parent.mkdir(parents=True, exist_ok=True)

        # Якщо Pillow недоступний і remove_bg вимкнено — акуратно копіюємо оригінал
        if not HAS_PIL:
            final_dst = dst_path.with_suffix(src_path.suffix.lower() or ".jpg")
            shutil.copy2(src_path, final_dst)
            return final_dst

        with Image.open(src_path) as raw_img:
            img = ImageOps.exif_transpose(raw_img)

            if self.remove_bg:
                img = self._strip_background(img)

            if self.white_canvas or self.remove_bg:
                composed = self._place_on_white_canvas(img)
                final_dst = dst_path.with_suffix(".jpg")
                composed.save(final_dst, format="JPEG", quality=self.jpeg_quality, optimize=True)
                return final_dst

            # Без канвасу — зберігаємо у чистому RGB JPEG
            rgb = img.convert("RGB")
            final_dst = dst_path.with_suffix(".jpg")
            rgb.save(final_dst, format="JPEG", quality=self.jpeg_quality, optimize=True)
            return final_dst

    def _strip_background(self, img: "Image.Image") -> "Image.Image":
        from rembg import remove

        rgba = img.convert("RGBA")
        cutout = remove(rgba, session=self._rembg_session)
        if not isinstance(cutout, Image.Image):
            from io import BytesIO

            cutout = Image.open(BytesIO(cutout)).convert("RGBA")

        # Обрізаємо порожні прозорі краї, щоб одяг займав однаковий простір на всіх картках
        alpha = cutout.getchannel("A")
        bbox = alpha.getbbox()
        if bbox:
            cutout = cutout.crop(bbox)
        return cutout

    def _place_on_white_canvas(self, img: "Image.Image") -> "Image.Image":
        canvas_w, canvas_h = self.canvas_size
        pad_x = int(canvas_w * self.padding_ratio)
        pad_y = int(canvas_h * self.padding_ratio)
        max_w = max(1, canvas_w - pad_x * 2)
        max_h = max(1, canvas_h - pad_y * 2)

        rgba = img.convert("RGBA")
        scale = min(max_w / rgba.width, max_h / rgba.height)
        new_w = max(1, int(round(rgba.width * scale)))
        new_h = max(1, int(round(rgba.height * scale)))

        resized = rgba.resize((new_w, new_h), Image.Resampling.LANCZOS)

        # Чистий білий студійний фон #FFFFFF
        canvas = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
        offset_x = (canvas_w - new_w) // 2
        offset_y = (canvas_h - new_h) // 2
        canvas.paste(resized, (offset_x, offset_y), mask=resized.getchannel("A"))
        return canvas
