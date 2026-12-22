import logging
import random
from pathlib import Path

logger = logging.getLogger(__name__)


def parse_persona_text(content):
    """--- 区切りのペルソナテキストをヘッダー設定と本文に分解する"""
    parts = content.split("---", 1)
    config = {}

    if len(parts) == 2:
        settings_section, prompt_body = parts
        for line in settings_section.strip().splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip()
            if value.isdigit():
                value = int(value)
            config[key] = value
        config["prompt"] = prompt_body.strip()
    else:
        config["prompt"] = content.strip()

    return config


def load_persona(prompt_dir, preferred_persona=None, use_random=True):
    """promptsフォルダ内の.txtファイルからペルソナ設定を読み込む"""
    prompt_path = Path(prompt_dir)
    files = sorted(f for f in prompt_path.iterdir() if f.is_file() and f.suffix == ".txt")

    if not files:
        raise FileNotFoundError(f"{prompt_path} 内にペルソナファイル(.txt)が見つかりません。")

    selected_file = None
    if not use_random and preferred_persona:
        candidate = prompt_path / preferred_persona
        if candidate.is_file():
            selected_file = candidate

    if selected_file is None:
        selected_file = random.choice(files)

    logger.info("今日のペルソナ: %s", selected_file.name)
    content = selected_file.read_text(encoding="utf-8")
    return parse_persona_text(content)
