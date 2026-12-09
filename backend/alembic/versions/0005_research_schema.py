"""Research relational schema with tenant-bound references."""
from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)

from alembic import op

revision = "0005_research_schema"
down_revision = "0004_auth_rate_windows"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("papers",
        Column("id", Uuid, primary_key=True),
        Column("title", String(500), nullable=False),
        Column("doi", String(255), nullable=True, unique=True),
        Column("authors", JSON, nullable=False),
        Column("year", Integer, nullable=True),
        Column("licence", String(120), nullable=True),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False)
    )
    op.create_table("paper_identifiers",
        Column("id", Uuid, primary_key=True),
        Column("paper_id", Uuid, ForeignKey('papers.id', ondelete='CASCADE'), nullable=False),
        Column("provider", String(40), nullable=False),
        Column("identifier", String(500), nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint('provider', 'identifier')
    )
    op.create_index("ix_paper_identifiers_0", "paper_identifiers", ['paper_id'])
    op.create_table("chunks",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("document_id", Uuid, nullable=False),
        Column("version", Integer, nullable=False),
        Column("ordinal", Integer, nullable=False),
        Column("page_start", Integer, nullable=False),
        Column("page_end", Integer, nullable=False),
        Column("section", String(500), nullable=True),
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
    op.create_index("ix_chunks_0", "chunks", ['workspace_id'])
    op.create_index("ix_chunks_1", "chunks", ['workspace_id', 'document_id'])
    op.create_table("ingestion_jobs",
        Column("id", Uuid, primary_key=True),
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
        CheckConstraint('progress BETWEEN 0 AND 100', name="ck_ingestion_jobs_1")
    )
    op.create_index("ix_ingestion_jobs_0", "ingestion_jobs", ['workspace_id'])
    op.create_index("ix_ingestion_jobs_1", "ingestion_jobs", ['workspace_id', 'document_id'])
    op.create_index("ix_ingestion_jobs_2", "ingestion_jobs", ['state', 'retry_at'])
    op.create_table("conversations",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("user_id", Uuid, nullable=False),
        Column("title", String(500), nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id"),
        ForeignKeyConstraint(["workspace_id", "user_id"], ["memberships.workspace_id", "memberships.user_id"], ondelete="CASCADE")
    )
    op.create_index("ix_conversations_0", "conversations", ['workspace_id'])
    op.create_index("ix_conversations_1", "conversations", ['workspace_id', 'user_id'])
    op.create_table("messages",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("conversation_id", Uuid, nullable=False),
        Column("role", String(16), nullable=False),
        Column("content", Text, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id"),
        ForeignKeyConstraint(["workspace_id", "conversation_id"], ["conversations.workspace_id", "conversations.id"], ondelete="CASCADE"),
        CheckConstraint("role IN ('user','assistant','system')", name="ck_messages_0")
    )
    op.create_index("ix_messages_0", "messages", ['workspace_id'])
    op.create_index("ix_messages_1", "messages", ['workspace_id', 'conversation_id'])
    op.create_index("ix_messages_2", "messages", ['workspace_id', 'conversation_id', 'created_at'])
    op.create_table("citations",
        Column("id", Uuid, primary_key=True),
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
    op.create_index("ix_citations_0", "citations", ['workspace_id'])
    op.create_index("ix_citations_1", "citations", ['workspace_id', 'message_id'])
    op.create_index("ix_citations_2", "citations", ['workspace_id', 'chunk_id'])
    op.create_table("research_jobs",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("user_id", Uuid, nullable=False),
        Column("objective", Text, nullable=False),
        Column("state", String(24), nullable=False),
        Column("budget", JSON, nullable=False),
        Column("retry_at", DateTime(timezone=True), nullable=True),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id"),
        ForeignKeyConstraint(["workspace_id", "user_id"], ["memberships.workspace_id", "memberships.user_id"], ondelete="CASCADE")
    )
    op.create_index("ix_research_jobs_0", "research_jobs", ['workspace_id'])
    op.create_index("ix_research_jobs_1", "research_jobs", ['workspace_id', 'user_id'])
    op.create_index("ix_research_jobs_2", "research_jobs", ['state', 'retry_at'])
    op.create_table("research_job_events",
        Column("id", Uuid, primary_key=True),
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
    op.create_index("ix_research_job_events_0", "research_job_events", ['workspace_id'])
    op.create_index("ix_research_job_events_1", "research_job_events", ['workspace_id', 'job_id'])
    op.create_table("reports",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("job_id", Uuid, nullable=False),
        Column("title", String(500), nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id"),
        ForeignKeyConstraint(["workspace_id", "job_id"], ["research_jobs.workspace_id", "research_jobs.id"], ondelete="CASCADE")
    )
    op.create_index("ix_reports_0", "reports", ['workspace_id'])
    op.create_index("ix_reports_1", "reports", ['workspace_id', 'job_id'])
    op.create_table("report_revisions",
        Column("id", Uuid, primary_key=True),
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
    op.create_index("ix_report_revisions_0", "report_revisions", ['workspace_id'])
    op.create_index("ix_report_revisions_1", "report_revisions", ['workspace_id', 'report_id'])
    op.create_table("evidence_claims",
        Column("id", Uuid, primary_key=True),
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
    op.create_index("ix_evidence_claims_0", "evidence_claims", ['workspace_id'])
    op.create_index("ix_evidence_claims_1", "evidence_claims", ['workspace_id', 'message_id'])
    op.create_index("ix_evidence_claims_2", "evidence_claims", ['workspace_id', 'report_revision_id'])
    op.create_table("claim_evidence",
        Column("id", Uuid, primary_key=True),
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
    op.create_index("ix_claim_evidence_0", "claim_evidence", ['workspace_id'])
    op.create_index("ix_claim_evidence_1", "claim_evidence", ['workspace_id', 'claim_id'])
    op.create_index("ix_claim_evidence_2", "claim_evidence", ['workspace_id', 'chunk_id'])
    op.create_table("evaluation_runs",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("dataset", String(255), nullable=False),
        Column("config", JSON, nullable=False),
        Column("metrics", JSON, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id")
    )
    op.create_index("ix_evaluation_runs_0", "evaluation_runs", ['workspace_id'])
    op.create_table("collections",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("name", String(120), nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint('workspace_id', 'name')
    )
    op.create_index("ix_collections_0", "collections", ['workspace_id'])
    op.create_table("tags",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("name", String(120), nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint('workspace_id', 'name')
    )
    op.create_index("ix_tags_0", "tags", ['workspace_id'])
    op.create_table("collection_documents",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("collection_id", Uuid, nullable=False),
        Column("document_id", Uuid, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id"),
        ForeignKeyConstraint(["workspace_id", "collection_id"], ["collections.workspace_id", "collections.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["workspace_id", "document_id"], ["documents.workspace_id", "documents.id"], ondelete="CASCADE"),
        UniqueConstraint('workspace_id', 'collection_id', 'document_id')
    )
    op.create_index("ix_collection_documents_0", "collection_documents", ['workspace_id'])
    op.create_index("ix_collection_documents_1", "collection_documents", ['workspace_id', 'collection_id'])
    op.create_index("ix_collection_documents_2", "collection_documents", ['workspace_id', 'document_id'])
    op.create_table("document_tags",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("tag_id", Uuid, nullable=False),
        Column("document_id", Uuid, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id"),
        ForeignKeyConstraint(["workspace_id", "tag_id"], ["tags.workspace_id", "tags.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["workspace_id", "document_id"], ["documents.workspace_id", "documents.id"], ondelete="CASCADE"),
        UniqueConstraint('workspace_id', 'tag_id', 'document_id')
    )
    op.create_index("ix_document_tags_0", "document_tags", ['workspace_id'])
    op.create_index("ix_document_tags_1", "document_tags", ['workspace_id', 'tag_id'])
    op.create_index("ix_document_tags_2", "document_tags", ['workspace_id', 'document_id'])
    op.create_table("workspace_settings",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("settings", JSON, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint('workspace_id')
    )
    op.create_index("ix_workspace_settings_0", "workspace_settings", ['workspace_id'])
    op.create_table("audit_events",
        Column("id", Uuid, primary_key=True),
        Column("workspace_id", Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        Column("actor_id", Uuid, ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        Column("action", String(80), nullable=False),
        Column("resource_id", Uuid, nullable=True),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("workspace_id", "id")
    )
    op.create_index("ix_audit_events_0", "audit_events", ['workspace_id'])
    op.add_column("documents", Column("paper_id", Uuid, nullable=True))
    op.create_foreign_key("fk_documents_paper", "documents", "papers", ["paper_id"], ["id"], ondelete="RESTRICT")
    op.add_column("documents", Column("active_version", Integer, nullable=False, server_default="1"))

def downgrade():
    op.drop_column("documents", "active_version")
    op.drop_constraint("fk_documents_paper", "documents", type_="foreignkey")
    op.drop_column("documents", "paper_id")
    op.drop_table("audit_events")
    op.drop_table("workspace_settings")
    op.drop_table("document_tags")
    op.drop_table("collection_documents")
    op.drop_table("tags")
    op.drop_table("collections")
    op.drop_table("evaluation_runs")
    op.drop_table("claim_evidence")
    op.drop_table("evidence_claims")
    op.drop_table("report_revisions")
    op.drop_table("reports")
    op.drop_table("research_job_events")
    op.drop_table("research_jobs")
    op.drop_table("citations")
    op.drop_table("messages")
    op.drop_table("conversations")
    op.drop_table("ingestion_jobs")
    op.drop_table("chunks")
    op.drop_table("paper_identifiers")
    op.drop_table("papers")
