# codegraphrag

Standalone project (sibling of `neuralnav` under `Documents/`). Graph + (future) RAG over codebases. The layout evolved from an earlier `neuralnav` prototype.

## Layout ↔ earlier neuralnav prototype

| This project | Was (neuralnav) |
|--------------|-----------------|
| `app/ingestion/repo_loader.py` | `app/repo/repo_loader.py` + `app/repo/downloader.py` |
| `app/ingestion/file_scanner.py` | (new; fixes missing `get_python_files` used by the graph pipeline) |
| `app/ingestion/parser.py` | `app/parser/ast_parser.py` + `app/parser/extractor.py` |
| `app/ingestion/description_generator.py` | `app/enrichment/enrich_full_repo.py` + `app/enrichment/enrich_functions.py` |
| `app/ingestion/embedding_generator.py` | ingest-time BGE embeddings on graph nodes |
| `app/ingestion/graph_builder.py` | `app/pipeline/build_graph.py` (legacy path; enriched ingest uses `graph_builder_enriched`) |
| `app/llm/llm_client.py` | `app/enrichment/llm_service.py` (API calls only; **use `OPENAI_API_KEY` env**, no keys in code) |
| `app/llm/prompts.py` | system prompt from `llm_service.py` |
| `app/graph/neo4j_client.py` | `app/graph/neo4j_client.py` |
| `app/graph/schema.py` | (new constants) |
| `app/main.py` | FastAPI app (ingest + query + streaming) |
| `app/retrieval/*` | intent, vector search, graph traversal, context, pipeline |
| `app/embeddings/embedding_model.py` | local sentence-transformers (BGE) |
| `app/orchestrator/system_orchestrator.py` | `app/parser/test_parser.py` export flow + ingest coordination |

## Run

From the `codegraphrag` directory (so `app` imports resolve):

```bash
pip install -r requirements.txt
set NEO4J_URI=bolt://localhost:7687
set NEO4J_USER=neo4j
set NEO4J_PASSWORD=password
set OPENAI_API_KEY=your-key
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Docker: `docker compose up -d` then ingest via API or `python scripts/ingest_repo.py <url>`.
