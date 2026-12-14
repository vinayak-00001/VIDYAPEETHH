# VIDYAPEETHH — PROJECT CONTEXT
## Document Processing & Intelligent Syllabus/PYQ Extraction

**Purpose:** This document establishes the agreed requirements and architecture for Vidyapeethh's document-processing system. Any AI coding agent working on this project must follow this context and must not invent implementation details.

---

# 1. Project Overview

Vidyapeethh is an AI-powered MAKAUT B.Tech Previous Year Question (PYQ) platform.

The initial target is MAKAUT-affiliated B.Tech courses in West Bengal.

The platform should allow students to:
- Search PYQs by subject.
- Find questions across different branches and semesters.
- View questions organized by groups, marks, and topics.
- Identify frequently repeated questions.
- Understand topic-wise question distribution and weightage.
- Access answers and syllabus mappings.

Administrators should be able to upload question papers and complete semester syllabi without manually entering every question, unit, or topic.

# 2. Current Technology Stack

Budget constraint: ₹0 initially.

| Component | Technology |
|---|---|
| Frontend | Next.js + TypeScript |
| Backend | Python + FastAPI |
| Database | PostgreSQL |
| Digital PDF extraction | PyMuPDF |
| Image processing | OpenCV + Pillow |
| Traditional OCR | Tesseract |
| Document understanding | Multimodal / Vision AI |
| Text parsing | Python + Regex |

Do not introduce paid infrastructure or services without discussing their cost and availability first.

# 3. Core Document Processing Requirement

The administrator must be able to upload:
- Digital PDFs.
- Scanned PDFs.
- Screenshots of documents.
- Individual syllabus documents.
- Complete semester syllabus documents containing multiple subjects.
- Previous-year question papers.

The experience should be similar to uploading a document to ChatGPT or Claude.

The administrator should not have to manually enter every question, subject, unit, module, or topic.

The system must understand the uploaded document and produce structured, editable information.

# 4. Agreed Hybrid Document Processing Architecture

We have decided to use a hybrid document-processing architecture.

The guiding principle:

**Use traditional tools where they are reliable and Vision AI where visual understanding is required.**

## 4.1 Digital PDFs

Use PyMuPDF to extract embedded text directly.

Do not unnecessarily run OCR or Vision AI on a digital PDF with a usable text layer.

## 4.2 Scanned PDFs and screenshots

Our preferred approach is direct Vision AI processing.

Pipeline:

1. Render PDF pages as images when necessary.
2. Apply image preprocessing only when useful.
3. Send page images to a vision-capable AI model.
4. Ask the model to identify text, document structure, and relevant information.
5. Request structured JSON output.
6. Validate the extracted information.
7. Send uncertain results for additional processing or human review.

Tesseract remains available as a local OCR fallback.

**Initial Provider Decision:** **Google Gemini Free Tier** (`gemini-3.5-flash-lite`, configured via `VISION_AI_PROVIDER=auto` + `GEMINI_API_KEY`) is selected as the initial Vision AI adapter for scanned PDFs and screenshots, with automatic fallback to local OpenCV + Tesseract if `GEMINI_API_KEY` is absent or quota/rate limits are reached. Keep the provider swappable behind `VisionExtractionProvider`.

## 4.3 Traditional OCR fallback

Current OCR implementation uses:
- OpenCV.
- Pillow.
- Tesseract.

Existing preprocessing techniques include:

| Technique | Purpose |
|---|---|
| 400 DPI rendering | Preserve document details |
| Grayscale | Simplify image information |
| Deskewing | Correct tilted pages |
| CLAHE | Improve local contrast |
| Dark-mode inversion | Convert light text on dark background |
| 2x upscaling | Enlarge small characters |
| Otsu thresholding | Separate text from background |

These are available techniques, not mandatory operations for every image.

Choose preprocessing based on document quality.

Remember that upscaling cannot recreate information absent from the original image.

# 5. Why We Need Vision AI

The existing traditional pipeline has limitations on noisy scans where Tesseract confuses characters such as `(b)` vs `(6)` or smudged Roman numerals `(ii)`.

Vision AI can use visual layout and surrounding context to interpret unclear characters and document structure.

However, Vision AI can also hallucinate or incorrectly infer missing information.

Never assume its output is automatically correct.

# 6. Common Structured Extraction Pipeline

Regardless of whether the input is a digital PDF or scanned document, both processing paths must eventually produce a common structured representation.

The common pipeline should include:

1. Document classification.
2. Text and visual information extraction.
3. Structural interpretation.
4. Question and syllabus parsing.
5. Validation.
6. Admin verification when required.
7. Database persistence.

Do not create two unrelated database structures for digital and scanned documents.

Keep source information and extraction metadata so that results can be traced back to their original pages.

# 7. PYQ Extraction Requirements

The system must identify and extract:

- Examination questions.
- Main question numbers.
- Sub-question markers.
- Group A, B, C and other applicable groups.
- Marks, including formats such as `[2]`, `[5]`, `[2+3]`.
- Question text.
- Page references.
- Subject information.
- Examination year, when available.

Preserve the original extracted text and source references.

Do not silently discard questions that cannot be parsed.

# 8. Whole-Semester Syllabus Upload — Core Requirement

This is an explicit product requirement.

The administrator must be able to upload an entire semester's syllabus in one operation.

A single uploaded document may contain multiple subjects.

The system must automatically identify and extract the individual subjects, including:
- Subject name.
- Subject code / paper code.
- Branch.
- Semester.
- Individual units or modules.
- Topics and subtopics.
- Relevant subject metadata.

## 8.1 Important flexibility

Do not assume every subject contains exactly five units. Preserve the actual organization of the source syllabus.

## 8.2 Multiple subjects in one PDF

The system must detect subject boundaries, identify each subject, extract corresponding units/modules and topics, validate extracted structure, and present all subjects for admin review without mixing topics across subjects.

## 8.3 Individual syllabus upload

Both individual and whole-semester uploads must use the same underlying extraction architecture.

# 9. Validation and Error Handling

Do not blindly trust OCR, Vision AI, or regex.

Validation should identify:
- Missing question numbers.
- Missing sub-question markers.
- Suspicious marks.
- Merged questions.
- Duplicate questions caused by extraction errors.
- Missing subjects.
- Missing units or modules.
- Topics associated with the wrong subject.
- Incomplete or unreadable text.
- Inconsistent document structure.

When uncertainty cannot be resolved automatically, flag the content for administrator review.

Never silently invent missing question text, marks, subject codes, or syllabus topics.

# 10. Admin Review Workflow

The administrator must be able to review extracted information before publishing it, including editing subjects/codes, adding/removing units, editing topics/questions/markers/marks, viewing source document/page, approving, and publishing (draft vs published).

# 11. Database and Traceability

Use PostgreSQL for structured information, preserving source metadata to trace extracted items to original PDFs and pages, and distinguishing:
- Original extracted content.
- AI-interpreted content.
- Administrator-corrected content.
- Approved/published content.

# 12. Cost Optimization

- PyMuPDF for digital PDFs.
- Local OCR as a fallback.
- Direct Vision AI for scanned documents when a suitable free service is available.
- Process individual pages or manageable batches.
- Avoid repeatedly processing unchanged documents.
- Cache extraction results.
- Store verified results.
- Reprocess only pages requiring correction.
- Keep manual review available.

# 13. Implementation Strategy

- **Phase 1 — Document classification:** Digital vs scanned vs mixed PDFs, render pages when needed.
- **Phase 2 — Text extraction:** PyMuPDF + direct Vision AI interface + Tesseract fallback.
- **Phase 3 — Structured extraction:** Questions, sub-questions, groups, marks, subjects, and syllabus sections into a common schema.
- **Phase 4 — Validation:** Structural validation, incomplete/uncertain flags, source-page references.
- **Phase 5 — AI integration and optimization:** Finalize Vision AI provider based on actual testing, structured outputs, retries/fallback, caching.
- **Phase 6 — Admin interface:** Whole-semester and individual syllabus uploads, extracted subjects/units review, corrections, approval.
- **Phase 7 — Database integration:** Persist verified data, document traceability, draft and published states.

# 14. Engineering Rules for the AI Coding Agent

1. Inspect the existing codebase before making changes.
2. Read existing project documentation and database models.
3. Do not assume a feature is already implemented just because it appears in this document.
4. Do not overwrite working functionality unnecessarily.
5. Do not introduce a new framework or paid service without justification.
6. Do not invent API endpoints, database tables, environment variables, or model capabilities.
7. Do not silently accept incomplete AI extraction.
8. Use structured outputs with validation.
9. Preserve source documents and page references.
10. Keep extraction logic modular and testable.
11. Test against real MAKAUT question papers and syllabus documents.
12. Report what was implemented, what was tested, and what remains incomplete.
13. Clearly distinguish verified facts from assumptions.
14. Ask for clarification when a major architectural decision is not established.
15. Never claim successful implementation without actually testing it.

# 15. Open Engineering Decisions

The hybrid architecture and initial Vision AI provider (**Google Gemini Free Tier** with local Tesseract fallback) are agreed upon, while final extraction confidence thresholds, multi-subject semester syllabus endpoints, and production scaling choices remain open engineering decisions.
