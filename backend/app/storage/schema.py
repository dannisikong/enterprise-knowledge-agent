from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    BigInteger,
    Identity,
    MetaData,
    Float,
    String,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData()

sessions = Table(
    "sessions", metadata,
    Column("id", String, primary_key=True),
    Column("token_hash", String, nullable=False, unique=True),
    Column("created_at", Text, nullable=False),
    Column("last_seen_at", Text, nullable=False),
    Column("expires_at", Text, nullable=False),
)
Index("idx_sessions_expires_at", sessions.c.expires_at)

documents = Table(
    "documents", metadata,
    Column("id", String, primary_key=True),
    Column("filename", String, nullable=False),
    Column("content_type", String, nullable=False),
    Column("size", Integer, nullable=False),
    Column("status", String, nullable=False),
    Column("extracted_text", Text, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("session_id", String),
    Column("embedding_status", String, nullable=False, server_default="pending"),
    Column("embedding_error", Text),
)
Index("idx_documents_session_id", documents.c.session_id)

document_chunks = Table(
    "document_chunks", metadata,
    Column("id", String, primary_key=True),
    Column("document_id", String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
    Column("chunk_index", Integer, nullable=False),
    Column("content", Text, nullable=False),
    Column("embedding", Text),
    Column("created_at", Text, nullable=False),
)
Index("idx_chunks_document_id", document_chunks.c.document_id)

conversations = Table(
    "conversations", metadata,
    Column("id", String, primary_key=True),
    Column("session_id", String, nullable=False),
    Column("title", String, nullable=False, server_default="新对话"),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
)
Index("idx_conversations_session_updated", conversations.c.session_id, conversations.c.updated_at)

messages = Table(
    "messages", metadata,
    Column("id", String, primary_key=True),
    Column("sequence_id", BigInteger, Identity(), unique=True),
    Column("conversation_id", String, nullable=False),
    Column("role", String, nullable=False),
    Column("content", Text, nullable=False),
    Column("sources_json", Text, nullable=False, server_default="[]"),
    Column("created_at", Text, nullable=False),
    CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
)
Index("idx_messages_conversation_created", messages.c.conversation_id, messages.c.created_at)

conversation_memory = Table(
    "conversation_memory", metadata,
    Column("conversation_id", String, primary_key=True),
    Column("summary", Text, nullable=False, server_default=""),
    Column("last_summarized_rowid", BigInteger, nullable=False, server_default="0"),
    Column("updated_at", Text, nullable=False),
)

request_traces = Table(
    "request_traces", metadata,
    Column("trace_id", String, primary_key=True),
    Column("session_id", String, nullable=False),
    Column("conversation_id", String),
    Column("endpoint", String, nullable=False),
    Column("status", String, nullable=False),
    Column("requested_mode", String),
    Column("effective_mode", String),
    Column("fallback_reason", Text),
    Column("reranker_status", String),
    Column("result_count", Integer, nullable=False, server_default="0"),
    Column("retrieved_chunks_json", Text, nullable=False, server_default="[]"),
    Column("model_name", String),
    Column("retrieval_duration_ms", Float),
    Column("model_duration_ms", Float),
    Column("first_token_ms", Float),
    Column("total_duration_ms", Float, nullable=False, server_default="0"),
    Column("input_chars", Integer, nullable=False, server_default="0"),
    Column("output_chars", Integer, nullable=False, server_default="0"),
    Column("prompt_tokens", Integer),
    Column("completion_tokens", Integer),
    Column("error_type", String),
    Column("diagnostics_json", Text, nullable=False, server_default="{}"),
    Column("question", Text),
    Column("answer", Text),
    Column("sources_json", Text, nullable=False, server_default="[]"),
    Column("diagnostic_chunks_json", Text, nullable=False, server_default="[]"),
    Column("created_at", Text, nullable=False),
)
Index("idx_request_traces_session_created", request_traces.c.session_id, request_traces.c.created_at.desc())
Index("idx_request_traces_session_status", request_traces.c.session_id, request_traces.c.status, request_traces.c.created_at.desc())

trace_feedback = Table(
    "trace_feedback", metadata,
    Column("id", String, primary_key=True),
    Column("trace_id", String, nullable=False),
    Column("session_id", String, nullable=False),
    Column("rating", String, nullable=False),
    Column("comment", Text),
    Column("created_at", Text, nullable=False),
    CheckConstraint("rating IN ('correct', 'incorrect', 'retrieval_issue', 'citation_issue')", name="ck_trace_feedback_rating"),
    UniqueConstraint("trace_id", "session_id", name="uq_trace_feedback_trace_session"),
)

admin_sessions = Table(
    "admin_sessions", metadata,
    Column("token_hash", String, primary_key=True),
    Column("csrf_hash", String, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("expires_at", Text, nullable=False),
)

admin_audit_logs = Table(
    "admin_audit_logs", metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("action", String, nullable=False),
    Column("client_ip", String),
    Column("created_at", Text, nullable=False),
)
Index("idx_admin_audit_created", admin_audit_logs.c.created_at.desc())
