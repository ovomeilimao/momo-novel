"""Embedding service — uses Qwen embedding model via OpenAI-compatible API."""

import logging
import httpx
from app.core.llm import get_qwen_config

logger = logging.getLogger(__name__)

_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=30.0)
    return _client


async def close_client():
    """关闭全局 httpx 客户端，在应用关闭时调用"""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def get_embedding(text: str) -> list[float] | None:
    """Generate a 1024-dim embedding for the given text using Qwen.
    Returns None on failure instead of raising."""
    cfg = get_qwen_config()
    client = _get_client()
    try:
        response = await client.post(
            f"{cfg['base_url']}/embeddings",
            headers={"Authorization": f"Bearer {cfg['api_key']}"},
            json={
                "model": cfg["model"],
                "input": text,
                "dimensions": 1024,
            },
        )
        response.raise_for_status()
        data = response.json()
        return data["data"][0]["embedding"]
    except Exception as e:
        logger.error("get_embedding failed: %s", e, exc_info=True)
        return None


async def get_embeddings_batch(texts: list[str]) -> list[list[float]]:
    """Batch embedding for multiple texts. Returns empty list on failure."""
    if not texts:
        return []
    cfg = get_qwen_config()
    client = _get_client()
    try:
        response = await client.post(
            f"{cfg['base_url']}/embeddings",
            headers={"Authorization": f"Bearer {cfg['api_key']}"},
            json={
                "model": cfg["model"],
                "input": texts,
                "dimensions": 1024,
            },
        )
        response.raise_for_status()
        data = response.json()
        return [item["embedding"] for item in sorted(data["data"], key=lambda x: x["index"])]
    except Exception as e:
        logger.error("get_embeddings_batch failed for %d texts: %s", len(texts), e, exc_info=True)
        return []
