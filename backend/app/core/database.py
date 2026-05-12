"""
数据库连接与会话管理

该文件负责初始化数据库连接，并提供一个用于 FastAPI 依赖注入的
数据库会话 (session) 生成器。它使用 SQLAlchemy 的异步 API 来
处理数据库操作，与 FastAPI 的异步特性保持一致。
"""

# 导入 SQLAlchemy 异步支持库
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

# 导入应用配置获取函数
from app.core.config import get_settings

# 获取应用的配置实例
settings = get_settings()

# 创建异步数据库引擎
# - settings.database_url: 从配置中获取数据库连接字符串。
# - echo=False: 设置为 True 可以打印所有执行的 SQL 语句，便于调试，生产环境通常关闭。
# - pool_size=10: 连接池中的常备连接数。
# - max_overflow=20: 连接池中允许的额外临时连接数。
engine = create_async_engine(
    settings.database_url, 
    echo=False, 
    pool_size=10, 
    max_overflow=20
)

# 创建一个异步会话的工厂 (session maker)
# - bind=engine: 将会话工厂绑定到上面创建的引擎。
# - class_=AsyncSession: 指定使用异步会话。
# - expire_on_commit=False: 防止在提交事务后，对象实例过期。这在 FastAPI 中很常见，
#   因为我们可能在提交后仍然需要访问对象的数据。
AsyncSessionLocal = async_sessionmaker(
    engine, 
    class_=AsyncSession, 
    expire_on_commit=False
)


async def get_db() -> AsyncSession:
    """
    FastAPI 依赖注入函数，用于获取数据库会话。

    这个异步生成器为每个 API 请求创建一个新的数据库会话，并在请求处理完毕后
    自动关闭它。这种模式确保了数据库连接的正确管理。

    Yields:
        AsyncSession: 一个可用的 SQLAlchemy 异步会话实例。
    """
    async with AsyncSessionLocal() as session:
        # 使用 'async with' 语句确保会话在使用后被正确关闭
        yield session
