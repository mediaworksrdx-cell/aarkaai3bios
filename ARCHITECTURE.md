# AARKAAI Platform — Complete System Architecture & Feature Inventory

> **Primary Model Tier:** `AARKAA-7B` (with `AARKAA-3B` auxiliary fallback, `AARKAA-Coder-3B` specialist routing, and optional external Gemini / Claude providers)  
> **Core Runtime:** Python FastAPI (`main.py`) · `aarka_infer` Unified Serving Engine · `llama.cpp` / Modal GPU · TypeScript `.agents/lib/` SPARC & Security Fabric · Next.js 15 Frontend (`frontend/`) · Android Client (`android-app/`)

---

## 1. High-Level System Topology

```mermaid
flowchart TB
    subgraph Clients["Client Surfaces"]
        Web["Next.js 15 / React 19 Web App (frontend/)"]
        Android["Android Native App (android-app/)"]
        FinGenIQ["FinGenIQ Gateway (FinGenIQ_route.ts)"]
    end

    subgraph Edge["Nginx + FastAPI Middleware Stack (Outermost → Innermost)"]
        ReqTrack["1. RequestTrackingMiddleware (X-Request-ID, X-Processing-Time)"]
        RateLim["2. RateLimitMiddleware (Redis Sliding Window + Auth Throttling)"]
        APIAuth["3. APIKeyMiddleware (Constant-Time API Key + JWT Bearer Gate)"]
        RespCache["4. ResponseCacheMiddleware (User-Scoped Redis /prompt Cache)"]
        CORS["5. CORSMiddleware (Allowed Origins)"]
    end

    subgraph Orchestration["Core Request Orchestration (pipeline.py → _pipeline_legacy.py)"]
        Sanitize["Query Sanitization & @skill / /skill Tag Loader"]
        SemFilter["Semantic Filter (Embeddings + Regex + Reasoning Detector)"]
        Overrides{"Model Override?\n(gemini / claude / gpt / sparc)"}
        SPARC["SPARC 5-Stage Autonomous Swarm"]
        DetMath["Deterministic Math & BFS Logic Solver"]
        HQR["Hybrid Query Router (Parallel ThreadPool)"]
        ToolRouter["Tool Router Pipeline (Intent → Tier Check → Tool → 7B)"]
        CogOrch["Cognitive Subagent Orchestrator (Decompose → Execute → Critic)"]
        KFirst["Knowledge-First Probe (ChromaDB Threshold Gate)"]
        DirectPath["Direct Neural Path / Goal Planner / ReAct Coordinator"]
        Verify["Multi-Layer Verifier (CVR + Architecture + Diagram Repair)"]
        PostProc["Post-Process (Memory + Profile + Implicit/RLHF Auto-Learn)"]
    end

    subgraph Inference["4-Tier Inference Architecture (AARKAA-7B Primary)"]
        ModalGPU["Tier 1: Modal Serverless GPU (7b / coder)"]
        AarkaInfer["Tier 2: aarka_infer (Radix KV Cache + Async Scheduler)"]
        LocalGGUF["Tier 3: Local llama.cpp (7B Primary → 3B Fallback)"]
        CloudLLM["Tier 4: External Cloud Failover (Vertex AI Gemini / Claude)"]
    end

    subgraph Data["Persistence, Vector & Governance Fabric"]
        SQLite["SQLite WAL (database.py)"]
        Mongo["MongoDB Atlas Flex (mongo_repository.py)"]
        Redis["Redis (Rate Limits, Cache, JWT JTI Revocation)"]
        Chroma["ChromaDB HNSW (paraphrase-multilingual-MiniLM-L12-v2)"]
        SecAudit["Tamper-Evident Security Audit + SQLite ApprovalStore"]
    end

    Clients --> Edge --> Sanitize --> SemFilter --> Overrides
    Overrides -->|External| CloudLLM
    Overrides -->|Standard| SPARC --> DetMath --> HQR --> ToolRouter --> CogOrch --> KFirst --> DirectPath
    DirectPath --> Inference
    DirectPath --> Verify --> PostProc
    PostProc --> Data
```

---

## 2. API Surface, Authentication & Middleware Stack

### 2.1 Middleware Execution Order (Starlette LIFO Corrected)
Middlewares execute strictly in this outermost-to-innermost sequence in [main.py](file:///c:/Users/daarv/.gemini/antigravity/scratch/aarkaai3b/main.py) and [middleware.py](file:///c:/Users/daarv/.gemini/antigravity/scratch/aarkaai3b/middleware.py):
1. **`RequestTrackingMiddleware`**: Generates `X-Request-ID`, measures end-to-end latency (`X-Processing-Time`), and guarantees request correlation headers even on `401`/`403`/`429` responses.
2. **`RateLimitMiddleware`**: Redis-backed sliding window (`rl:{ip}`) with automatic in-memory `deque` fallback, stricter limits on `/auth/*` routes, and `ALLOWED_ORIGINS`-validated CORS headers on `429` responses.
3. **`APIKeyMiddleware`**: When `AARKAAI_API_KEY` is active, validates via constant-time `hmac.compare_digest()` against `X-API-Key` / `AARKAAI_ADMIN_BEARER_TOKEN` OR verifies a valid, unrevoked JWT access token (`SECRET_KEY` + JTI blacklist).
4. **`ResponseCacheMiddleware`**: Caches `POST /prompt` `200` JSON responses in Redis keyed by `sha256(body + Authorization)`, bypassing real-time market/news/weather queries and `no-cache` requests.
5. **`CORSMiddleware`**: Enforces `ALLOWED_ORIGINS` (`*` in dev, explicit allowlist required in production).

### 2.2 Authentication & RBAC ([modules/auth.py](file:///c:/Users/daarv/.gemini/antigravity/scratch/aarkaai3b/modules/auth.py))
* **Dual-Token JWT (`HS256`) + Redis/In-Memory Revocation**:
  * `POST /auth/register`: Email normalization, 8-char password minimum, bcrypt hashing, dual SQLite/MongoDB persistence.
  * `POST /auth/login`: 5-attempt brute-force account lockout (15-min TTL), legacy unsalted SHA-256 auto-rehash to bcrypt on login.
  * `POST /auth/visitor-token`: Issues scoped, short-lived (60-min) `role="visitor"` JWTs permitted on `/prompt` and `/prompt/stream` (`get_optional_user`) and rejected (`403`) by `get_current_user` on privileged/mutating routes.
  * `POST /auth/refresh` & `POST /auth/logout`: Refresh exchange (`type="refresh"` enforced) and JTI blacklisting.
  * **GitHub & Google OAuth 2.0**: Exact host allowlist (`_ALLOWED_OAUTH_HOSTS`), CSRF `state` cookies, PKCE `S256` (Google), verified email enforcement (`email_verified` / GitHub `verified`), unified `_upsert_oauth_user` across MongoDB and SQLite, and `httpOnly` cookie delivery (`aarkaai_token`).
  * **RBAC Dependencies**: `get_optional_user` (chat/discovery), `get_current_user` (full authenticated user/service), `require_admin` (`role == "admin"` for `/admin/*`, `/metrics`, `/subscription/upgrade`, `/mcp/toggle`).

### 2.3 Complete Endpoint Catalog
| Group | Endpoints | Auth Level |
| :--- | :--- | :--- |
| **Core Chat** | `POST /prompt`, `POST /prompt/stream` (SSE) | `get_optional_user` (supports visitor + JWT + API key) |
| **Files** | `POST /upload` (user-isolated `SAFE_WORK_DIR/{user_id}`), `GET /download/{filename}` (user dir + safe generated artifact root) | `get_current_user` |
| **Auth** | `POST /auth/register`, `/auth/login`, `/auth/visitor-token`, `/auth/refresh`, `/auth/logout`, `/auth/github/*`, `/auth/google/*` | Public |
| **Skills** | `GET/POST /skills`, `GET/PUT/DELETE /skills/{name}`, `POST /skills/{name}/test` (SSE), `GET /skills/{name}/versions` | `get_current_user` |
| **Screener & Quant** | `POST /strategy`, `POST /screener`, `GET /screener/strategies`, `/screener/regime`, `/screener/sectors`, `/screener/provenance` | `get_current_user` |
| **MCP & Code Mode** | `GET /mcp/servers` (`get_optional_user`), `POST /mcp/toggle` (`require_admin`), `POST /codemode/approve` (`get_current_user`) | Mixed |
| **Settings & RLHF** | `GET/PUT /settings`, `POST /rlhf`, `GET /subscription` | `get_current_user` |
| **Admin & Health** | `GET /`, `/health`, `/health/live`, `/health/ready`; `GET /metrics`, `/admin/stats`, `/admin/encyclopedia`, `/admin/encyclopedia/json`, `POST /admin/knowledge`, `/admin/user-memory`, `/subscription/upgrade` | Public health / `require_admin` |

---

## 3. Inference Architecture (`AARKAA-7B` Primary)

### 3.1 Serving Tiers ([modules/aarkaa_engine.py](file:///c:/Users/daarv/.gemini/antigravity/scratch/aarkaai3b/modules/aarkaa_engine.py) & [aarka_infer/](file:///c:/Users/daarv/.gemini/antigravity/scratch/aarkaai3b/aarka_infer/config.py))
1. **Tier 1 — Modal Serverless GPU (`_stream_modal_gpu`)**: Routes to `model="7b"` by default (or `"coder"` for `domain == "technology"` unless `force_general=True`), protected by a 2-failure, 180s circuit breaker.
2. **Tier 2 — `aarka_infer` Unified Runtime (`AarkaInferEngine`)**:
   * `InferConfig` sets `model_id = "aarkaa-ai/aarkaa-7b"` as primary.
   * `AarkaModelLoader.discover_primary_gguf()` scans all configured directories (`aarkaa-7b/`, `aarkaa-3b/`, `aarkaai 3b/`, `models/`, repo root, HF cache) for **7B GGUF weights first**, falling back to **3B** only if no 7B artifact is present.
   * `ArchitectureSpecs7B` (28 layers, 3584 hidden, 28/4 Q/KV heads) & `ArchitectureSpecs` (3B) validate GGUF/config metadata.
   * Includes `KVCacheManager` (Radix prefix tree), `AsyncRequestScheduler` (priority queue + concurrency slots), `InferenceMetricsTracker`, and backends (`LlamaCppBackend`, `VLLMBackend`, `MockBackend`).
3. **Tier 3 — Local `llama.cpp` Fallback**: Reuses `AARKA Infer`'s `Llama` instance when loaded to avoid duplicate VRAM/RAM allocation; uses physical-core thread mapping (`_get_threads`, `_get_batch_threads`), IST nighttime VRAM offloading guarded by `_active_generations`, and `get_status_metadata()` telemetry.
4. **Tier 4 — External Cloud Providers (`modules/external_agents.py`)**: Google Vertex AI / Gemini (`stream_gemini_response`) and Anthropic Claude (`stream_claude_response`), invoked either via `model_override` or automatic safety-refusal/empty-output failover.

### 3.2 Streaming & Post-Processing Guards
* **Dynamic Temperature Routing (`_get_temperature`)**: `0.0` (math/logic puzzles), `0.15` (exact finance), `0.2` (coding), `0.45` (general knowledge / stock ideas), `0.9` (creative).
* **Token Stream Guard (`_guard_token_stream`)**: 80-char sliding lookahead strips `<think>` reasoning traces (`ReasoningTraceStateMachine`), prevents multi-turn delimiter drift, removes synthetic closings/hashtags, detects repetition loops (`_find_repetition_pos`), and cleanly terminates at sentence boundaries (`_clean_repetition_boundary`).
* **Context Compaction (`modules/context_compaction.py`)**: 5-layer pipeline (ANSI strip → source middle-truncation → semantic line dedup → conditional LLM checkpoint summarization → ReAct/ChatML sliding-window truncation).

---

## 4. Multi-Agent, SPARC Swarm & Reasoning Subsystems

* **Hybrid Query Router (`modules/hybrid_router.py`)**: Decomposes queries (`modules/query_understanding.py`) and runs parallel `ThreadPoolExecutor` fetches across Market API, News, Web Search, ChromaDB RAG, MongoDB user data, Financial Tools, and Code Execution, fusing outputs under strict character budgets (`modules/context_fusion.py`).
* **Tool Router Pipeline (`modules/tool_router.py`)**: Routes user queries through `ToolIntent` classification → freemium/subscription permission check → tool execution → 7B synthesis across the 14 core financial tools.
* **Cognitive Subagent Orchestrator (`modules/subagents/orchestrator.py`)**: Heuristic complexity scoring (`simple` / `moderate` / `complex`) dispatching multi-part research/analysis queries through decomposed subagents with Critic review.
* **Dynamic Hybrid Agent Compiler (`modules/agents/`)**: Scores relevance across `CodingAgent`, `DebuggingAgent`, `FinanceAgent`, `TradingAgent`, `MarketingAgent`, `ResearchAgent`, `CustomerSupportAgent`, and `ScreenerAgent`; merges personas, rules, and tool ownership into a hybrid `BaseAgent` with layered KV-cache prompts (`compile_prompt_layered`).
* **Autonomous Goal Planner (`modules/goal_planner.py`, `modules/task_memory.py`, `modules/execution_engine.py`)**: Builds validated `TaskDAG` JSON plans, persists state in `task_goals`, and executes multi-step DAGs with retry budgets.
* **ReAct Coordinator (`modules/coordinator.py`)**: Thought/Action/Observation loop with workspace file creation, script sanitization (`sanitize_python_script`), and skill discovery.
* **SPARC 5-Stage Autonomous Engineering Swarm (`modules/sparc_bridge.py`, `modules/sparc.py`, `.agents/lib/sparc_coordinator.ts`)**: Enforces Specification → Pseudocode → Architecture (`tsc --noEmit`) → Refinement (TDD) → Completion ($\ge 8.5 / 10$) with atomic byte-parity rollback via `TransactionalSnapshotManager`.
* **Verification & Repair Layer**: `modules/agents/verifier.py` (diagram repair, ReAct scaffold stripping, math/domain checks), `modules/cvr_pipeline.py` + `modules/repair_agents.py` (AST + security scan + chained code repair), `modules/architecture_verifier.py`, `modules/verified_ground_truth.py`, and `modules/logic_solver.py`.

---

## 5. Tool Ecosystem, Sandboxing & MCP

* **43+ Workspace & Engineering Tools (`modules/tools/__init__.py`)**: `BashTool`, `FileReadTool`, `FileEditTool`, `SearchTool`, `ASTTool`, `LSPTool`, `GitTool`, `TestTool`, `LinterTool`, `FormatterTool`, `DebuggerTool`, `PatchTool`, `SnapshotTool`, `BuildTool`, `DeployTool`, `SecurityTool`, `CoverageTool`, `ProfilerTool`, `PlannerTool`, `RAGTool`, `VerifierTool`, `RepairTool`, `MonitorTool`, `SymbolTool`, `XrefTool`, `CallGraphTool`, `DependencyTool`, `DockerTool`, `DbMigrateTool`, `PkgManagerTool`, `BrowserTool`, `CiCdTool`, `BenchmarkTool`, `CodeReviewTool`, `DocGenTool`, `CoordinatorTool`, `ConfidenceTool`, `MemoryTool`, `HealthTool`, `WebSearchTool`, `ImageGenTool`, `HumanInput`, plus 7 `SkillTools`.
* **14 Core Financial Tools**: `MarketDataTool`, `FinancialDataTool`, `FinancialNewsTool`, `FinancialCalculatorTool`, `PortfolioTool`, `TechnicalAnalysisTool`, `FnOAnalyticsTool`, `KnowledgeSearchTool`, `FinanceCodeTool`, `MarketDateTimeTool`, `DocumentParserTool`, `DatabaseQueryTool`, `NotificationTool`, `AuthPermissionTool`.
* **Centralized Security Policy (`modules/security_policy.py`)**: Single source of truth for Python AST `FORBIDDEN_IMPORTS`/`FORBIDDEN_BUILTINS`/`FORBIDDEN_ATTRIBUTES`, bash blocked regexes, command allowlists, and Git subcommand allow/block lists.
* **Hardened `BashTool` (`modules/tools/bash.py`)**: Enforces centralized AST validation on workspace `.py` scripts, blocks host `python -c`/`-m`/`node`/`curl`/`wget`/`find`/`tree`, checks workspace path boundaries, rejects shell operators under `shell=False`, and passes a minimal sanitized environment.
* **Containerized `CodeModeExecutor` + `ToolGateway` (`modules/code_mode.py`, `modules/tool_gateway.py`, `modules/approval_store.py`)**: Executes programmatic multi-tool Python blocks inside rootless, network-disabled, read-only Docker containers (`--cap-drop=ALL`, UID `10001:10001`, memory/PID/disk quotas); classifies tool calls into `READ_ONLY`, `EXEC` (secondary sandbox), and `MUTATING` (SQLite WAL CAS human approval gate or replay-protected CI HMAC-SHA256 token via `modules/ci_nonce_store.py`).
* **Hardened MCP Client (`modules/mcp_client.py`)**: Quarantine-by-default tool approval, absolute-path + `realpath` + SHA-256 binary allowlisting, forbidden interpreter flag checks, minimal env, JSON Schema validation, rate limiting, NFKC normalization, control-token stripping, and credential redaction.

---

## 6. Quantitative Finance, Screener & Document Engines

* **Institutional Stock Screener (`modules/screener/`)**:
  * 20 strategies (`registry.py`), deterministic sector isolation (`universe.py`, `sector_engine.py`), and 12 scoring engines (`scoring_engine.py`: Strategy, Fundamental, Technical, Momentum, Valuation, Risk, Institutional, F&O, SMC, Regime, Forecast, Backtest).
  * Field-level provenance & SEBI LODR Reg 33 / Companies Act 2013 compliance (`provenance.py`).
* **Technical & Options Engines**: Wilder RSI(14), MACD(12,26,9), EMA(20/50/200), Bollinger Bands, ATR (`modules/technical.py`), and deterministic options spreads/condors/straddles with NSE lot sizes (`modules/options_strategy.py`).
* **Document & Visual Generation**:
  * **Gamma PDF Engine (`modules/gamma_pdf.py`, `modules/gamma_charts.py`)**: 6-page A4 reports with 5 `matplotlib` base64 charts + AARKAA-VISION cover art across curated templates (`indigo`, `dark`, `emerald`, `crimson`).
  * **Office & Web Skill Suite (`skills/`)**: `pdf`, `docx`, `xlsx`, `pptx`, `html`, `file-reading`, `frontend-design`, `skill-router`, `premium-report`, `skill-creator`, plus dynamic user-namespaced custom skills with versioning (`skills/user-skills/{user_id}/{name}/vN/`).

---

## 7. Persistence, RAG, Memory & TypeScript Security Fabric

* **Dual Database Layer (`database.py` & `modules/mongo_repository.py`)**: Automatic runtime failover between MongoDB Atlas Flex and SQLite WAL across `users`, `conversation_history`, `personal_chats`, `user_memory` (composite unique `(user_id, key)`), `knowledge_entries`, `user_knowledge_profiles`, `rlhf_feedback`, `task_goals`, `portfolio_holdings`, `watchlist_items`, `market_alerts`, and `user_settings`.
* **RAG & Self-Learning Loop (`modules/rag.py`, `modules/auto_learn.py`)**: ChromaDB HNSW cosine search (`paraphrase-multilingual-MiniLM-L12-v2`), user-scoped deduplication (`dist <= 0.12`), Jaccard keyword overlap + domain consistency checks, `CrossEncoder` reranking, RLHF-driven distillation, and periodic implicit learning across both MongoDB and SQLite.
* **TypeScript Security & Memory Modules (`.agents/lib/`)**:
  * `HardenedCapabilityGateway`: HMAC-SHA256 capability tokens, `realpath` breakout blocking, Windows drive/UNC rejection, `timingSafeEqual` length validation.
  * `AllowlistExecutionHarness` & `safe_exec`: Binary/subcommand/flag allowlists with `shell: false`.
  * `TransactionalSnapshotManager`: Two-phase SHA-256 byte-parity file backup and atomic rollback.
  * `PureTypeScriptVectorFallback` & `HybridMemoryRouter`: Cosine similarity vector store fused with MCP Knowledge Graph constraints via RRF ($k=60$, $1.5\times$ constraint boost).

---

## 8. Observability & Deployment

* **Observability (`modules/observability.py`, `modules/security_audit.py`)**: Zero-dependency Prometheus `Counter`/`Gauge`/`Histogram` registry (`/metrics?format=prometheus`), JSON engine telemetry, and cryptographic hash-chain security audit logs (`security_audit.jsonl`).
* **Deployment (`scratch/deploy.py`, `remote_deploy.sh`, `nginx_site.conf`, `.env.production.template`)**: Env-configured SSH/SCP deployment (`StrictHostKeyChecking=accept-new`), pinned `requirements.txt` installation, systemd service restart (`aarkaai.service`) with Nginx reverse proxy.
