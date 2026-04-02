# GraphRAG Codebase Intelligence Engine — Technical Architecture

**Codename:** *Macro-Lens*  
**Audience:** Hackathon judges, staff engineers, contributors  
**Scope:** Ingestion → Neo4j graph + vectors → intent-aware retrieval → LLM synthesis  

---

## 1. Executive Summary

**GraphRAG Codebase Intelligence Engine** turns one or more Python repositories into a **typed property graph** in **Neo4j**, enriched with **LLM-generated semantic summaries** and **dense vector embeddings** for hybrid retrieval. The system targets a failure mode common to IDE assistants and naive RAG: **tunnel vision**—retrieving text chunks that *look* similar in embedding space but omit **call structure**, **ownership boundaries** (file/class/repo), and **multi-hop behavior**.

**Why graph + vector beats vector-only for code**

| Concern | Naive vector RAG | This engine |
|--------|------------------|-------------|
| **Structure** | Flat chunks, weak hierarchy | Explicit **Repository → Folder → File → Class → Function** topology |
| **Behavior** | Implicit in prose | **`CALLS`** edges resolved from AST `ast.Call` analysis (intra-repo) |
| **Scope** | Easy to bleed context | **`repo_key`** + optional **application allowlists** clamp retrieval |
| **Queries** | One retrieval recipe | **Intent routing** (path vs relationship vs search vs explain) drives Cypher + vector mix |

The **parsing surface is local and deterministic** (`ast`), eliminating vendor cost for structure. **OpenAI** is used where fuzziness wins: **natural-language descriptions** for humans and embedding text. **Embeddings are computed locally** (no OpenAI embedding API spend) using **`BAAI/bge-small-en-v1.5`** at **384 dimensions**, stored on nodes and indexed by **Neo4j native vector indexes** (cosine).

> **Implementation note:** Embeddings run through **`sentence-transformers`** (PyTorch), not FastEmbed. The architecture is intentionally **encoder-swappable**—the only contract is `encode(text) → float[384]` before `write_enriched_graph`.

---

## 2. System Architecture (The Pipeline)

End-to-end flow from GitHub URL to queryable graph:

```mermaid
flowchart LR
  subgraph ingest [Phase_1_to_3]
    A[Download_zip] --> B[AST_parse]
    B --> C[Enrich_LLM]
    C --> D[Embed_BGE]
    D --> E[Neo4j_MERGE]
    E --> F[Vector_indexes]
  end
  subgraph query [Query_path]
    Q[User_question] --> R[Intent_classify]
    R --> V[Vector_search]
    R --> G[Graph_traversal]
    V --> Ctx[Context_builder]
    G --> Ctx
    Ctx --> L[OpenAI_stream_or_batch]
  end
  E --> Q
```

### Phase 1: Ingestion & AST Parsing

| Step | Mechanism | Details |
|------|-----------|---------|
| **Acquire** | HTTP zip | `main` / `master` archive; extract; **flatten** single `{repo}-{ref}` root folder; wipe prior extract dir to avoid duplicate trees |
| **Discover** | Filesystem walk | `*.py` only; skips `venv`, `__pycache__`, `.git`, etc. |
| **Parse** | `ast.parse` + `ast.NodeVisitor` | Extracts **classes**, **functions** (sync/async), **imports**, **calls**, **globals**, **module docstring** |
| **Output** | In-memory dicts | Rows keyed by normalized paths; ready for enrichment—not raw source blobs in the graph |

**Boilerplate / noise control:** Parser focuses on **structural** nodes; embedding text templates **omit** line-number trivia and raw counts from the embed string (see `embedding_generator.py`) while preserving **paths, signatures, imports, callees, keywords**, and **LLM descriptions**.

**Code anchors:** `app/ingestion/parser.py`, `app/ingestion/repo_loader.py`, `app/orchestrator/system_orchestrator.py` (`process_repo_to_enriched_json`).

---

### Phase 2: Semantic Summarization

| Aspect | Choice |
|--------|--------|
| **Model** | `gpt-4o-mini` (override via `OPENAI_MODEL`) |
| **Concurrency** | `asyncio` + `AsyncOpenAI`; semaphore **`LLM_CONCURRENCY`** (default **20**) |
| **Passes** | Functions → files → classes → folders → repository (orchestrated in `description_generator.py`) |

Each entity receives a **short, structured description** (stored as list-shaped prose on nodes after finalize) suitable for both **human context** and **downstream embed text**.

**Cost heuristic (order of magnitude):** For hackathon budgeting, assume **~\$0.10–\$0.15 / 1k nodes** on `gpt-4o-mini` depending on prompt size, cache, and token pricing—**not** a guarantee; measure with your own `usage` logs.

**Code anchors:** `app/ingestion/description_generator.py`, `app/llm/llm_client.py`.

---

### Phase 3: Graph Construction & Embedding

| Step | Action |
|------|--------|
| **Finalize** | `finalize_repo_export` assigns stable, **repo-scoped** `id` values (`repo_graph_id/local_id`) so multi-repo graphs do not collide on `MERGE` |
| **Embed** | `embed_enriched_export`: one string per label → `encode_texts` (normalized vectors) → `node["embedding"]` |
| **Persist** | Single write transaction: `MERGE` nodes, `MERGE` relationships, set properties |
| **Index** | `CREATE VECTOR INDEX … IF NOT EXISTS` per label on `embedding` (**cosine**, dim **384**) |

**Code anchors:** `app/ingestion/node_schema.py`, `app/ingestion/embedding_generator.py`, `app/embeddings/embedding_model.py`, `app/ingestion/graph_builder_enriched.py`, `app/graph/vector_indexes.py`.

---

## 3. Graph Data Model (Schema)

### 3.1 Node labels (implemented)

All ingested entities use these **Neo4j labels**:

| Label | Role | Key properties (non-exhaustive) |
|-------|------|----------------------------------|
| **`Repository`** | Root of one ingest | `id`, `name`, `description`, `source_url`, `repo_key`, `repo_graph_id`, `embedding` |
| **`Folder`** | Directory | `id`, `path`, `name`, `description`, `parent_folder`, `repo_key`, `embedding` |
| **`File`** | Python module | `id`, `path`, `name`, `imports`, `exports`, `description`, `repo_key`, `embedding` |
| **`Class`** | `class` AST | `id`, `name`, `file_path`, `methods`, `inherits_from`, `description`, `repo_key`, `embedding` |
| **`Function`** | Function / method | `id`, `name`, `file_path`, `signature`, `class_name`, `calls`, `parameters`, `returns`, `description`, `repo_key`, `embedding` |

**Multi-tenancy:** Every node carries **`repo_key`** (GitHub URL slug) for filtering. **`application`** (see `config/applications.json`) groups multiple URLs for **cross-repo retrieval** without scanning the whole DB.

---

### 3.2 Relationships (implemented vs semantic-as-property)

**Implemented as first-class Neo4j relationships** (`graph_builder_enriched.py`):

| Type | Pattern | Semantics |
|------|---------|-----------|
| **`HAS_FOLDER`** | `(Repository)-[:HAS_FOLDER]->(Folder)` | Root-level folder attachment |
| **`CONTAINS_FOLDER`** | `(Folder)-[:CONTAINS_FOLDER]->(Folder)` | Directory hierarchy |
| **`HAS_FILE`** | `(Folder\|Repository)-[:HAS_FILE]->(File)` | Containment |
| **`DECLARES_CLASS`** | `(File)-[:DECLARES_CLASS]->(Class)` | Type definition site |
| **`HAS_METHOD`** | `(Class)-[:HAS_METHOD]->(Function)` | Method ownership |
| **`DECLARES_FUNCTION`** | `(File)-[:DECLARES_FUNCTION]->(Function)` | Module-level function |
| **`CALLS`** | `(Function)-[:CALLS]->(Function)` | Resolved callee when unambiguous in-repo |

**Not modeled as separate relationship types today** (data lives on **node properties** or in embed text):

| Concept (your mental model) | Where it lives in this build |
|------------------------------|------------------------------|
| **INHERITS** | `Class.inherits_from` (string list) |
| **IMPORTS** / **DEPENDS_ON** | `File.imports`, `Function.imports`; cross-module edges are future work |
| **HAS_PARAMETER** / **RETURNS** | `Function.parameters`, `Function.returns` |
| **INSTANTIATES** | Not extracted as edges |

This split keeps **v1** ingest reliable: **structural + calls** are graph-native; **typing and imports** stay queryable as properties and in **vector + LLM** context.

---

## 4. Retrieval-Augmented Generation (RAG) Flow

### 4.1 Query scope

Every query must specify **exactly one** of:

- **`repo_url`** — single-repository `repo_key`, or  
- **`application`** — allowlisted URLs from `config/applications.json` (multi-repo search with **per-hit `repo_key` attribution**).

### 4.2 Intent detection (routing)

**Keyword classifier** with priority tiers (`app/retrieval/intent.py`, `intent_config.py`):

| Intent | Typical triggers | Retrieval emphasis |
|--------|------------------|--------------------|
| **`PATH_QUERY`** | path, flow, call chain, pipeline… | Multi-hop **`CALLS`** paths + neighbors |
| **`RELATIONSHIP_QUERY`** | calls, uses, depends, imports… | **1-hop** caller/callee expansion |
| **`SEARCH`** | find, list, which file… | Vector-heavy; light graph |
| **`EXPLAIN`** | what does, describe… | Vector + descriptions |
| **`GENERAL`** | overview, architecture… | Repository summaries + broad context |

Default: **`GENERAL`** when no keyword hits.

---

### 4.3 Retrieval mechanics

1. **Semantic match (Neo4j vector index)**  
   - Parallel `CALL db.index.vector.queryNodes(...)` across **`Function`**, **`File`**, **`Class`** indexes (defaults: **k ≈ 18 / 8 / 8**, env-tunable).  
   - Filter: `node.repo_key IN $repo_keys`.  
   - **Dedup** by graph `id` with label-priority tie-break (`vector_search.py`).

2. **Graph traversal (Cypher)**  
   - Seeds: top **Function** hits from step 1.  
   - **Neighbor** queries: outgoing + incoming **`CALLS`**, constrained so **`g.repo_key = f.repo_key`** (no fake cross-repo call graphs).  
   - **Path** queries: variable-length **`CALLS*1..d`** (depth from `RETRIEVAL_PATH_MAX_DEPTH`, cap **4** by config clamp).

3. **Context assembly**  
   - Sections: intro + repository summaries + vector hits + traversal blocks.  
   - **Global cap:** `RETRIEVAL_MAX_CONTEXT_CHARS` (default **24,000** chars).  
   - **Multi-repo fair-share:** `RETRIEVAL_MAX_CHARS_PER_REPO` (default **12,000**).  
   - Truncated description snippets (`RETRIEVAL_DESC_SNIPPET_CHARS`).  
   - **Fallback:** sampled `Function` rows if vector/traversal signals are empty (`pipeline.py`).

> The **~5,000 character** figure is a reasonable *operating point* under caps; the **code default is higher**—tune down for stricter “middle context” discipline.

### 4.4 LLM synthesis

| Mode | Endpoint | Transport |
|------|----------|-------------|
| **Batch** | `POST /query`, `/ask` | Full JSON response + `intent`, `repo_keys`, etc. |
| **Stream** | `POST /query/stream`, `/ask/stream` | **SSE:** `meta` → `token` → `done` / `error` (see `docs/retrieval_sse.md`) |

System prompts **force citation discipline** using **`[repo:slug]`** tags when multiple repositories are present.

**Code anchors:** `app/api/routers/query.py`, `app/retrieval/pipeline.py`, `app/retrieval/context_builder.py`.

---

## 5. Performance & Cost Optimization

| Lever | What we do |
|-------|------------|
| **Parallel LLM** | High fan-out `asyncio.gather` with **bounded semaphore** to maximize throughput without tripping 429s |
| **Local embeddings** | **Zero OpenAI spend** on vectors; **one-time** HF model download to disk cache |
| **Cheap chat model** | **`gpt-4o-mini`** for summarization + Q&A |
| **Batch encoding** | `EMBEDDING_BATCH_SIZE` (default **32**) for ST encode |
| **Parallel vector reads** | `ThreadPoolExecutor` for independent `queryNodes` calls |
| **Single Neo4j write** | One transaction per ingest reduces round-trips |
| **Idempotent indexes** | `CREATE VECTOR INDEX IF NOT EXISTS` safe on restart |

**Not yet optimized (future work):** explicit `max_tokens` caps on completion payloads (today bounded primarily by **context assembly**); ONNX / **FastEmbed** swap for CPU-only laptops; relationship-level **IMPORTS** edges for impact analysis.

---

## 6. Quick reference — environment

| Variable | Purpose |
|----------|---------|
| `OPENAI_API_KEY` | LLM |
| `OPENAI_MODEL` | Default `gpt-4o-mini` |
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Graph |
| `EMBEDDING_ENABLED`, `EMBEDDING_MODEL_NAME` | Local ST |
| `LLM_CONCURRENCY` | Async ingest pressure |
| `RETRIEVAL_*` | Vector k, context caps, traversal limits |
| `APPLICATIONS_CONFIG_PATH` | Application → URL allowlist |

---

## 7. Honest limitations (for judges)

- **Python-only** ingest surface (`*.py`).  
- **CALLS** resolution is **heuristic** (name + file + class disambiguation)—not a full points-to analysis.  
- **Imports / inheritance** are **properties**, not native edges in v1.  
- **Application registry** defaults to **JSON on disk** (thread-locked); scale-out needs a shared store + auth.

---

*Document generated to match repository behavior as of the hackathon branch; adjust numbers if you change `app/config.py` defaults.*
