"""
统一 LLM 实例管理

通过 BaseLLM 抽象基类统一各模型提供商的接口，支持：
- DeepSeek（OpenAI 兼容）
- OpenAI
- Google Gemini
- Anthropic Claude

所有 provider 统一提供 ainvoke（非流式）和 astream（流式）接口。
通过 .env 中的 LLM_PROVIDER 切换模型，无需改代码。
"""

from abc import ABC, abstractmethod
from functools import lru_cache
from typing import AsyncIterator, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.core.config import get_settings


class BaseLLM(ABC):
    """LLM 抽象基类，定义统一的调用接口"""

    def __init__(
        self,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        request_timeout: int = 300,
        max_retries: int = 3,
    ):
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.request_timeout = request_timeout
        self.max_retries = max_retries
        self._client = self._create_client()

    @abstractmethod
    def _create_client(self):
        """子类实现：创建底层 LangChain ChatModel 客户端"""
        pass

    async def ainvoke(self, messages: list) -> AIMessage:
        """非流式调用，返回完整响应"""
        return await self._client.ainvoke(messages)

    async def astream(self, messages: list) -> AsyncIterator[str]:
        """流式调用，逐 token yield 文本内容"""
        async for chunk in self._client.astream(messages):
            if chunk.content:
                yield chunk.content


class DeepSeekLLM(BaseLLM):
    """DeepSeek 模型（OpenAI 兼容接口）"""

    def _create_client(self):
        from langchain_openai import ChatOpenAI
        s = get_settings()
        return ChatOpenAI(
            api_key=s.DEEPSEEK_API_KEY,
            base_url=s.DEEPSEEK_BASE_URL,
            model=s.DEEPSEEK_MODEL_ID,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            request_timeout=self.request_timeout,
            max_retries=self.max_retries,
        )


class OpenAILLM(BaseLLM):
    """OpenAI 模型"""

    def _create_client(self):
        from langchain_openai import ChatOpenAI
        s = get_settings()
        return ChatOpenAI(
            api_key=s.OPENAI_API_KEY,
            base_url=s.OPENAI_BASE_URL,
            model=s.OPENAI_MODEL_ID,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            request_timeout=self.request_timeout,
            max_retries=self.max_retries,
        )


class GeminiLLM(BaseLLM):
    """Google Gemini 模型"""

    def _create_client(self):
        from langchain_google_genai import ChatGoogleGenerativeAI
        s = get_settings()
        return ChatGoogleGenerativeAI(
            google_api_key=s.GEMINI_API_KEY,
            model=s.GEMINI_MODEL_ID,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=self.request_timeout,
            max_retries=self.max_retries,
        )


class ClaudeLLM(BaseLLM):
    """Anthropic Claude 模型（兼容不支持 system 参数的代理）"""

    def _create_client(self):
        from langchain_anthropic import ChatAnthropic
        s = get_settings()
        return ChatAnthropic(
            api_key=s.ANTHROPIC_API_KEY,
            model=s.ANTHROPIC_MODEL_ID,
            base_url=s.ANTHROPIC_BASE_URL,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=self.request_timeout,
            max_retries=self.max_retries,
            stream_usage=False,
        )

    @staticmethod
    def _convert_messages(messages: list) -> list:
        """将 SystemMessage 转为 HumanMessage，兼容不支持 system 参数的代理"""
        converted = []
        for msg in messages:
            if isinstance(msg, SystemMessage):
                converted.append(HumanMessage(content=f"[System Instructions]\n{msg.content}"))
            else:
                converted.append(msg)
        return converted

    async def ainvoke(self, messages: list) -> AIMessage:
        return await self._client.ainvoke(self._convert_messages(messages))

    async def astream(self, messages: list) -> AsyncIterator[str]:
        async for chunk in self._client.astream(self._convert_messages(messages)):
            if chunk.content:
                yield chunk.content


# ── Provider 映射 ──
_PROVIDERS = {
    "deepseek": DeepSeekLLM,
    "openai": OpenAILLM,
    "gemini": GeminiLLM,
    "claude": ClaudeLLM,
}


@lru_cache
def create_llm(
    provider: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 2048,
    request_timeout: int = 300,
) -> BaseLLM:
    """
    LLM 工厂函数（带缓存）。

    Args:
        provider: 模型提供商，为 None 时读取 .env 中的 LLM_PROVIDER
        temperature: 温度参数
        max_tokens: 最大输出 token 数
        request_timeout: 请求超时时间（秒）

    Returns:
        BaseLLM 实例
    """
    if provider is None:
        provider = get_settings().LLM_PROVIDER

    provider = provider.lower()
    if provider not in _PROVIDERS:
        raise ValueError(
            f"不支持的 LLM provider: {provider}，"
            f"可选: {', '.join(_PROVIDERS.keys())}"
        )

    cls = _PROVIDERS[provider]
    return cls(
        temperature=temperature,
        max_tokens=max_tokens,
        request_timeout=request_timeout,
    )


# ── Embedding 配置（保持不变）──
def get_qwen_config() -> dict:
    """获取 Qwen Embedding 配置"""
    s = get_settings()
    return {
        "api_key": s.QWEN_API_KEY,
        "base_url": s.QWEN_BASE_URL,
        "model": s.QWEN_MODEL_ID,
    }
