# AGENTS.md

## Purpose

This file contains the working instructions for AI coding agents contributing to Vidyapeethh. Follow these instructions whenever working in this repository.

## 1. Project source of truth

- Read `PROJECT_CONTEXT.md` before making project changes.
- Treat decisions explicitly marked as finalized in `PROJECT_CONTEXT.md` as the current source of truth.
- If the repository's implementation conflicts with the documented decisions, do not silently rewrite either. Explain the conflict and ask before making a significant change.
- Do not assume that a proposed, planned, or undecided feature has been approved.

## 2. Product scope

Vidyapeethh is an AI-powered university exam-preparation platform. The initial audience is MAKAUT B.Tech students.

The initial product direction combines:
- A previous-year question paper (PYQ) library.
- Original scanned PDF access and readable extracted questions.
- Syllabus-aware question organisation and analysis.
- AI-assisted question/topic matching and study recommendations.

Do not expand the target audience, add unrelated products, or introduce major features unless explicitly requested.

## 3. Academic data rules

The academic structure must support shared subjects and cross-branch/cross-semester offerings.

- A subject may be offered to multiple branches and in different semesters.
- Do not assume a subject belongs to exactly one branch or one semester.
- Preserve the original metadata of every paper: its actual branch, semester, subject, exam/session and year where known.
- A paper from one branch must never be presented as an official paper of another branch.
- Related papers may be shown to students, but clearly label their original branch and semester.
- Distinguish identical questions from conceptually similar questions and unrelated questions.
- Do not merge different subjects merely because their names are similar.
- Keep links between source documents, extracted questions and analysis so results can be checked against the original paper.

## 4. Evidence and AI behaviour

- Never invent question-paper content, syllabus topics, exam years, marks, branch/semester metadata or frequency statistics.
- Historical frequency and marks statistics must be calculated from stored, verified data using deterministic application/database logic, not guessed by an LLM.
- Use AI for tasks such as OCR correction assistance, semantic matching, syllabus-topic mapping, explanations and answer generation where appropriate.
- Treat AI matches and extracted content as fallible. Support review/correction where needed and preserve source traceability.
- Clearly distinguish verified facts, AI-generated suggestions and uncertain results.
- Never describe historical trends as guaranteed predictions of future exam questions.
- If source data is missing or ambiguous, report that limitation rather than filling gaps with guesses.

## 5. Technical direction

The currently selected stack is:
- Frontend: Next.js + TypeScript.
- Backend: Python + FastAPI.
- Database: PostgreSQL.

Other implementation choices (including AI provider/model, OCR engine, storage, authentication, hosting and deployment) are not yet finalised. Do not choose or add these prematurely. When a decision becomes necessary, explain the options and trade-offs and request approval if it materially affects architecture, cost, security or future compatibility.

## 6. Coding and repository practices

- Inspect the existing repository before changing files.
- Follow the conventions and structure already present in the codebase.
- Prefer the smallest change that correctly completes the requested task.
- Keep code readable, modular and maintainable; avoid unnecessary abstractions.
- Do not add dependencies, services, infrastructure, folders or features without a clear need.
- Never commit secrets, API keys, passwords, private credentials or real `.env` files. Use an appropriate example environment file with placeholder values when needed.
- Validate and safely handle user-uploaded files. Do not trust file names, MIME types or document contents.
- Use parameterised database queries and appropriate input validation.
- Add or update tests for meaningful behaviour and bug fixes.
- Do not claim tests, builds or commands passed unless you actually ran them and observed success.
- Do not delete user data, overwrite substantial work or perform destructive operations without explicit approval.

## 7. Required working process

For each task:

1. Read the relevant project context and inspect the existing code.
2. Restate the requested outcome briefly.
3. Identify the files and components likely to change.
4. Give a short implementation plan before substantial changes.
5. Implement only the requested scope.
6. Run relevant tests, linting or build checks when available.
7. Report files changed, checks actually run, results and any remaining issues.

Ask a concise clarification question when a missing requirement blocks safe or correct implementation. Do not ask questions whose answers are already documented.

## 8. Scope and decision control

- Do not silently change finalized product or technology decisions.
- Do not treat suggestions as approved requirements.
- Do not build future features just because they might eventually be useful.
- If a new requirement conflicts with an existing decision, explain the conflict and ask the project owner.
- Keep the implementation appropriate for an early-stage MVP. Do not introduce microservices, Kubernetes, complex queues or premature scaling infrastructure without a demonstrated need.

## 9. Communication

Be direct and factual. Explain important trade-offs in plain language. Do not fabricate progress, external research, test results or implementation details.
