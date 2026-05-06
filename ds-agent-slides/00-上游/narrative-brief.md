# Narrative Brief

**Topic**: DS Agent Architecture -- Understand, Retrieve, Remember
**Audience**: Data scientists, ML engineers, and technical leads who build or use AI-powered analytics tools. They understand SQL, data warehouses, and agent systems but may not have seen a gate-based safety model for DS agents.
**Duration**: 30 minutes
**Language**: English
**Tone**: Educational with technical depth -- data-forward, not hype-driven
**Key Messages** (3 max):
1. A DS agent must understand your question before it queries -- the BIO + context token gate prevents wrong analysis, not just unsafe analysis.
2. Real evidence comes from multiple channels -- warehouse data plus dashboards, experiment configs, and Lark threads -- the agent retrieves what explains the "why," not just the "what."
3. Memory makes the agent self-improving -- 4 memory layers, frozen snapshots, episodic recall, and durable writeback with redaction mean the agent gets smarter over time without leaking raw data.

## ABCDEFG Arc

| Step | Answer |
|------|--------|
| A - Attention | Most DS tools just translate your question into SQL. What happens when you ask "Why did gross sales drop?" and the tool queries the wrong table because it doesn't know "gross sales" means "GMV"? |
| B - Benefit | A DS agent that understands what you're asking, finds real evidence from multiple sources, and remembers what it learned -- so you get correct analysis the first time, and the agent gets smarter over time. |
| C - Credibility | Working prototype with deterministic test cases. Already integrated into the Hermes production gateway. Gateway path optimization has shipped: 12K tokens saved per turn. Standalone mode validates architecture; Hermes mode runs in production. |
| D - Difference | The three-gate safety model isn't just a safety feature -- it's a design benefit to the DS user. The agent MUST understand before it queries (BIO), it MUST prove it understood (context token), and it MUST run validated plans (validated query handle). This means fewer wrong analyses, not just fewer unsafe ones. |
| E - Evidence | Live walkthrough of "Why did Bundle Discount GMV drop last week?" -- BIO creation, context token minting, catalog resolution (gross sales -> GMV alias), SQL validation, warehouse query, side-channel evidence gathering, final synthesis. Plus the memory layer working: "What did we conclude last time?" gets a real answer from episodic recall. |
| F - Framework | 4-layer memory + 3-gate safety as a reusable architecture pattern for trustworthy DS agents. Standalone validates deterministically, Hermes orchestrates with LLM coordination, production evolves by replacing synthetic backends one at a time while keeping the control flow. |
| G - Go | Start with the architecture. The gates are your safety net. Replace synthetic backends one at a time. Keep the control flow. |

## Slide Count Recommendation

| Duration | Recommended | Max |
|----------|-------------|-----|
| 10-15 min | 8-12 | 12 |
| 20-30 min | 12-18 | 20 |
| 30-45 min | 15-25 | 28 |
| 45-60 min | 20-30 | 35 |

**Recommended**: 19 slides for 30-min talk

## Content Sources

- [x] ARCHITECTURE.md -- full technical architecture document (44K, primary source)
- [x] SKILL.md -- DS coordinator contract and tool recipes
- [x] hermes_agent.py -- gateway routing, session policy, Hermes integration
- [ ] User-provided external references (none yet)

## Style Direction

Scientific (baoyu preset `scientific`): clean, structured layouts; cool color palette (blues, teals); data visualizations; citation-ready.

## Narrative Arc Summary

1. **Opening hook** (slides 1-2): Most DS tools translate SQL, not intent. The "gross sales" alias problem illustrates why.
2. **Promise** (slide 3): Understand, retrieve, remember -- three capabilities that change what a DS agent can do.
3. **The three gates as benefit** (slides 4-8): BIO, context token, validated query handle -- each gate is a design win, not just a safety check.
4. **Full flow walkthrough** (slides 9-11): End-to-end trace from question to answer, including side-channel evidence.
5. **Memory and self-improvement** (slides 12-16): 4 layers, frozen snapshots, episodic recall, redaction, durable writeback.
6. **Two execution modes + production path** (slides 17-18): Standalone validates, Hermes orchestrates, gateway optimization shipped.
7. **Closing** (slides 19): Start with the architecture. The gates are your safety net.

## Slide Sequence

| # | Title | Purpose | Duration |
|---|-------|---------|----------|
| 01 | Cover: Understand, Retrieve, Remember | Title + theme | 0:30 |
| 02 | The Problem: SQL Translation Is Not Understanding | Hook -- "gross sales" vs "GMV" | 1:30 |
| 03 | The Promise: Three Capabilities | Benefit statement | 1:00 |
| 04 | What Makes This Different: Three Gates as Design Benefit | Difference framing | 1:30 |
| 05 | Gate 1: Business Intent Object (BIO) | Core concept | 2:00 |
| 06 | BIO in Action: Alias Resolution | Evidence -- gross sales -> GMV | 1:30 |
| 07 | Gate 2: Context Token | Core concept | 1:30 |
| 08 | Gate 3: Validated Query Handle | Core concept | 1:30 |
| 09 | The Full Flow: Question to Answer | End-to-end diagram | 2:00 |
| 10 | Retrieving Real Evidence: Side Channels | Core concept | 1:30 |
| 11 | Side Channels in Action | Evidence -- experiment + dashboard + Lark | 2:00 |
| 12 | The Memory Problem | Setup -- why forgetting matters | 1:00 |
| 13 | 4-Layer Memory Architecture | Core concept | 2:00 |
| 14 | Frozen Snapshots and Episodic Recall | Core concept | 1:30 |
| 15 | Durable Memory Writeback and Redaction | Core concept | 1:30 |
| 16 | Self-Improvement in Practice | Evidence -- "What did we conclude last time?" | 1:30 |
| 17 | Two Execution Modes: Standalone + Hermes | Architecture choice | 1:30 |
| 18 | Gateway Optimization and Production Evolution | Shipped + roadmap | 2:00 |
| 19 | What to Do Monday | Call to action | 1:00 |
