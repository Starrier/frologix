from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)


def create_checkpointer():
    """LangGraph 状态：优先 Redis（多副本），失败回退 MemorySaver。"""
    # 开源学习默认 MemorySaver；多副本生产再开 Redis
    enabled = os.getenv("LANGGRAPH_CHECKPOINT_REDIS", "false").lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
    if enabled:
        try:
            from langgraph.checkpoint.redis import RedisSaver

            url = os.getenv("LANGGRAPH_REDIS_URL", "").strip()
            if not url:
                host = os.getenv("REDIS_HOST", "localhost")
                port = os.getenv("REDIS_PORT", "6379")
                db = os.getenv("REDIS_DB", "0")
                password = os.getenv("REDIS_PASSWORD", "").strip()
                if password:
                    url = f"redis://:{password}@{host}:{port}/{db}"
                else:
                    url = f"redis://{host}:{port}/{db}"
            saver = RedisSaver.from_conn_string(url)
            saver.setup()
            logger.info("LangGraph checkpointer: RedisSaver")
            return saver, "redis"
        except Exception as exc:
            logger.warning("RedisSaver 不可用，回退 MemorySaver: %s", exc)

    from langgraph.checkpoint.memory import MemorySaver

    logger.info("LangGraph checkpointer: MemorySaver")
    return MemorySaver(), "memory"
