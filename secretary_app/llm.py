import logging
import time

import ollama

logger = logging.getLogger(__name__)


def ask_ai(model_name, system_setting, user_prompt):
    """Ollama API を呼び出してテキストを生成する"""
    start = time.monotonic()
    response = ollama.chat(
        model=model_name,
        messages=[
            {"role": "system", "content": system_setting},
            {"role": "user", "content": user_prompt},
        ],
    )
    elapsed = time.monotonic() - start
    logger.info("LLM生成完了: model=%s elapsed=%.1fs", model_name, elapsed)
    return response["message"]["content"]
