import logging
import time

import ollama

logger = logging.getLogger(__name__)


def ask_ai(model_name, system_setting, user_prompt, timeout_sec=1800, max_tokens=512):
    """Ollama API をタイムアウト・生成上限付きで呼び出す"""
    logger.info(
        "LLM生成開始: model=%s timeout=%ss max_tokens=%d",
        model_name,
        timeout_sec,
        max_tokens,
    )
    start = time.monotonic()
    client = ollama.Client(timeout=timeout_sec)
    response = client.chat(
        model=model_name,
        messages=[
            {"role": "system", "content": system_setting},
            {"role": "user", "content": user_prompt},
        ],
        options={"num_predict": max_tokens},
    )
    elapsed = time.monotonic() - start
    logger.info("LLM生成完了: model=%s elapsed=%.1fs", model_name, elapsed)
    return response["message"]["content"]
