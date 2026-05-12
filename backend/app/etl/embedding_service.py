"""
Embedding 生成服务

使用 Qwen API 生成文本的向量表示。
支持批量生成和单条生成。
"""

import logging
from typing import Optional

import httpx

from app.core.llm import get_qwen_config

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Embedding 生成服务"""

    def __init__(self):
        cfg = get_qwen_config()
        self.api_key = cfg["api_key"]
        self.base_url = cfg["base_url"]
        self.model = cfg["model"]

    async def generate(self, text: str) -> Optional[list[float]]:
        """
        生成单条文本的 embedding

        Args:
            text: 输入文本

        Returns:
            向量列表，失败返回 None
        """
        if not text or not text.strip():
            return None

        # 截断过长的文本
        text = text[:2000]

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/embeddings",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model,
                        "input": text,
                    },
                )

                if response.status_code != 200:
                    logger.error(f"Embedding API 错误: {response.status_code} - {response.text}")
                    return None

                data = response.json()
                embedding = data.get("data", [{}])[0].get("embedding")

                if not embedding:
                    logger.error(f"Embedding 为空: {data}")
                    return None

                return embedding

        except Exception as e:
            logger.error(f"生成 embedding 失败: {e}")
            return None

    async def generate_batch(self, texts: list[str]) -> list[Optional[list[float]]]:
        """
        批量生成 embedding

        Args:
            texts: 文本列表

        Returns:
            向量列表，与输入文本一一对应
        """
        if not texts:
            return []

        # 截断过长的文本
        truncated_texts = [t[:2000] if t else "" for t in texts]

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.base_url}/embeddings",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model,
                        "input": truncated_texts,
                    },
                )

                if response.status_code != 200:
                    logger.error(f"Embedding API 错误: {response.status_code} - {response.text}")
                    return [None] * len(texts)

                data = response.json()
                embeddings_data = data.get("data", [])

                # 按索引排序
                embeddings = [None] * len(texts)
                for item in embeddings_data:
                    index = item.get("index", 0)
                    embedding = item.get("embedding")
                    if index < len(texts):
                        embeddings[index] = embedding

                return embeddings

        except Exception as e:
            logger.error(f"批量生成 embedding 失败: {e}")
            return [None] * len(texts)


# 全局单例
_embedding_service: Optional[EmbeddingService] = None


def get_embedding_service() -> EmbeddingService:
    """获取 embedding 服务单例"""
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service


async def generate_embedding(text: str) -> Optional[list[float]]:
    """
    便捷函数：生成单条文本的 embedding

    Args:
        text: 输入文本

    Returns:
        向量列表
    """
    service = get_embedding_service()
    return await service.generate(text)
