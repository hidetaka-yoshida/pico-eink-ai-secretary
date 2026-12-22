import json
from pathlib import Path
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = BASE_DIR / "config.json"
DEFAULT_PROMPT_DIR = BASE_DIR / "prompts"
DEFAULT_OUTPUT_DIR = Path("/var/www/html/eink")
DEFAULT_FONT_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def load_config(config_path=None):
    """config.json を読み込み、未指定のパス設定にデフォルト値を補う"""
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as f:
        config = json.load(f)

    config.setdefault("prompt_dir", str(DEFAULT_PROMPT_DIR))
    config.setdefault("output_dir", str(DEFAULT_OUTPUT_DIR))
    config.setdefault("font_path", DEFAULT_FONT_PATH)
    config.setdefault("raw_filename", "display.raw")
    config.setdefault("bmp_filename", "display.bmp")
    return config
