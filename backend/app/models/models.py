"""
数据库模型定义

该文件使用 SQLAlchemy ORM 定义了应用所需的所有数据库表结构。
每个类代表一个数据库表，类中的属性对应表的列。
这些模型是应用数据持久化的基础。
"""

# 导入标准库
import uuid
from datetime import datetime, timezone

# 导入 SQLAlchemy 相关库
from sqlalchemy import Column, String, Text, Integer, DateTime, ForeignKey, Index


def _utcnow():
    """返回 UTC 时间（naive datetime），替代已废弃的 datetime.utcnow()"""
    return datetime.now(timezone.utc).replace(tzinfo=None)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import DeclarativeBase, relationship

# 导入 pgvector 扩展，用于支持向量数据类型
from pgvector.sqlalchemy import Vector


# 定义所有模型类的基类
class Base(DeclarativeBase):
    pass


class Novel(Base):
    """小说模型，代表一部小说的核心信息。"""
    __tablename__ = "novels"

    # --- 表的列定义 ---
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # 主键，使用 UUID
    title = Column(String(255), nullable=False)  # 小说标题，不能为空
    description = Column(Text, default="")  # 小说简介
    genre = Column(String(100), default="")  # 小说类型
    style_guide = Column(Text, default="")  # 写作风格指南
    created_at = Column(DateTime, default=_utcnow)  # 创建时间
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)  # 更新时间

    # --- 表之间的关系定义 ---
    # cascade="all, delete-orphan" 表示当一个 Novel 对象被删除时，
    # 所有与之关联的 settings, characters, chapters 等对象也会被一并删除。
    settings = relationship("NovelSetting", back_populates="novel", cascade="all, delete-orphan")
    characters = relationship("Character", back_populates="novel", cascade="all, delete-orphan")
    chapters = relationship("Chapter", back_populates="novel", cascade="all, delete-orphan")
    events = relationship("Event", back_populates="novel", cascade="all, delete-orphan")
    foreshadowings = relationship("Foreshadowing", back_populates="novel", cascade="all, delete-orphan")
    facts = relationship("NovelFact", back_populates="novel", cascade="all, delete-orphan")
    context_snapshots = relationship("ContextSnapshot", back_populates="novel", cascade="all, delete-orphan")
    blueprints = relationship("NovelBlueprint", back_populates="novel", cascade="all, delete-orphan")
    architect_conversations = relationship("ArchitectConversation", back_populates="novel", cascade="all, delete-orphan")


class NovelSetting(Base):
    """世界观设定模型，存储小说的各种背景设定。"""
    __tablename__ = "novel_settings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    novel_id = Column(UUID(as_uuid=True), ForeignKey("novels.id", ondelete="CASCADE"), nullable=False, index=True)  # 外键，关联到 novels 表
    category = Column(String(100), nullable=False)  # 设定类别，如：地理, 魔法体系, 历史, 社会
    content = Column(Text, nullable=False)  # 设定的具体内容
    embedding = Column(Vector(1024))  # 内容的向量表示，用于相似度搜索
    priority = Column(Integer, default=0)  # 优先级，用于排序
    created_at = Column(DateTime, default=_utcnow)

    # 与 Novel 模型建立双向关系
    novel = relationship("Novel", back_populates="settings")


class Character(Base):
    """角色模型，存储角色的详细信息。"""
    __tablename__ = "characters"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    novel_id = Column(UUID(as_uuid=True), ForeignKey("novels.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)  # 角色名称
    base_identity = Column(Text, nullable=False)  # 角色的核心设定（通常不改变）
    current_state = Column(Text, default="")       # 角色的当前状态（会随剧情发展而更新）
    state_embedding = Column(Vector(1024))  # 当前状态的向量表示
    metadata_ = Column("metadata", JSONB, default=dict)  # 存储额外信息的 JSON 字段
    last_updated_chapter = Column(Integer, default=0)  # 角色状态最后更新时所在的章节号
    created_at = Column(DateTime, default=_utcnow)

    novel = relationship("Novel", back_populates="characters")


class Chapter(Base):
    """章节模型，存储每个章节的内容和摘要。"""
    __tablename__ = "chapters"
    __table_args__ = (
        Index("ix_chapters_novel_chapter_no", "novel_id", "chapter_no"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    novel_id = Column(UUID(as_uuid=True), ForeignKey("novels.id", ondelete="CASCADE"), nullable=False, index=True)
    chapter_no = Column(Integer, nullable=False)  # 章节序号
    title = Column(String(255), default="")  # 章节标题
    summary = Column(Text, default="")  # 章节摘要
    summary_embedding = Column(Vector(1024))  # 摘要的向量表示
    content = Column(Text, default="")  # 章节正文
    status = Column(String(20), default="DRAFT")  # 章节状态，如：DRAFT (草稿), APPROVED (已批准)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    novel = relationship("Novel", back_populates="chapters")
    events = relationship("Event", back_populates="chapter", cascade="all, delete-orphan")


class Event(Base):
    """事件模型，记录章节中发生的关键事件。"""
    __tablename__ = "events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    novel_id = Column(UUID(as_uuid=True), ForeignKey("novels.id", ondelete="CASCADE"), nullable=False, index=True)
    chapter_id = Column(UUID(as_uuid=True), ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False, index=True) # 关联到章节
    sequence = Column(Integer, default=0)  # 事件在章节内的发生顺序
    summary = Column(Text, nullable=False)  # 事件摘要
    embedding = Column(Vector(1024))  # 事件摘要的向量表示
    impact_level = Column(Integer, default=0)  # 事件的重要性评级
    created_at = Column(DateTime, default=_utcnow)

    novel = relationship("Novel", back_populates="events")
    chapter = relationship("Chapter", back_populates="events")


class Foreshadowing(Base):
    """伏笔模型，用于追踪和管理剧情中的伏笔。"""
    __tablename__ = "foreshadowings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    novel_id = Column(UUID(as_uuid=True), ForeignKey("novels.id", ondelete="CASCADE"), nullable=False, index=True)
    content = Column(Text, nullable=False)  # 伏笔的具体内容
    embedding = Column(Vector(1024))  # 伏笔内容的向量表示
    status = Column(String(20), default="PLANTED", index=True)  # 伏笔状态: PLANTED(已埋下), IN_PROGRESS(进行中), RESOLVED(已解开)
    resolution_result = Column(Text, default="")  # 伏笔解开时的结果描述
    planted_event_id = Column(UUID(as_uuid=True), ForeignKey("events.id", ondelete="SET NULL"), nullable=True) # 埋下伏笔的事件
    resolved_event_id = Column(UUID(as_uuid=True), ForeignKey("events.id", ondelete="SET NULL"), nullable=True) # 解开伏笔的事件
    priority = Column(Integer, default=0)  # 伏笔的优先级
    created_at = Column(DateTime, default=_utcnow)

    novel = relationship("Novel", back_populates="foreshadowings")
    # 由于有两个外键都指向 Event, 需要用 foreign_keys 参数明确指定关系
    planted_event = relationship("Event", foreign_keys=[planted_event_id])
    resolved_event = relationship("Event", foreign_keys=[resolved_event_id])


class NovelFact(Base):
    """数值事实模型，记录小说中出现的关键数值，用于保持一致性。"""
    __tablename__ = "novel_facts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    novel_id = Column(UUID(as_uuid=True), ForeignKey("novels.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(50), nullable=False)       # 物价/距离/年龄/数量/时间/其他
    item = Column(String(200), nullable=False)           # 事实名称，如 "米价"、"王家村到县城距离"
    value = Column(String(500), nullable=False)          # 数值，如 "三文钱一斤"、"三十里路"
    source_chapter = Column(Integer, nullable=False)     # 来源章节号
    created_at = Column(DateTime, default=_utcnow)

    novel = relationship("Novel", back_populates="facts")


class ContextSnapshot(Base):
    """上下文快照模型，用于在长篇写作中防止 AI 遗忘关键信息。"""
    __tablename__ = "context_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    novel_id = Column(UUID(as_uuid=True), ForeignKey("novels.id", ondelete="CASCADE"), nullable=False, index=True)
    chapter_no = Column(Integer, nullable=False)  # 快照创建时对应的章节号
    context = Column(JSONB, nullable=False)  # 存储当时的完整上下文信息，格式为 JSON
    created_at = Column(DateTime, default=_utcnow)

    novel = relationship("Novel", back_populates="context_snapshots")


class NovelBlueprint(Base):
    """小说蓝图模型，存储 NovelArchitect Agent 生成的小说总纲。"""
    __tablename__ = "novel_blueprints"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    novel_id = Column(UUID(as_uuid=True), ForeignKey("novels.id", ondelete="CASCADE"), nullable=False, index=True)
    blueprint = Column(JSONB, nullable=False)  # 完整蓝图结构（世界观、人设、主线大纲等）
    version = Column(Integer, default=1)  # 版本号，每次更新 +1
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    novel = relationship("Novel", back_populates="blueprints")


class ArchitectConversation(Base):
    """NovelArchitect 对话历史模型，存储用户与 Agent 的对话记录。"""
    __tablename__ = "architect_conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    novel_id = Column(UUID(as_uuid=True), ForeignKey("novels.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # "user" / "assistant"
    content = Column(Text, nullable=False)  # 消息内容
    created_at = Column(DateTime, default=_utcnow)

    novel = relationship("Novel", back_populates="architect_conversations")
