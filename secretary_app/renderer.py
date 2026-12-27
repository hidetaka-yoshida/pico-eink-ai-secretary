import logging
import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

EINK_WIDTH = 400
EINK_HEIGHT = 300


def extract_text_body(raw_text):
    """<text_body>...</text_body> タグ内の本文を抽出する（閉じタグ欠落にも対応）"""
    match = re.search(r"<text_body>(.*?)</text_body>", raw_text, re.DOTALL)
    if match:
        return match.group(1).strip()

    # 閉じタグが欠落している場合は開きタグ以降を採用する
    if "<text_body>" in raw_text:
        return raw_text.split("<text_body>", 1)[1].replace("</text_body>", "").strip()

    return raw_text.replace("</text_body>", "").strip()


def wrap_text_by_pixel_width(text, draw, font, max_width):
    """ピクセル幅ベースで日本語・英数字混在テキストを折り返す"""
    wrapped_lines = []
    for raw_line in text.split("\n"):
        if raw_line == "":
            wrapped_lines.append("")
            continue

        current_line = ""
        for ch in raw_line:
            candidate = current_line + ch
            if current_line and draw.textlength(candidate, font=font) > max_width:
                wrapped_lines.append(current_line)
                current_line = ch
            else:
                current_line = candidate

        if current_line:
            wrapped_lines.append(current_line)

    return wrapped_lines


def _atomic_write_bytes(target_path, data):
    """一時ファイル経由でアトミックに書き込む"""
    target = Path(target_path)
    tmp_path = target.with_name(f".{target.name}.tmp")
    with tmp_path.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, target)


def create_eink_image(
    raw_text,
    output_path="/var/www/html/eink/display.raw",
    bmp_path=None,
    font_path="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    font_size=18,
    line_spacing=6,
    margin_x=20,
    margin_y=20,
):
    """テキストを400x300の1bit RAWデータ(15000バイト)とBMPへ変換して保存する"""
    content = extract_text_body(raw_text)

    image = Image.new("L", (EINK_WIDTH, EINK_HEIGHT), 255)
    draw = ImageDraw.Draw(image)

    try:
        font = ImageFont.truetype(font_path, font_size)
    except Exception as e:
        logger.warning("フォント読み込み失敗(%s): %s / デフォルトフォントを使用", font_path, e)
        font = ImageFont.load_default()

    max_text_width = EINK_WIDTH - (margin_x * 2)
    wrapped_lines = wrap_text_by_pixel_width(content, draw, font, max_text_width)

    # フォントサイズと行間から描画可能な最大行数を自動算出
    available_height = EINK_HEIGHT - (margin_y * 2)
    line_step = max(1, font_size + line_spacing)
    max_lines = max(1, (available_height + line_spacing) // line_step)

    if len(wrapped_lines) > max_lines:
        display_lines = wrapped_lines[:max_lines]
        if len(display_lines[-1]) > 1:
            display_lines[-1] = display_lines[-1][:-1] + "…"
    else:
        display_lines = wrapped_lines

    formatted_text = "\n".join(display_lines)
    draw.multiline_text((margin_x, margin_y), formatted_text, font=font, fill=0, spacing=line_spacing)

    # 厳密な1bit化（ディザなし）
    image = image.point(lambda p: 0 if p < 128 else 255)
    image = image.convert("1", dither=Image.NONE)

    raw_target = Path(output_path)
    raw_target.parent.mkdir(parents=True, exist_ok=True)

    bmp_target = Path(bmp_path) if bmp_path else raw_target.with_suffix(".bmp")
    tmp_bmp = bmp_target.with_name(f".{bmp_target.name}.tmp")
    image.save(tmp_bmp, format="BMP")
    os.replace(tmp_bmp, bmp_target)

    raw_data = image.tobytes()
    _atomic_write_bytes(raw_target, raw_data)
    logger.info("RAW書き込み完了: %d バイト (%s)", len(raw_data), raw_target)
    return raw_data
