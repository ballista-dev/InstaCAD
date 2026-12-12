# 034 amendment A1: verify the full run on `main`, after landing

**Status:** Approved 2026-12-11 (owner: "Yes, push") · **Date:** 2026-12-11 · **Source:** Codex code review round 1, finding 1.

## Change

R4.a said: "A `workflow_dispatch` full run on the candidate branch reaches pytest on Linux and Windows, uploads two
XML artifacts, and lists failures in the summary. A deliberately failing test (one-time, on the branch, reverted)
shows in the summary and the artifact."

GitHub starts a workflow by hand only when the workflow file is on the default branch (stated by the reviewer;
**Unverified** in GitHub's docs, and it is how the `release` and `docker` workflows are started today: from `main`).
So the full run cannot be dispatched on `ci/034` before landing.

New R4.a: the fast jobs are verified on the branch `ci/034` (R3.a, R3.b) before `main` moves. After `main` has the
workflow, one `workflow_dispatch` full run on `main` must reach pytest on Linux and Windows, upload two XML artifacts
and list failures in the summary. The deliberately failing test is shown with the fast job on the branch (one commit,
reverted before landing), not with the full job.

## Why this is safe

The full job never gates `main`: a nightly failure does not touch the `docker` workflow that Glama reads (R4). Landing
before the full run only delays that evidence.

## Go/no-go

Unchanged in substance: the fast jobs on the branch; the full jobs reach pytest after landing.
