"""
应用配置管理

该文件使用 Pydantic-settings 库来管理应用的配置。
它从 .env 文件中加载环境变量，并将其映射到一个类型安全的 Settings 对象中。
这种方法有助于将配置与代码分离，提高安全性和可维护性。
"""

# 导入第三方库
import logging
from pydantic_settings import BaseSettings
from functools import lru_cache
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# 加载 .env 文件，override=True 确保 .env 的值覆盖系统环境变量
load_dotenv(override=True)


class Settings(BaseSettings):
    """
    应用配置类，定义了所有需要从环境变量加载的配置项。
    Pydantic-settings 会自动读取 .env 文件并填充这些字段。
    """

    # --- 通用 LLM 配置 ---
    LLM_PROVIDER: str = "deepseek"  # 模型提供商: deepseek / openai / gemini / claude

    # --- DeepSeek LLM 配置 ---
    DEEPSEEK_API_KEY: str = ""  # DeepSeek 服务的 API 密钥
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"  # DeepSeek 服务的 API 地址
    DEEPSEEK_MODEL_ID: str = "deepseek-chat"  # 使用的 DeepSeek 模型 ID

    # --- OpenAI LLM 配置 ---
    OPENAI_API_KEY: str = ""  # OpenAI 服务的 API 密钥
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"  # OpenAI 服务的 API 地址
    OPENAI_MODEL_ID: str = "gpt-4o"  # 使用的 OpenAI 模型 ID

    # --- Gemini LLM 配置 ---
    GEMINI_API_KEY: str = ""  # Google Gemini 服务的 API 密钥
    GEMINI_MODEL_ID: str = "gemini-2.0-flash"  # 使用的 Gemini 模型 ID

    # --- Claude LLM 配置 ---
    ANTHROPIC_API_KEY: str = ""  # Anthropic Claude 服务的 API 密钥
    ANTHROPIC_BASE_URL: str = "https://api.anthropic.com"  # Anthropic 服务的 API 地址
    ANTHROPIC_MODEL_ID: str = "claude-sonnet-4-20250514"  # 使用的 Claude 模型 ID

    # --- Qwen Embedding (文本嵌入模型) 配置 ---
    QWEN_API_KEY: str  # 阿里云通义千问服务的 API 密钥
    QWEN_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"  # 通义千问服务的 API 地址
    QWEN_MODEL_ID: str = "qwen3.6-plus"  # 使用的通义千问模型 ID

    # --- PostgreSQL 数据库配置 ---
    DB_USER: str  # 数据库用户名
    DB_PASSWORD: str  # 数据库密码
    DB_HOST: str = "192.168.159.131"  # 数据库主机地址
    DB_PORT: str = "5432"  # 数据库端口
    DB_NAME: str = "ownerai_db"  # 数据库名称

    @property
    def database_url(self) -> str:
        """
        动态生成异步 PostgreSQL 数据库连接字符串。
        
        Returns:
            str: 格式化的数据库连接 URL。
        """
        return (
            f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    # Pydantic-settings 的模型配置
    model_config = {
        "env_file": ".env",  # 指定环境变量文件的名称
        "env_file_encoding": "utf-8"  # 指定文件编码
    }


@lru_cache
def get_settings() -> Settings:
    """
    获取应用配置实例的函数。

    使用 @lru_cache 装饰器进行缓存，这意味着 Settings 对象只会被创建一次，
    后续的调用将直接返回缓存的实例，从而避免了重复读取 .env 文件和创建对象的开销。

    Returns:
        Settings: 应用配置的单例对象。
    """
    logger.info("正在加载应用配置...")
    return Settings()
