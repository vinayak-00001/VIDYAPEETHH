# Vidyapeethh — Project Context

## 1. Overview

**Vidyapeethh** is an AI-powered university exam-preparation platform combining previous-year question papers (PYQs), syllabus analysis and AI-assisted study recommendations.

The initial goal is to help MAKAUT B.Tech students prepare using historical exam papers and the official syllabus.

## 2. Initial audience

- University: Maulana Abul Kalam Azad University of Technology (MAKAUT), West Bengal.
- Course: B.Tech only.
- Initial users: MAKAUT B.Tech students.
- Expansion to other courses or universities is a future possibility, not part of the initial scope.

## 3. Core product direction

### PYQ library
- Students can find previous-year question papers.
- Papers should be organised using relevant academic metadata such as branch, semester, subject, year and exam/session.
- Students should be able to view the original PDF and access readable extracted questions.

### Syllabus management
- The platform will use uploaded university syllabi.
- Subjects and topics need to be organised by the relevant academic structure.
- The data model must support subjects shared across branches and subjects offered in different semesters by different branches.

### Document and question analysis
- The project owner will provide question papers and syllabi.
- The system is intended to extract questions from scanned papers, associate questions with syllabus topics and identify similar questions across papers.
- Extracted text and AI analysis must remain traceable to the original source document.

### Exam preparation
The intended student experience includes:
- Viewing questions organised by subject and topic.
- Finding frequently repeated questions and topics based on available historical papers.
- Seeing historical marks/frequency analysis where the source data supports it.
- Receiving study-priority recommendations.
- Getting AI-generated answers and explanations.

These are product intentions; they should not be described as already implemented.

## 4. Academic data requirements

The university's academic structure is not a simple one-branch/one-semester mapping.

Examples of cases the system must support:
- The same subject may be present in multiple branches.
- A question paper may be available for CSE but not for AIML.
- Some questions in the CSE paper may also be relevant to AIML, while other questions may differ.
- A subject may be offered in 5th semester AIML and 7th semester CSE.

Therefore:
- A subject should have an identity independent of a single branch/semester offering.
- Branch and semester offerings should be represented separately from the subject itself.
- Every paper must retain its actual source branch, semester and other known metadata.
- Cross-branch paper recommendations must be labelled as related material, not misrepresented as official papers for the student's branch.
- Question matching should distinguish exact/near-identical matches from broader conceptual similarity.

## 5. Original PDFs and extracted questions

The intended platform should provide both:
1. The original uploaded/scanned question-paper PDF.
2. Readable, searchable questions extracted from that PDF.

The original PDF remains the source of truth. OCR and extraction can contain errors, so the system should allow extracted content to be checked and corrected. The exact OCR technology and review workflow have not yet been selected.

## 6. AI and analytics principles

- Use deterministic application/database logic to calculate question counts, frequency and marks distribution from stored data.
- Use AI for semantic question matching, syllabus-topic mapping, explanations, answer generation and study recommendations where appropriate.
- Do not rely on an LLM to invent or estimate historical statistics.
- Recommendations must be grounded in available papers and syllabus data.
- Clearly label historical patterns as insights, not guaranteed predictions.
- Preserve provenance so students or administrators can trace an extracted question or recommendation to its source.

## 7. Selected technology stack

| Layer | Selected technology |
|---|---|
| Frontend | Next.js + TypeScript |
| Backend | Python + FastAPI |
| Database | PostgreSQL |
| UI design workflow | Google Stitch |
| Code editor | Visual Studio Code |
| AI coding guidance | ChatGPT provides direction and implementation guidance |
| Version control / collaboration | Public GitHub repository |

The AI model/provider, OCR engine, file storage, authentication, hosting and deployment choices are **not yet decided**.

## 8. Development approach

- Build only what is needed for the first useful version.
- Make technical decisions when enough information is available.
- Avoid premature complexity and infrastructure.
- Understand product requirements and architecture before implementing them.
- Develop in small, testable steps.
- Keep the codebase understandable and suitable for future contributors.

## 9. Repository information

- Project name: Vidyapeethh
- GitHub repository: `vinayak-00001/VIDYAPEETHH`
- Visibility: Public
- Default branch: `main`

## 10. Current status

### Finalised
- Project name: Vidyapeethh.
- Initial audience: MAKAUT B.Tech students.
- Product direction: PYQ library plus AI-assisted exam preparation.
- Both original PDFs and extracted questions are intended to be available.
- Academic data must support shared subjects and cross-branch/cross-semester offerings.
- Related papers must retain and display their original academic metadata.
- Selected stack: Next.js + TypeScript, Python + FastAPI, PostgreSQL.
- Frontend design workflow: Google Stitch.
- Coding environment: Visual Studio Code.
- Public GitHub repository.

### Not yet decided
- Detailed MVP feature list and release boundary.
- Exact database schema.
- AI model/provider and integration design.
- OCR/document-processing technology and workflow.
- File storage solution.
- Authentication and user roles.
- Hosting, deployment and production infrastructure.
- Detailed UI/UX and page structure.
- Data sourcing, permissions and publication process for question papers.

Do not silently convert undecided items into project requirements. Discuss and decide them when they become necessary.
