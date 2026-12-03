# ADR 0003: No LangChain or LangGraph

Status: accepted

## Context
The standard lists LangGraph and LangChain for agent orchestration. This lab's subject is the
resilience of calls to one dependency, and that dependency is a deterministic fixture.

## Decision
The resilience patterns are plain Python modules: a breaker, a retry policy, a bulkhead, a timeout and
a fallback, composed by `app/resilience/stack.py`. No agent framework is used.

## Consequences
- Each state transition is a function call that a unit test can drive directly.
- A graph engine would add state machinery without adding protection logic.
- If a later project needs graph orchestration, this stack can sit behind a graph node.
