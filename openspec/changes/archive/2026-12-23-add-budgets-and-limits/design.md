# Design

## Context

LiteLLM keeps the spend and the rate counters in Redis, and writes the spend to
PostgreSQL in batches.

## Goals / Non-Goals

- Goal: a budget is a limit, also during a failure of Redis.
- Non-goal: that no request ever goes over: the cost of an answer is known when it
  ends, so the last request may exceed the budget.

## Decisions

- **`fail_closed_budget_enforcement` stays off.** Its name suggests a check against
  PostgreSQL when Redis is down, but it also requires reserving the cost in Redis,
  so without it every request with a budget gets a 503. With the default, LiteLLM
  reads the spend from PostgreSQL or from its memory: exhausted budgets are still
  rejected and the others are served, even if LiteLLM restarts meanwhile.
- **An exhausted budget answers 422**, LiteLLM's own status, with the type
  `budget_exceeded`. Clients retry a 429 automatically, which would be useless here.

## Risks / Trade-offs

- Without Redis, simultaneous requests can exceed a budget by more than one request,
  because their cost is not reserved. Accepted, in exchange for not stopping the
  service.
