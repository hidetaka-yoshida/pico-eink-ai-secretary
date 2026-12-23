import logging
from datetime import datetime
from pathlib import Path

from secretary_app.config import JST, load_config
from secretary_app.llm import ask_ai
from secretary_app.persona import load_persona
from secretary_app.prompts_builder import (
    build_afternoon_prompt,
    build_morning_prompt,
    build_night_prompt,
    format_today,
    judge_time_slot,
)
from secretary_app.renderer import create_eink_image


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger(__name__)

    now = datetime.now(JST)
    today_label = format_today(now)
    config = load_config()

    model_name = config["model_name"]
    default_key = config["default_location"]
    current_loc_name = config["locations"][default_key]["name"]

    persona_config = load_persona(
        config["prompt_dir"],
        preferred_persona=config.get("persona"),
        use_random=config.get("use_random_persona", True),
    )
    persona_prompt = persona_config["prompt"]

    mode = judge_time_slot(now)
    logger.info("--- %s / Running Mode: %s ---", today_label, mode)
    if mode == "morning":
        user_prompt = build_morning_prompt(config, current_loc_name, now=now)
    elif mode == "afternoon":
        user_prompt = build_afternoon_prompt(config, current_loc_name, now=now)
    else:
        user_prompt = build_night_prompt(config, current_loc_name, now=now)

    system_setting = f"""
{persona_prompt}
<ルール>
要約: 出力全体を6行以内にまとめること。
形式: <text_body>タグで囲むこと。Markdown不可。
"""

    report = ask_ai(
        model_name,
        system_setting,
        user_prompt,
        timeout_sec=config.get("llm_timeout_sec", 1800),
        max_tokens=config.get("llm_max_tokens", 512),
    )

    print(report)

    output_dir = Path(config["output_dir"])
    raw_path = output_dir / config["raw_filename"]
    bmp_path = output_dir / config["bmp_filename"]

    f_path = persona_config.get("font_path", config["font_path"])
    f_size = persona_config.get("font_size", 18)
    l_space = persona_config.get("line_spacing", 6)

    create_eink_image(
        report,
        output_path=str(raw_path),
        bmp_path=str(bmp_path),
        font_path=f_path,
        font_size=f_size,
        line_spacing=l_space,
    )
    logger.info("--- Create E-ink Report Succeeded ---")


if __name__ == "__main__":
    main()
