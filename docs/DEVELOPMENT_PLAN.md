# Approved gates
1. Architecture and foundation: repository, locks, builds, CI and initial tests.
2. Database/auth/storage: migrations and tenant isolation tests.
3. Discovery/library/uploads/jobs: provider mocks, deduplication and recovery.
4. Parsing/chunking/embeddings/dense RAG: real PDF provenance.
5. Hybrid retrieval/reranking/citations: citation and abstention tests.
6. Research intelligence/exports: evidence-linked summaries/comparisons and valid exports.
7. LangGraph: approval, cancellation, recovery, bounded verification.
8. Evaluation/observability: versioned dataset and actual benchmark measurements.
9. Frontend: all real API workflows, responsive and accessibility tests.
10. Security/integration/deployment: isolation, failure recovery, Compose smoke test.
11. Documentation/package: clean install, verified ZIP and checksum.

Targets (not measured): Recall@10 >= .85, MRR@10 >= .70, nDCG@10 >= .75, citation validity 100%, evidence support >= .90, faithfulness >= .85, abstention accuracy >= .90. Measure relevance, latency and token use; compare dense/hybrid/reranked on same labelled dataset. Report misses. Mandatory acceptance scenarios and scope in MASTER_SPECIFICATION.md; no scope reductions.

## Phase 1 gate evidence
Require Python 3.12 locked installation, pytest, Ruff and mypy success; npm lock and clean install, TypeScript/Vite/Tailwind build success; architecture and security documents, original specification, licence, clean Git checkpoint. CI configuration must be present; hosted execution is separately reported. No Phase 2 code until gate passes.
