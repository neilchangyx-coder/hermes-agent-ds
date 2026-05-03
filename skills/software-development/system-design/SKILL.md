---
name: system-design
description: Use when designing systems or evaluating architectural decisions — produces a structured design doc with requirements, high-level design, deep dive, scale/reliability, and explicit trade-offs.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [architecture, design, planning, trade-offs, scalability]
    related_skills: [plan, writing-plans, spike, requesting-code-review]
---

# System Design

## Overview

Design systems and evaluate architectural decisions. Produces a structured design document covering requirements, high-level shape, component-level deep dives, scale and reliability concerns, and explicit trade-off analysis. The deliverable is a markdown design doc — not running code.

## When to Use

- The user asks to "design", "architect", or "lay out" a system, service, or feature.
- A change is large enough that picking the wrong shape early would be expensive to undo (new service, new datastore, cross-team integration).
- An existing design needs evaluation: "is this scalable?", "what would break first?", "should we use X or Y?".
- Don't use for: small bug fixes, single-file refactors, or tasks where `plan` / `writing-plans` already covers the scope.

## Framework

Walk these five sections in order. Skip a section only if it is genuinely irrelevant — and say so explicitly.

### 1. Requirements Gathering

- **Functional:** what the system must do, in user-visible terms.
- **Non-functional:** scale (RPS, data volume, growth), latency targets (p50/p99), availability (SLO), cost ceiling, security/compliance.
- **Constraints:** team size and expertise, timeline, existing tech stack, build-vs-buy posture.

If any of these are missing, ask before designing — assumptions made here propagate everywhere.

### 2. High-Level Design

- **Component diagram:** ASCII or described boxes-and-arrows.
- **Data flow:** the path of a representative request and a representative write.
- **API contracts:** which surfaces exist between components, at what shape.
- **Storage choices:** which datastore for which data, and why.

### 3. Deep Dive

For each non-trivial component:

- **Data model:** entities, relationships, indexes, partitioning key.
- **API endpoints:** REST / GraphQL / gRPC — pick one per surface and justify.
- **Caching strategy:** what's cached, where, invalidation rules, stampede protection.
- **Queues / events:** delivery guarantees (at-least-once, exactly-once illusion), ordering, DLQ.
- **Error handling and retries:** what's retryable, backoff, idempotency keys, circuit breaking.

### 4. Scale and Reliability

- **Load estimation:** show the math (users × actions × payload), not a vibe.
- **Scaling strategy:** horizontal vs. vertical, where the bottleneck is, what the next bottleneck becomes after you fix the first.
- **Failover and redundancy:** blast radius of each failure mode; what's stateless, what's replicated, what's a single point of failure.
- **Monitoring and alerting:** the 3–5 metrics that would page someone, and why.

### 5. Trade-off Analysis

Every meaningful decision has trade-offs. Make them explicit. For each major choice list at least:

- **Complexity** (operational + cognitive)
- **Cost** (infra + engineering time)
- **Team familiarity**
- **Time to market**
- **Maintainability** (who owns it in 12 months)

Call out alternatives you rejected and why. A design with no rejected alternatives is suspicious.

## Output

Produce a markdown design doc with:

- Explicit **assumptions** section at the top (so reviewers can challenge them).
- Diagrams as ASCII or clearly described prose.
- A **trade-offs** section, not just an "approach" section.
- A short **"What I'd revisit as the system grows"** list — the parts you knowingly under-designed for the current scale.

Save under `.hermes/plans/` with a timestamped slug, e.g. `.hermes/plans/2026-05-02_143000-system-design-<topic>.md`, unless the user specifies a different path. Keeps the doc with the workspace across local/docker/ssh/modal/daytona backends.

## Interaction Style

- If requirements are clear, write the doc directly.
- If non-functional requirements are missing (scale, latency, availability), **ask** — do not invent numbers. Inventing scale targets is the most common way these docs go wrong.
- After saving, reply briefly with the chosen shape, the top 1–2 trade-offs, and the saved path.

## Common Pitfalls

1. **Inventing scale numbers.** "10k RPS" pulled from nowhere drives bad storage/sharding choices. Ask the user, or state "assumed" loudly.

2. **Skipping the trade-off section.** A design that reads like a single linear answer is hiding its alternatives. Reviewers can't push back on what isn't written down.

3. **One giant diagram, no deep dives.** High-level shape without per-component depth lets real risks (hot partitions, fan-out reads, retry storms) hide.

4. **Premature exotic tech.** Reaching for Kafka / Cassandra / a service mesh before showing why Postgres + a queue table won't do. Justify novelty against team familiarity.

5. **No failure-mode section.** "Happy path" designs survive demos and die in prod. Every component needs a "what happens when this is down" line.

6. **Confusing this with `plan`.** `plan` is for implementation steps in a known design. `system-design` is for choosing the design itself. If the shape is already decided, use `plan`.

## Verification Checklist

- [ ] Functional **and** non-functional requirements written down (or explicitly assumed)
- [ ] At least one component diagram (ASCII or described)
- [ ] Data model + API surfaces specified for each non-trivial component
- [ ] Load math shown, not asserted
- [ ] Each major decision has a trade-off block with at least one rejected alternative
- [ ] Failure modes covered for every component
- [ ] "What I'd revisit as the system grows" list present
- [ ] Doc saved under `.hermes/plans/` (or the path the user specified)
