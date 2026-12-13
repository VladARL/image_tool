#!/usr/bin/env python3
"""
Image Resizer & Compressor CLI Tool
Зависимости: только Pillow (pip install Pillow)
Совместимость: Python 3.10+

Установка библотеки pip install Pillow

Запуск программы python image_tool.py --path ~/Downloads --height 500 --width 500 --compress 50%

"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps, UnidentifiedImageError

# ---------------------------------------------------------------------------
# КОНФИГУРАЦИЯ
# ---------------------------------------------------------------------------
SUPPORTED_EXTENSIONS = {".gif", ".jpeg", ".jpg", ".bmp", ".png"}

# Логирование: терминал + файл
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("image_tool.log", encoding="utf-8")
    ]
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ---------------------------------------------------------------------------
def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Массовое пропорциональное уменьшение изображений с опциональным сжатием."
    )
    parser.add_argument("--path", type=str, required=True, help="Путь к папке с изображениями.")
    parser.add_argument("--height", type=int, required=True, help="Целевая высота (px).")
    parser.add_argument("--width", type=int, required=True, help="Целевая ширина (px).")
    parser.add_argument(
        "--compress",
        type=str,
        default=None,
        help="Степень сжатия (напр. '50' или '50%%'). Если не указан, качество сохраняется исходным."
    )
    args = parser.parse_args()

    if args.height <= 0 or args.width <= 0:
        parser.error("Параметры --height и --width должны быть > 0.")
    return args


def parse_compress_value(compress_str: Optional[str]) -> Optional[int]:
    """Преобразует '50'/'50%' в int 1-100. Возвращает None, если флаг не задан."""
    if compress_str is None:
        return None
    clean = compress_str.replace("%", "").strip()
    try:
        q = int(clean)
        if not 1 <= q <= 100:
            logger.warning("Значение --compress вне 1-100. Используется 50.")
            return 50
        return q
    except ValueError:
        logger.error(f"Неверный формат --compress: '{compress_str}'. Сжатие отключено.")
        return None


def collect_images(src_dir: Path) -> list[Path]:
    """Возвращает отсортированный список изображений в директории."""
    images = [
        f for f in src_dir.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    ]
    # Детерминированный порядок (лексикографический, без учета регистра)
    images.sort(key=lambda x: x.name.lower())
    return images


# ---------------------------------------------------------------------------
# ЯДРО ПРОГРАММЫ
# ---------------------------------------------------------------------------
def process_images(args: argparse.Namespace) -> None:
    src_dir = Path(args.path).expanduser().resolve()

    if not src_dir.is_dir():
        logger.error(f"Папка не найдена: {src_dir}")
        sys.exit(1)

    images = collect_images(src_dir)
    if not images:
        logger.warning("Поддерживаемые изображения (.gif, .jpeg, .jpg, .bmp, .png) не найдены.")
        sys.exit(0)

    target_h, target_w = args.height, args.width
    quality = parse_compress_value(args.compress)
    out_dir = src_dir / "resized_output"
    out_dir.mkdir(exist_ok=True)
    logger.info(f"Результаты сохраняются в: {out_dir}")

    # Маппинг расширения -> формат Pillow
    EXT_TO_FORMAT = {
        ".jpg": "JPEG", ".jpeg": "JPEG",
        ".png": "PNG",
        ".gif": "GIF",
        ".bmp": "BMP"
    }

    for img_path in images:
        try:
            with Image.open(img_path) as img:
                # Применяем EXIF-ориентацию к пикселям и убираем Orientation-тег
                img = ImageOps.exif_transpose(img)
                orig_w, orig_h = img.size
                logger.info(f"Чтение: {img_path.name} | Размер: {orig_w}x{orig_h} | Режим: {img.mode}")

                # 3. Пропуск, если картинка меньше целевых размеров
                if orig_w < target_w or orig_h < target_h:
                    msg = f"Пропуск {img_path.name}: размер ({orig_w}x{orig_h}) < ({target_w}x{target_h})"
                    logger.warning(msg)
                    print(f"[WARN] {msg}")
                    continue

                # 4. Пропорциональное уменьшение (без обрезки)
                scale = min(target_w / orig_w, target_h / orig_h)
                new_w, new_h = int(orig_w * scale), int(orig_h * scale)
                resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

                # Определяем формат сохранения по расширению исходника
                ext = img_path.suffix.lower()
                save_format = EXT_TO_FORMAT.get(ext)
                if not save_format:
                    logger.error(f"Неизвестный формат для сохранения: {ext}")
                    continue

                # Приводим режим цвета к совместимому с целевым форматом
                if save_format == "JPEG":
                    if resized.mode in ("RGBA", "LA", "P"):
                        resized = resized.convert("RGB")
                    save_kwargs = {"quality": quality, "optimize": True} if quality else {"optimize": True}
                elif save_format == "PNG":
                    # PNG сохраняет прозрачность. Сжатие маппится в compress_level (0-9)
                    comp = max(0, min(9, 9 - (quality // 10))) if quality else 6
                    save_kwargs = {"compress_level": comp, "optimize": True}
                else:
                    # GIF и BMP игнорируют параметры качества в стандартном API Pillow
                    save_kwargs = {}

                out_path = out_dir / img_path.name
                resized.save(out_path, format=save_format, **save_kwargs)

                logger.info(f"Сохранено: {out_path.name} | {new_w}x{new_h} | Формат: {save_format}")
                print(f"[OK] {img_path.name} -> {out_path.name} ({new_w}x{new_h})")

        except UnidentifiedImageError:
            logger.error(f"Файл повреждён или не является изображением: {img_path.name}")
            print(f"[ERROR] Битый файл: {img_path.name}")
        except Exception as e:
            logger.error(f"Критическая ошибка {img_path.name}: {e}")
            print(f"[ERROR] Ошибка: {img_path.name} -> {e}")


# ---------------------------------------------------------------------------
# ENTRY POINT
# ---------------------------------------------------------------------------
def main() -> None:
    args = parse_arguments()
    logger.info(f"Старт: path={args.path}, h={args.height}, w={args.width}, compress={args.compress}")
    process_images(args)
    logger.info("✅ Обработка завершена успешно.")
    print("[INFO] ✅ Готово.")


if __name__ == "__main__":
    main()
