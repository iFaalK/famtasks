# 1. Record architecture decisions

Date: 2026-12-15

## Status

Accepted

## Context

Two people build FamTasks over four sprints. Decisions made in chat get lost, and later
questions ("why does nginx keep the prefix?", "why is the API camelCase?") have no answer.

## Decision

We record architecturally significant decisions as ADRs in `docs/adr/`, numbered
`NNNN-title.md`, with the sections Status, Context, Decision, Consequences. An ADR is not edited
after acceptance; a later ADR supersedes it.

## Consequences

Each significant change (new service, contract change, infrastructure choice) comes with a short
ADR in the same pull request.
