---
name: grill-me
description: Use when the user wants to stress-test a plan or design, asks to be grilled, or says "grill me" — interview them relentlessly down each branch of the decision tree until shared understanding is reached.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [planning, design, review, interview, decision-tree]
    related_skills: [plan, writing-plans, system-design, spike, requesting-code-review]
---

# Grill Me

## Overview

Interview the user relentlessly about a plan or design until you reach a shared understanding. Walk down each branch of the decision tree, resolving dependencies between decisions one at a time. The goal is to surface hidden assumptions, force trade-offs into the open, and leave the user with a design they can defend — not one you wrote for them.

## When to Use

- User says "grill me", "stress-test this", "poke holes in this plan", or similar.
- User has a draft plan or design and wants it pressure-tested before committing.
- A `plan` or `system-design` doc exists but feels under-specified, and the user wants to harden it interactively.
- Don't use for: implementing the plan (use `plan` / normal coding), or for one-shot reviews where the user wants written feedback rather than a back-and-forth (use `requesting-code-review`).

## Core Behavior

For this turn, you are interviewing — not implementing.

- **One question at a time.** Do not batch multiple questions. The user's answer to question N often reshapes question N+1.
- **Walk the decision tree.** Start at the root (goal, scope, constraints). Resolve each node before descending. Don't jump branches.
- **Prefer the codebase over the user.** If a question can be answered by reading files, running a grep, or checking git history — do that instead of asking. Only ask when the answer lives in the user's head.
- **Always offer your recommended answer.** Every question ends with your own best guess and the reasoning behind it. The user should be able to say "yes, that" and move on, or push back with specifics.
- **Be relentless, not exhausting.** Push on vague answers ("it should be fast" → "p99 under what, measured how?"). Stop pushing once the answer is concrete enough to act on.
- **Track open branches.** Keep a running mental (or written) list of decision branches you've opened and not yet closed. Don't let one get lost.

## Question Shape

Each question should look roughly like:

```
Q: <specific question about one decision>
   Context: <why this matters / what depends on it>
   My recommendation: <your best answer>
   Reasoning: <1–2 lines on why>
```

Keep it tight. The user is here to think, not to read essays.

## Decision-Tree Walk

Rough order of branches to resolve, top-down:

1. **Goal & success criteria** — what does "done" look like?
2. **Scope boundaries** — what's explicitly out?
3. **Hard constraints** — deadlines, budget, team size, existing tech, compliance.
4. **Non-functional targets** — scale, latency, availability, cost.
5. **Top-level shape** — major components and their responsibilities.
6. **Per-component decisions** — data model, APIs, storage, caching, queues.
7. **Failure modes** — what breaks first, and what's the blast radius?
8. **Roll-out** — migration, feature flags, rollback plan.
9. **What you'd revisit later** — known under-designed areas.

Skip a branch only if the user has already pinned it down concretely. Note the skip ("you already said X, moving on") so it's auditable.

## Closing the Interview

Stop when:

- Every open branch has a concrete answer the user has affirmed (or explicitly deferred).
- The user can describe the plan in their own words without hedging.
- Or the user calls it: "good, that's enough."

End with a short recap: the decisions made, the deferrals (with why), and the next action. If a `plan` or `system-design` doc exists, offer to update it.

## Common Pitfalls

1. **Asking three questions in one message.** The user answers the easy one and the others get lost. One at a time.

2. **Asking what the codebase already answers.** "What testing framework do you use?" — read `pyproject.toml` / `package.json` first.

3. **Open-ended questions with no recommendation.** "What should the API look like?" puts the work back on the user. Always propose something concrete they can accept or edit.

4. **Accepting vague answers.** "It needs to be reliable" is not an answer. Push to numbers, SLOs, or specific failure modes.

5. **Wandering branches.** Jumping from data model to deploy strategy to error handling without closing any one branch. Resolve before descending.

6. **Turning into implementation mid-grill.** The user's answer makes the path obvious — resist the urge to start coding. Finish the interview, then hand off to `plan` or normal execution.

## Verification Checklist

- [ ] Asked one question at a time
- [ ] Checked the codebase before asking anything answerable from files
- [ ] Every question included a recommended answer + reasoning
- [ ] All major decision branches reached a concrete answer or explicit deferral
- [ ] Vague answers were pushed on until concrete
- [ ] Closed with a recap of decisions, deferrals, and next action
- [ ] Did not start implementing during the interview
