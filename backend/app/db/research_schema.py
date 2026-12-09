from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)

from app.db.models import Base

papers = Table("papers", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("title", String(500), nullable=False),
    Column("doi", String(255), nullable=True, unique=True),
    Column("authors", JSON, nullable=False),
    Column("year", Integer, nullable=True),
    Column("licence", String(120), nullable=True),
    Column("access_status", String(24), server_default="unknown", nullable=False),
    Column("open_access_url", String(2048), nullable=True),
    CheckConstraint("access_status IN ('unknown','metadata_only','open_access','restricted')", name="ck_paper_access"),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False)
)

paper_identifiers = Table("paper_identifiers", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("paper_id", Uuid, ForeignKey('papers.id', ondelete='CASCADE'), nullable=False),
    Column("provider", String(40), nullable=False),
    Column("identifier", String(500), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint('provider', 'identifier')
)
Index("ix_paper_identifiers_0", paper_identifiers.c.paper_id)

workspace_papers = Table("workspace_papers", Base.metadata,
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True),
    Column("identifier", String(64), primary_key=True),
    Column("title", String(500), nullable=False),
    Column("authors", JSON, nullable=False),
    Column("year", Integer, nullable=True),
    Column("doi", String(255), nullable=True),
)

chunks = Table("chunks", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("document_id", Uuid, nullable=False),
    Column("version", Integer, nullable=False),
    Column("ordinal", Integer, nullable=False),
    Column("page_start", Integer, nullable=False),
    Column("page_end", Integer, nullable=False),
    Column("section", String(500), nullable=True),
    Column("parser_version", String(120), nullable=True),
    Column("embedding_version", String(120), nullable=True),
    Column("text", Text, nullable=False),
    Column("content_hash", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "document_id"], ["documents.workspace_id", "documents.id"], ondelete="CASCADE"),
    UniqueConstraint('workspace_id', 'document_id', 'version', 'ordinal'),
    CheckConstraint('version > 0', name="ck_chunks_0"),
    CheckConstraint('ordinal >= 0', name="ck_chunks_1"),
    CheckConstraint('page_start > 0 AND page_end >= page_start', name="ck_chunks_2")
)
Index("ix_chunks_0", chunks.c.workspace_id)
Index("ix_chunks_1", chunks.c.workspace_id, chunks.c.document_id)

ingestion_jobs = Table("ingestion_jobs", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("document_id", Uuid, nullable=False),
    Column("state", String(24), nullable=False),
    Column("attempts", Integer, server_default="0", nullable=False),
    Column("retry_at", DateTime(timezone=True), nullable=True),
    Column("progress", Integer, server_default="0", nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "document_id"], ["documents.workspace_id", "documents.id"], ondelete="CASCADE"),
    CheckConstraint('attempts >= 0', name="ck_ingestion_jobs_0"),
    CheckConstraint('progress BETWEEN 0 AND 100', name="ck_ingestion_jobs_1"),
    CheckConstraint("state IN ('queued','running','retrying','succeeded','failed','cancelled')", name="ck_ingestion_state")
)
Index("ix_ingestion_jobs_0", ingestion_jobs.c.workspace_id)
Index("ix_ingestion_jobs_1", ingestion_jobs.c.workspace_id, ingestion_jobs.c.document_id)
Index("ix_ingestion_jobs_2", ingestion_jobs.c.state, ingestion_jobs.c.retry_at)

conversations = Table("conversations", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("user_id", Uuid, nullable=False),
    Column("title", String(500), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "user_id"], ["memberships.workspace_id", "memberships.user_id"], ondelete="CASCADE")
)
Index("ix_conversations_0", conversations.c.workspace_id)
Index("ix_conversations_1", conversations.c.workspace_id, conversations.c.user_id)

messages = Table("messages", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("conversation_id", Uuid, nullable=False),
    Column("role", String(16), nullable=False),
    Column("content", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "conversation_id"], ["conversations.workspace_id", "conversations.id"], ondelete="CASCADE"),
    CheckConstraint("role IN ('user','assistant','system')", name="ck_messages_0")
)
Index("ix_messages_0", messages.c.workspace_id)
Index("ix_messages_1", messages.c.workspace_id, messages.c.conversation_id)
Index("ix_messages_2", messages.c.workspace_id, messages.c.conversation_id, messages.c.created_at)

citations = Table("citations", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("message_id", Uuid, nullable=False),
    Column("chunk_id", Uuid, nullable=False),
    Column("passage", Text, nullable=False),
    Column("page", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "message_id"], ["messages.workspace_id", "messages.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(["workspace_id", "chunk_id"], ["chunks.workspace_id", "chunks.id"], ondelete="CASCADE"),
    CheckConstraint('page > 0', name="ck_citations_0")
)
Index("ix_citations_0", citations.c.workspace_id)
Index("ix_citations_1", citations.c.workspace_id, citations.c.message_id)
Index("ix_citations_2", citations.c.workspace_id, citations.c.chunk_id)

research_jobs = Table("research_jobs", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("user_id", Uuid, nullable=False),
    Column("objective", Text, nullable=False),
    Column("state", String(24), nullable=False),
    Column("budget", JSON, nullable=False),
    Column("attempts", Integer, server_default="0", nullable=False),
    Column("progress", Integer, server_default="0", nullable=False),
    Column("retry_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "user_id"], ["memberships.workspace_id", "memberships.user_id"], ondelete="CASCADE"),
    CheckConstraint("attempts >= 0", name="ck_research_attempts"),
    CheckConstraint("progress BETWEEN 0 AND 100", name="ck_research_progress"),
    CheckConstraint("state IN ('queued','running','retrying','awaiting_approval','succeeded','failed','cancelled')", name="ck_research_state")
)
Index("ix_research_jobs_0", research_jobs.c.workspace_id)
Index("ix_research_jobs_1", research_jobs.c.workspace_id, research_jobs.c.user_id)
Index("ix_research_jobs_2", research_jobs.c.state, research_jobs.c.retry_at)

research_job_events = Table("research_job_events", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("job_id", Uuid, nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("payload", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "job_id"], ["research_jobs.workspace_id", "research_jobs.id"], ondelete="CASCADE"),
    UniqueConstraint('workspace_id', 'job_id', 'sequence'),
    CheckConstraint('sequence >= 0', name="ck_research_job_events_0")
)
Index("ix_research_job_events_0", research_job_events.c.workspace_id)
Index("ix_research_job_events_1", research_job_events.c.workspace_id, research_job_events.c.job_id)

reports = Table("reports", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("job_id", Uuid, nullable=False),
    Column("title", String(500), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "job_id"], ["research_jobs.workspace_id", "research_jobs.id"], ondelete="CASCADE")
)
Index("ix_reports_0", reports.c.workspace_id)
Index("ix_reports_1", reports.c.workspace_id, reports.c.job_id)

report_revisions = Table("report_revisions", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("report_id", Uuid, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("content", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "report_id"], ["reports.workspace_id", "reports.id"], ondelete="CASCADE"),
    UniqueConstraint('workspace_id', 'report_id', 'revision'),
    CheckConstraint('revision > 0', name="ck_report_revisions_0")
)
Index("ix_report_revisions_0", report_revisions.c.workspace_id)
Index("ix_report_revisions_1", report_revisions.c.workspace_id, report_revisions.c.report_id)

evidence_claims = Table("evidence_claims", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("message_id", Uuid, nullable=True),
    Column("report_revision_id", Uuid, nullable=True),
    Column("claim", Text, nullable=False),
    Column("status", String(24), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "message_id"], ["messages.workspace_id", "messages.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(["workspace_id", "report_revision_id"], ["report_revisions.workspace_id", "report_revisions.id"], ondelete="CASCADE"),
    CheckConstraint('(message_id IS NULL) <> (report_revision_id IS NULL)', name="ck_evidence_claims_0"),
    CheckConstraint("status IN ('supported','partial','unsupported','conflicting')", name="ck_evidence_claims_1")
)
Index("ix_evidence_claims_0", evidence_claims.c.workspace_id)
Index("ix_evidence_claims_1", evidence_claims.c.workspace_id, evidence_claims.c.message_id)
Index("ix_evidence_claims_2", evidence_claims.c.workspace_id, evidence_claims.c.report_revision_id)

claim_evidence = Table("claim_evidence", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("claim_id", Uuid, nullable=False),
    Column("chunk_id", Uuid, nullable=False),
    Column("passage", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "claim_id"], ["evidence_claims.workspace_id", "evidence_claims.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(["workspace_id", "chunk_id"], ["chunks.workspace_id", "chunks.id"], ondelete="CASCADE"),
    UniqueConstraint('workspace_id', 'claim_id', 'chunk_id')
)
Index("ix_claim_evidence_0", claim_evidence.c.workspace_id)
Index("ix_claim_evidence_1", claim_evidence.c.workspace_id, claim_evidence.c.claim_id)
Index("ix_claim_evidence_2", claim_evidence.c.workspace_id, claim_evidence.c.chunk_id)

evaluation_runs = Table("evaluation_runs", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("dataset", String(255), nullable=False),
    Column("config", JSON, nullable=False),
    Column("metrics", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id")
)
Index("ix_evaluation_runs_0", evaluation_runs.c.workspace_id)

collections = Table("collections", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("name", String(120), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    UniqueConstraint('workspace_id', 'name')
)
Index("ix_collections_0", collections.c.workspace_id)

tags = Table("tags", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("name", String(120), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    UniqueConstraint('workspace_id', 'name')
)
Index("ix_tags_0", tags.c.workspace_id)

collection_documents = Table("collection_documents", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("collection_id", Uuid, nullable=False),
    Column("document_id", Uuid, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "collection_id"], ["collections.workspace_id", "collections.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(["workspace_id", "document_id"], ["documents.workspace_id", "documents.id"], ondelete="CASCADE"),
    UniqueConstraint('workspace_id', 'collection_id', 'document_id')
)
Index("ix_collection_documents_0", collection_documents.c.workspace_id)
Index("ix_collection_documents_1", collection_documents.c.workspace_id, collection_documents.c.collection_id)
Index("ix_collection_documents_2", collection_documents.c.workspace_id, collection_documents.c.document_id)

document_tags = Table("document_tags", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("tag_id", Uuid, nullable=False),
    Column("document_id", Uuid, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    ForeignKeyConstraint(["workspace_id", "tag_id"], ["tags.workspace_id", "tags.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(["workspace_id", "document_id"], ["documents.workspace_id", "documents.id"], ondelete="CASCADE"),
    UniqueConstraint('workspace_id', 'tag_id', 'document_id')
)
Index("ix_document_tags_0", document_tags.c.workspace_id)
Index("ix_document_tags_1", document_tags.c.workspace_id, document_tags.c.tag_id)
Index("ix_document_tags_2", document_tags.c.workspace_id, document_tags.c.document_id)

workspace_settings = Table("workspace_settings", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("settings", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id"),
    UniqueConstraint('workspace_id')
)
Index("ix_workspace_settings_0", workspace_settings.c.workspace_id)

audit_events = Table("audit_events", Base.metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
    Column("actor_id", Uuid, ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
    Column("action", String(80), nullable=False),
    Column("resource_id", Uuid, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("workspace_id", "id")
)
Index("ix_audit_events_0", audit_events.c.workspace_id)
