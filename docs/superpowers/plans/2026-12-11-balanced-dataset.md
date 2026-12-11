# Balanced Dataset Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans for integration; independent language-bank authoring may run in parallel under dispatching-parallel-agents.

**Goal:** Improve the authorized synthetic dataset while retaining balance and application compatibility.

**Architecture:** Versioned v1 archive plus deterministic Python standard-library generator, authored language banks, quality tests, and existing import/calibration/evaluation paths.

**Tech Stack:** Python, CSV/JSON, pytest; no new dependencies.

**Spec:** ../specs/2026-12-11-balanced-dataset-design.md

## Global constraints

Preserve 1,300 ticket IDs, 20 subcategories, 1,000/100/200 splits, 50/5/10 per subcategory, equal priority totals per split. Explicit synthetic provenance; no fabricated independent validation. Preserve unrelated working files.

## Review focus

- Changing application assignments must preserve duplicate identity and compatible KB references.
- New cases must not leak their root causes into training/KB or intake views.
- Generated files and classification policy must agree on hashes and taxonomy.
- Full priority matrix must preserve the existing runtime policy.
- Old evaluation reports must never be presented as current v2 measurements.

## Tasks

- [x] Write and run failing dataset quality tests against v1 (balance, overlap, application lookup, matrix, unseen cases, integrity).
- [x] Preserve v1 archive; author separate historical/validation/test phrases; implement deterministic build_dataset_v2.py and provenance manifest. Reuse existing converter.
- [x] Regenerate CSVs, runtime sources and catalog; recalibrate with validation only. Update fixture-specific tests for the revised application model.
- [x] Run quality and backend tests, regenerate memory evaluations into a v2 directory, document actual measured changes and remaining limitations.
- [x] Fresh review of generator, data integrity and claims; resolve actionable issues and rerun affected verification.

## Execution record

Execution is authorized by the user's request to start the previously discussed improvements. Routine reversible design choices are recorded here rather than asking for repeated approval. Work remains local and uncommitted unless separately requested. Original data will be preserved before changes.

Final verification: dataset quality gates passed, raw CSV/runtime parity and deterministic rebuild passed, 52 backend tests passed with 7 PostgreSQL skips, TypeScript and frontend build passed, and 3 browser workflows passed using installed Chrome. Independent review found and verified a fix for loss of attempted-action detail in 38 challenge cases. No further material findings. Local branch: codex/balanced-dataset-v2; no commit, push, deployment or database reseed.
