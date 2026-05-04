# Standalone DS Memory Factory

This document ports the key Hermes memory-factory ideas into the standalone
`ds_agent/` package.

## Goal

Keep these boundaries explicit:

- stable facts
- full episode history
- temporary external recall
- current-turn working state

If those layers collapse into one store, the DS agent becomes noisy, expensive,
and hard to trust.

## Factory Assembly Line

```text
external recall ──> frozen snapshot ──> current working memory ──> session history
                           │                                             │
                           └──────────── flush + review ──────────────────┘
```

## Core Design Decisions

### Current Working Memory

The active turn owns:

- current question
- prefetch result
- validated query handles
- tool results
- reasoning details

This state lives in process and is disposable.

### Built-in Long-term Memory

The standalone DS agent now keeps:

- `memory/memory.md`
- `memory/user.md`

These are loaded once into a frozen snapshot at session start. Mid-session
writes are durable, but the in-flight snapshot is not rebuilt.

Why: this preserves the same useful property Hermes relies on for prompt-cache
stability and deterministic context.

### Full Session History

The DS agent now writes:

- episode rows
- transcript events
- reasoning details
- tool events
- BIO and curated snapshot

to `history/session_history.sqlite3`.

This allows searching “how did we debug the pricing drop?” instead of only
searching “what stable fact do we know about pricing?”

### External Memory Providers / Pre-fetch Recall

Before each DS turn:

- the DS KB provider reconstructs the BIO and curated snapshot
- the DS KB provider mints a `context_token` when safe
- the standalone Lark tool contributes recall blocks for related threads

These are injected as temporary fenced context, not treated as transcript.

## Five Operating Rules

### 1. Anti-Self-Pollution

Temporary recall is not copied into transcript history by default. Only actual
tool outputs and explicit final reasoning are stored as episode history.

### 2. Flush Memories

After a run, stable conclusions are distilled into the long-term store.

Examples:

- canonical metric mapping
- durable analytics caveats
- repeated caller interests

### 3. Background Review

Every 10 turns by default, a review pass looks for repeated patterns in recent
episodes and promotes them into long-term memory if they are truly durable.

### 4. Reasoning Preservation

Reasoning details are stored with the episode so later search can recover not
only the answer, but the logic chain behind it.

### 5. Atomic Write Safety

Long-term markdown stores use temp-file replacement. Session history uses
SQLite transactions. This protects the standalone DS agent when multiple runs
touch the store.

## Lark in the Factory

Lark is treated as an external side-channel, not as long-term memory.

- `lark_tool.py` owns standalone Lark search
- `tools.py` calls it during action-context analysis
- `memory_factory.py` can inject a fenced Lark recall block before the turn

This keeps chat evidence available without letting raw chat noise pollute the
stable memory layers.
