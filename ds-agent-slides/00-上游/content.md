<!-- CONFIRMED CHOICES — do not override without discussion -->
- Style: scientific
- Audience: Data scientists, ML engineers, technical leads who build or use AI analytics tools
- Slide count: 19 slides for 30-min talk
- Language: English
- Review preference: skip outline / skip prompts / none

---

# DS Agent Architecture: Understand, Retrieve, Remember

## Overview

The DS Agent is a prototype business analytics agent that answers questions like "Why did Bundle Discount GMV drop last week?" Unlike SQL translation tools, it first reconstructs the user's Business Intent Object (BIO) from the natural-language question, then proves it understood via a context token, then runs only validated SQL plans against the warehouse. It gathers evidence from multiple channels -- warehouse queries, dashboards, experiment configs, and Lark threads -- not just metric deltas. And it remembers: a 4-layer memory architecture with frozen snapshots, episodic recall, and durable writeback (with redaction before persistence) means the agent gets smarter over time without leaking raw data.

The architecture runs in two modes: a standalone deterministic prototype that validates the control flow end-to-end, and a Hermes-integrated mode where an LLM coordinates tools, delegation, and memory through the real agent loop. Gateway path optimization has already shipped, saving 12K tokens per turn. The production evolution path replaces synthetic backends one at a time while keeping the control flow intact.

## Key Points

1. **Understand before you query**: The BIO + context token gate prevents wrong analysis, not just unsafe analysis. When a user asks about "gross sales," the agent resolves the alias to "GMV" before it ever touches the warehouse.
2. **Retrieve real evidence, not just warehouse data**: Side-channel evidence from dashboards, experiment configs, and Lark threads explains the "why" behind metric movements, not just the "what."
3. **Remember and self-improve**: 4 memory layers, frozen snapshots, episodic recall, and durable writeback with redaction mean the agent builds durable knowledge over time while never persisting raw warehouse rows.

## Structure

### Opening (3 min)

**Slide 01 -- Cover: Understand, Retrieve, Remember**
Title slide. Clean scientific style. The three words "Understand, Retrieve, Remember" as the organizing theme. No subtitle needed beyond the talk title.

**Slide 02 -- The Problem: SQL Translation Is Not Understanding**
Most DS tools translate your question into SQL. That works when the question is precise, but fails when business language diverges from schema language. Example: a user asks "Why did gross sales drop?" The dashboard uses the legacy label "gross sales." The metric registry uses "GMV." A SQL translator might query the wrong table or miss the metric entirely. The problem isn't safety -- it's correctness. If the agent doesn't understand the question, the answer is wrong even if the SQL runs.

**Slide 03 -- The Promise: Three Capabilities**
A DS agent that: (1) Understands what you're asking -- turns business language into structured intent before any query. (2) Retrieves real evidence -- warehouse data plus dashboards, experiment configs, and Lark threads, not just metric deltas. (3) Remembers what it learned -- builds durable knowledge over time so follow-up questions get faster, more accurate answers.

### Section 1: The Three Gates as Design Benefit (8 min)

**Slide 04 -- What Makes This Different: Three Gates as Design Benefit**
The DS Agent has a three-gate safety model: BIO, context token, validated query handle. But these aren't just safety features. They are design benefits to the DS user. The agent MUST understand before it queries (BIO), it MUST prove it understood (context token), and it MUST run validated plans (validated query handle). Each gate means fewer wrong analyses, not just fewer unsafe ones. Reframe: safety gates = correctness guarantees.

**Slide 05 -- Gate 1: Business Intent Object (BIO)**
The BIO is a structured interpretation of the user question. Fields: feature, metric, time_window, intents, known_context, conflicts, unresolved_entities, confidence, source_doc_ids. Why it exists: (1) Prevents running SQL against a vague question. (2) Creates a single structured object that planning, validation, memory, and synthesis all use. (3) Records uncertainty through unresolved_entities, conflicts, and confidence. If the BIO is incomplete, the agent asks for clarification -- it does not guess.

**Slide 06 -- BIO in Action: Alias Resolution**
Concrete example. Question: "Why did gross sales drop for Bundle Discount last week?" The DS KB resolves: feature = bundle_discount, metric = gmv (not "gross sales"), time_window = 2026-04-20 to 2026-04-26 vs prior week. The alias "gross sales" maps back to canonical "gmv" through the metric registry. The final answer includes a caveat: "Dashboard uses legacy label 'gross sales'; metric registry canonical name is GMV." This prevents the most common class of DS error: querying the wrong metric because of naming drift.

**Slide 07 -- Gate 2: Context Token**
The context token is a turn-scoped capability. It proves the DS KB successfully interpreted the question before warehouse access is allowed. It is minted only if the BIO is confident and has no unresolved required entities. It binds to a specific session_id and turn_id, so stale tokens do not work. If no context token is minted, the agent refuses warehouse access entirely. The refusal message is specific: "I cannot run warehouse analysis because the DS context gate did not mint a context_token. Unresolved: feature, metric, time_window. Which feature, metric, and time window should I use?" This is a feature, not a limitation -- the agent fails closed rather than running wrong analysis.

**Slide 08 -- Gate 3: Validated Query Handle**
The agent does not pass raw SQL into the warehouse. It first validates a structured QueryPlan, then receives a validated_query_id. The handle is tied to caller identity and is single-use (consumed flag). Validation checks: context token validity, time window completeness, metric existence, table existence, required columns, metric-to-table relationship, row limit cap. Warehouse execution only accepts plans that already passed validation. This separates validation from execution, prevents handle reuse, and models production-grade data access control.

### Section 2: The Full Flow (5 min)

**Slide 09 -- The Full Flow: Question to Answer**
End-to-end diagram of the DS agent workflow. Steps: (1) Lark/Feishu frontend receives question. (2) Hermes gateway routes to DS mode. (3) DS coordinator prompt injects instructions. (4) DS KB prefetch builds BIO and mints context token. (5) Context token gate -- if incomplete, refuse. (6) Memory and recall layer gathers context. (7) Planner decomposes into sub-questions. (8) Tool runtime executes: catalog resolve, SQL validate, warehouse query, side channels. (9) Findings recorded per sub-question. (10) Synthesis produces final answer with sources and caveats. (11) Trace redaction. (12) Durable memory writeback. (13) Reply to Lark/Feishu.

**Slide 10 -- Retrieving Real Evidence: Side Channels**
DS answers should not rely only on metric deltas. The side-channel layer gathers non-warehouse evidence: dashboard snapshots, experiment configs, and Lark/Feishu thread recall. Why this matters: a metric can tell you GMV dropped by 15%, but only the experiment config tells you the pricing threshold changed on 2026-04-23, and only the Lark thread tells you returning users were confused by the new discount eligibility rules. Three side-channel types: (1) Dashboard snapshots -- what the team is watching. (2) Experiment configs -- what was changed and when. (3) Lark threads -- what people are saying.

**Slide 11 -- Side Channels in Action**
Concrete walkthrough for "Why did Bundle Discount GMV drop last week?" Side-channel evidence gathered: (1) Experiment config: exp-bundle-floor-17 raised the minimum order value for discount eligibility on 2026-04-23. (2) Dashboard: dash-bundle-growth shows returning-user GMV decline starting 2026-04-23. (3) Lark thread: support reports confusion from returning users about new discount rules. Combined with warehouse data (returning-user GMV dropped 28%), this produces a causal explanation: "Bundle Discount GMV dropped mainly because returning users weakened after the 2026-04-23 pricing experiment raised the minimum order value for discount eligibility." The side channels explain the mechanism; the warehouse data quantifies the impact.

### Section 3: Memory and Self-Improvement (7 min)

**Slide 12 -- The Memory Problem**
DS agents that don't remember are useless on follow-up. If the user asks "What did we conclude last time?" and the agent has no episodic memory, it can only say "I don't have access to that." If every turn starts from zero, the agent cannot build institutional knowledge. But naive memory creates risks: raw warehouse rows in memory, stale conclusions treated as current facts, context pollution where prior errors infect new analysis. The solution is a structured memory architecture with clear boundaries, frozen snapshots, and redaction before persistence.

**Slide 13 -- 4-Layer Memory Architecture**
Layer 1: Current Working Memory -- WorkingMemoryEnvelope. Temporary current-turn state. Discarded after the turn except for redacted pieces copied to history. Layer 2: Long-Term Memory -- BuiltinLongTermMemoryStore. Compact durable facts in markdown files (memory.md, user.md). Frozen at session boundaries. Layer 3: Episodic History -- SessionHistoryStore. Searchable prior run history in SQLite. Supports "what did we conclude last time?" queries. Preserves redacted audit trail. Layer 4: External Recall -- DSKBMemoryProvider, SyntheticLarkTool. Retrieved context before or during the turn. DS KB docs, metric definitions, Lark thread recall, dashboard and experiment side channels. Key insight: each layer has different persistence, scoping, and redaction properties.

**Slide 14 -- Frozen Snapshots and Episodic Recall**
Why frozen snapshots matter: the current turn does not mutate its own memory context mid-answer. Long-term memory is frozen at session start via start_session(). Future sessions benefit from new memory; the current session reads a stable snapshot. This mirrors Hermes prompt-cache-safe memory semantics. Why episodic recall matters: not every DS run should become a long-term fact, but previous analyses are useful. SessionHistoryStore stores episodes (one per DS turn) and transcript events, with optional FTS5 search. This supports "what did we conclude last time about Bundle Discount?" without dumping full history into every prompt.

**Slide 15 -- Durable Memory Writeback and Redaction**
What gets saved: only compact DS run summaries -- direct conclusion, key metrics, source doc IDs, caveats. What does NOT get saved: raw warehouse rows, full SQL result sets, unredacted trace data. Redaction before persistence: raw row-shaped data is replaced with markers like "<redacted: N rows>". sanitize_for_memory() recursively redacts: rows, raw_rows, warehouse_rows, lists that look like warehouse rows, row-like text snippets. Why: memory should not become a raw data warehouse. Re-running analysis should go back through token validation and caller checks, not replay cached rows. The ds_trace_get tool returns the redacted trace and can persist the compact summary into Hermes memory.

**Slide 16 -- Self-Improvement in Practice**
Two scenarios. Scenario 1: "What did we conclude last time about Bundle Discount?" The agent searches episodic history, finds the prior DS run, and summarizes previous findings without re-running the analysis. Scenario 2: A new question in the same domain. The agent loads frozen long-term memory (durable facts about GMV, Bundle Discount, metric definitions), uses episodic recall to avoid repeating work, and writes new findings back to durable memory after redaction. Over time, the agent accumulates domain knowledge: which metrics map to which tables, which experiments affected which features, which user segments matter. Each session makes the next one faster and more accurate.

### Section 4: Architecture and Evolution (5 min)

**Slide 17 -- Two Execution Modes**
Standalone deterministic prototype (DSAgentPrototype): runs the whole analysis flow in Python. Fixed decomposition, synthetic data, deterministic outputs. Purpose: validates the architecture end-to-end without an LLM. Hermes-integrated mode (HermesDSAgent): sends DS instructions into Hermes' AIAgent loop with ds_analysis, delegation, memory, and session_search toolsets enabled. The LLM coordinates: builds context via ds_context_build, delegates child analysts via delegate_task, records findings, synthesizes, and calls ds_trace_get to persist. Purpose: real agent orchestration with tool coordination. Both modes share the same safety model: BIO, context token, validated query handle. The standalone mode proves the gates work; the Hermes mode proves the LLM can follow the contract.

**Slide 18 -- Gateway Optimization and Production Evolution**
Gateway optimization (already shipped): three problems fixed. (1) Toolset replacement instead of union -- DS sessions load only 4 DS toolsets, not all ~60 Hermes tools. (2) DS-specific system prompt trimming -- skips SOUL.md, AGENTS.md, .cursorrules, skills guidance for DS sessions. (3) Skills tools excluded -- no skill discovery in DS mode. Result: ~12K tokens saved per turn, no accidental general-purpose tool invocation. Production evolution path: (1) Replace DSKBMemoryProvider._retrieve() with real KB/vector/hybrid search. (2) Replace synthetic catalog with real metric registry and data catalog. (3) Replace synthetic warehouse with real read-only warehouse backend. (4) Keep context-token and validated-query-handle safety model. (5) Replace fixture side channels with real dashboard, experiment, and Lark APIs. (6) Preserve redaction boundaries. (7) Keep Hermes tool contracts stable. Key architectural idea: each backend can become real without changing the control flow.

### Closing (2 min)

**Slide 19 -- What to Do Monday**
Three takeaways. (1) The three-gate model is your safety net: BIO ensures understanding, context token proves understanding, validated query handle ensures safe execution. Start with these gates in any DS agent architecture. (2) Memory architecture matters as much as analysis architecture: frozen snapshots prevent self-corruption, episodic recall enables "what did we conclude last time?", and redaction before persistence prevents data leaks. (3) The evolution path is incremental: replace synthetic backends one at a time while keeping the control flow. The standalone prototype validates; Hermes orchestrates; production evolves. No big-bang migration needed.

## Audience
Data scientists, ML engineers, and technical leads who build or use AI-powered analytics tools. They understand SQL, data warehouses, and agent systems. They are skeptical of AI hype and want to see concrete architecture decisions, not hand-waving.

## Notes
- The "gross sales" -> "GMV" alias resolution example is from the real synthetic data model and should be used as the primary demonstration of BIO value.
- The three gates (BIO, context token, validated query handle) should be framed as user benefits (correctness guarantees), not just safety features. The audience is DS users, not security reviewers.
- The 4-layer memory architecture is the key differentiator from other DS agent designs. Emphasize frozen snapshots and redaction as architectural decisions, not implementation details.
- Gateway optimization is a shipped feature with measurable impact (12K tokens/turn). Use it as credibility evidence.
- The production evolution path should feel incremental and safe, not like a rewrite.
- All technical details are traceable to ARCHITECTURE.md in the ds_agent/ directory.
