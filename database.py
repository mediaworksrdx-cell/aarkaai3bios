"""
AARKAAI Backend – Database Models & Engine (SQLAlchemy)

Production-ready with connection pooling and stale connection detection.
"""
import re
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import declarative_base, sessionmaker

from config import DB_URL, IS_PRODUCTION

# ─── Engine & Session ─────────────────────────────────────────────────────────

_engine_kwargs = {
    "echo": False,
    "pool_pre_ping": True,          # Detect stale connections before use
    "pool_recycle": 3600,           # Recycle connections every hour
}

# SQLite-specific settings
if DB_URL.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # PostgreSQL / MySQL connection pool settings
    _engine_kwargs["pool_size"] = 10
    _engine_kwargs["max_overflow"] = 20

engine = create_engine(DB_URL, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


# Enable WAL mode for SQLite (better concurrent read performance)
if DB_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ─── Models ───────────────────────────────────────────────────────────────────


class UserAccount(Base):
    """Registered users for the AARKAAI platform."""
    __tablename__ = "users"

    id = Column(String(128), primary_key=True)  # UUID
    email = Column(String(256), unique=True, index=True, nullable=False)
    password_hash = Column(String(256), nullable=False)
    name = Column(String(128), nullable=True)
    is_active = Column(Integer, default=1)  # 1 for active, 0 for disabled
    role = Column(String(32), default="user", nullable=False)  # "user" | "admin"
    created_at = Column(DateTime, default=_utcnow)


class ConversationHistory(Base):
    """Every prompt / response pair."""

    __tablename__ = "conversation_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), nullable=False, index=True)
    session_id = Column(String(64), nullable=False, default="default", index=True)
    query = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    intent = Column(String(64), default="general")
    confidence = Column(Float, default=0.0)
    source = Column(String(64), default="aarkaa-3b")  # e.g. "finance", "rag", "web"
    timestamp = Column(DateTime, default=_utcnow)


class PersonalChat(Base):
    """Per-user chat messages for context window."""

    __tablename__ = "personal_chats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), nullable=False, index=True)
    session_id = Column(String(64), nullable=False, default="default", index=True)
    message = Column(Text, nullable=False)
    role = Column(String(16), nullable=False)  # "user" | "assistant"
    timestamp = Column(DateTime, default=_utcnow)


class UserMemory(Base):
    """Key-value store for user preferences and facts."""

    __tablename__ = "user_memory"
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_user_memory_user_key"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), nullable=False, index=True)
    key = Column(String(256), nullable=False)
    value = Column(Text, nullable=False)
    category = Column(String(64), default="general")
    timestamp = Column(DateTime, default=_utcnow)


class KnowledgeEntry(Base):
    """Learned knowledge with embeddings for RAG."""

    __tablename__ = "knowledge_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), nullable=True, index=True)
    topic = Column(String(256), nullable=False)
    content = Column(Text, nullable=False)
    embedding = Column(LargeBinary, nullable=True)  # 384-dim float32 blob
    source = Column(String(64), default="auto_learn")
    timestamp = Column(DateTime, default=_utcnow)


class UserKnowledgeProfile(Base):
    """Per-user profile tracking interests and expertise."""

    __tablename__ = "user_knowledge_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), nullable=False, unique=True, index=True)
    interests = Column(Text, default="")  # JSON-encoded list
    expertise_areas = Column(Text, default="")  # JSON-encoded list
    interaction_count = Column(Integer, default=0)
    last_updated = Column(DateTime, default=_utcnow)


class RLHFFeedback(Base):
    """Reinforcement Learning from Human Feedback data."""

    __tablename__ = "rlhf_feedback"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(Integer, ForeignKey("conversation_history.id"), nullable=True)
    user_id = Column(String(128), nullable=False, index=True)
    rating = Column(Integer, nullable=False)  # e.g., 1 for positive, -1 for negative
    correction = Column(Text, nullable=True)  # explicit text correction
    timestamp = Column(DateTime, default=_utcnow)


class TaskGoal(Base):
    """Persistent task goals for autonomous execution (Agent state tracking)."""
    
    __tablename__ = "task_goals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), nullable=False, index=True)
    session_id = Column(String(64), nullable=False, default="default")
    goal_text = Column(Text, nullable=False)
    task_dag = Column(Text, nullable=False)        # JSON string storing task status, parameters, deps, risk levels
    scratchpad = Column(Text, default="{}")        # JSON string for multi-level working memory facts/assumptions
    status = Column(String(32), default="pending")  # pending/running/completed/failed/paused (for approval gate)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class PortfolioHolding(Base):
    """User portfolio holdings."""
    __tablename__ = "portfolio_holdings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), nullable=False, index=True)
    symbol = Column(String(32), nullable=False)
    quantity = Column(Float, nullable=False)
    avg_price = Column(Float, nullable=False)
    added_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class WatchlistItem(Base):
    """User watchlist items."""
    __tablename__ = "watchlist_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), nullable=False, index=True)
    symbol = Column(String(32), nullable=False)
    added_at = Column(DateTime, default=_utcnow)


class MarketAlert(Base):
    """User market alerts."""
    __tablename__ = "market_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), nullable=False, index=True)
    symbol = Column(String(32), nullable=False)
    condition = Column(String(32), nullable=False)  # 'above', 'below', 'crosses_above', 'crosses_below', 'pct_change'
    threshold = Column(Float, nullable=False)
    is_active = Column(Integer, default=1)  # SQLite doesn't have native Boolean
    triggered_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    notes = Column(String(256), nullable=True)


class UserSettings(Base):
    """Per-user preferences for model selection, response style, and UI configuration."""
    __tablename__ = "user_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(128), ForeignKey("users.id"), unique=True, nullable=False, index=True)
    default_model = Column(String(64), default="aarkaa-7b")
    response_style = Column(String(32), default="balanced")  # concise | balanced | detailed | professional
    theme = Column(String(16), default="dark")               # dark | light | auto
    language = Column(String(8), default="en")               # ISO 639-1
    streaming_enabled = Column(Integer, default=1)            # 1 = True, 0 = False (SQLite compat)
    reasoning_depth = Column(String(16), default="balanced")  # fast | balanced | deep | low | medium | high
    # Extended settings (added to match full API contract and MongoDB schema)
    about_you = Column(Text, nullable=True)                              # User role / industry profile
    system_directives = Column(Text, nullable=True)                      # Account-wide system prompt
    extended_thinking = Column(Integer, default=1)                       # 1 = True (SQLite compat)
    thinking_budget = Column(Integer, default=4096)                      # Max thinking tokens
    web_search_enabled = Column(Integer, default=1)                      # 1 = True
    deep_research_enabled = Column(Integer, default=1)                   # 1 = True
    market_data_enabled = Column(Integer, default=1)                     # 1 = True
    connected_apps = Column(Text, default="{}")                          # JSON-encoded connected apps map
    # UI preference fields (synced from frontend settings modal)
    density = Column(String(16), default="comfortable")                   # compact | comfortable
    enter_to_send = Column(Integer, default=1)                            # 1 = True (SQLite compat)
    show_timestamps = Column(Integer, default=1)                          # 1 = True
    incognito_chat = Column(Integer, default=0)                           # 0 = False
    two_factor_enabled = Column(Integer, default=0)                       # 0 = False
    email_alerts = Column(Integer, default=1)                             # 1 = True
    security_alerts = Column(Integer, default=1)                          # 1 = True
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


# ─── Helpers ──────────────────────────────────────────────────────────────────


def init_db() -> None:
    """Create all tables if they don't exist."""
    try:
        import modules.subscription  # noqa: F401
    except Exception:
        pass
    Base.metadata.create_all(bind=engine)
    # Safe column migration for connected_apps and UI preference fields on existing databases
    # NOTE: SQLAlchemy text() does not support parameterised DDL identifiers (column names,
    # types). The values below are a hardcoded allowlist — never sourced from user input.
    _SAFE_COL_NAME = re.compile(r"^[a-z_]+$")
    _SAFE_COL_TYPE = re.compile(r"^[A-Z()0-9 ]+$")
    _migration_columns = [
        ("connected_apps", "TEXT", "'{}'"),
        ("density", "VARCHAR(16)", "'comfortable'"),
        ("enter_to_send", "INTEGER", "1"),
        ("show_timestamps", "INTEGER", "1"),
        ("incognito_chat", "INTEGER", "0"),
        ("two_factor_enabled", "INTEGER", "0"),
        ("email_alerts", "INTEGER", "1"),
        ("security_alerts", "INTEGER", "1"),
    ]
    try:
        from sqlalchemy import text
        with engine.connect() as conn:
            for col_name, col_type, col_default in _migration_columns:
                # Validate against allowlist patterns before building DDL
                if not _SAFE_COL_NAME.match(col_name):
                    raise ValueError(f"Unsafe column name rejected: {col_name}")
                if not _SAFE_COL_TYPE.match(col_type):
                    raise ValueError(f"Unsafe column type rejected: {col_type}")
                try:
                    stmt = f"ALTER TABLE user_settings ADD COLUMN {col_name} {col_type} DEFAULT {col_default}"
                    conn.execute(text(stmt))
                except Exception:
                    pass  # Column already exists
            conn.commit()
    except Exception:
        pass


def get_session():
    """Yield a DB session (for FastAPI dependency injection)."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
