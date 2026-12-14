# Vidyapeethh — Project Context

## 1. Overview

**Vidyapeethh** is an AI-powered university exam-preparation platform combining previous-year question papers (PYQs), syllabus analysis, question discovery and AI-assisted learning.

The initial goal is to help MAKAUT B.Tech students prepare for examinations using historical question papers and official university syllabi.

The platform will initially focus exclusively on MAKAUT B.Tech students.

## 2. Initial Audience

- University: Maulana Abul Kalam Azad University of Technology (MAKAUT), West Bengal.
- Course: B.Tech only.
- Initial users: MAKAUT B.Tech students.
- Expansion to other courses or universities may be considered in the future but is outside the current scope.

## 3. Product Scope and Release Plan

### Stage 1 — Initial Release

Stage 1 will include:

**Student-facing platform**
- Browse MAKAUT B.Tech subjects.
- View and download original question-paper PDFs.
- Read extracted, searchable questions.
- Search questions and subjects.
- Discover questions organised by syllabus topics.
- Discover relevant questions across different branches and semesters.
- Apply strict branch, semester and subject filters.
- View repeated-question and topic-frequency statistics based on available historical papers.
- Access AI-generated answers and explanations.

**Admin Dashboard**
- Manage academic information such as branches, semesters, subjects and syllabi.
- Upload original question-paper PDFs and syllabi.
- Enter and manage examination metadata.
- Review extracted questions.
- Correct OCR and extraction mistakes.
- Review syllabus-topic mappings.
- Approve and publish content.
- Monitor website usage and traffic through private analytics.

**Access**
- Students can browse and use the platform without creating an account.
- Mandatory student login will not be required in Stage 1.
- Admin access will be restricted to authorised administrators.

### Stage 2 — Future Expansion

The following features are deferred and must not be implemented as Stage 1 requirements:

- Optional student accounts.
- Personal study-progress tracking.
- Daily study activity and history.
- Personal saved questions.
- Personalised learning features based on an individual student's activity.

Stage 2 will be considered after the initial platform is launched and its usage is understood.

## 4. Core Academic Data Requirements

MAKAUT's academic structure cannot be represented as a simple one-branch/one-semester mapping.

The system must support:

- The same subject being offered in multiple branches.
- The same subject being offered in different semesters by different branches.
- Papers being available for one branch but unavailable for another.
- Different questions from the same paper being relevant to different academic syllabi.
- One question being relevant to multiple branch/semester syllabi.

### Subject identity

A subject's identity will use both:

- Official MAKAUT subject code, where available.
- Official subject name.

The system must not automatically merge subjects based only on matching names.

Records with uncertain or conflicting subject codes and names must be flagged for manual review.

### Subject offerings

A subject must be represented independently of its branch and semester offering.

For example:

| Subject | Branch | Semester |
|---|---|---|
| Machine Learning | AIML | 5 |
| Machine Learning | CSE | 7 |

These can be separate academic offerings associated with the same subject identity, provided their official subject information supports that relationship.

### Question-paper identity and metadata

Every question paper must retain its original academic information, including:

- Original branch.
- Original semester.
- Subject code, where available.
- Subject name.
- Examination type.
- Examination year.
- Session, where applicable.
- Original PDF reference.

The system must support all available MAKAUT semester examination papers, not just Mid Semester and End Semester examinations.

Examination type should be stored flexibly so additional official examination categories can be supported.

A paper must never be misrepresented as belonging to a branch or semester other than its actual source.

## 5. Cross-Branch Question Discovery

Cross-branch question discovery is a core feature of Vidyapeethh.

Students should not be restricted to questions from papers belonging only to their own branch or semester.

### Example

A 5th-semester AIML student searches for Machine Learning.

The platform may show relevant questions from:

- 5th-semester AIML papers.
- 7th-semester CSE papers.
- Other MAKAUT B.Tech offerings whose questions match the student's relevant syllabus.

Questions should be organised by syllabus topics.

Each question must display its original source information, such as:

- 5th Semester — AIML.
- 7th Semester — CSE.

### Matching rules

- Question discovery should be based on syllabus relevance, not just the original branch or semester.
- A question may be relevant to multiple syllabi.
- One extracted question should not be duplicated just because it maps to multiple syllabi.
- The original paper, branch, semester and examination details must always be preserved.
- High-confidence syllabus matches may appear automatically.
- Uncertain matches must be flagged for manual review.
- Exact or near-identical question matches must be distinguished from broader conceptual similarity.

### Student filters

Students should have two ways to discover questions:

**Topic-based discovery (default)**

- Search for a subject.
- Discover questions from relevant MAKAUT offerings.
- View questions organised by syllabus topic.
- See the original branch and semester of each question.

**Strict academic filtering**

Students can restrict results using:

- Branch.
- Semester.
- Subject.

When strict filters are applied, only questions belonging to the selected academic offering should appear.

## 6. Original PDFs and Extracted Questions

The platform must provide both:

1. The original uploaded/scanned question-paper PDF.
2. Readable, searchable questions extracted from that PDF.

The original PDF remains the source of truth.

The system should:

- Extract questions from uploaded papers.
- Preserve the relationship between each extracted question and its source paper.
- Support OCR and extraction correction.
- Allow administrators to review extracted content before publication.
- Preserve question numbering and available marks information where possible.

OCR and AI extraction can contain mistakes. Extracted content must not automatically be treated as correct without the appropriate review process.

The selected document-processing stack is PyMuPDF for digital PDF text extraction, OpenCV for scanned image preprocessing (grayscale conversion, noise removal, thresholding, deskewing), and Tesseract for scanned PDF OCR.

## 7. Syllabus Management and Question Analysis

The project owner will manage the uploaded university syllabi and question papers.

The system is intended to:

- Organise syllabi by their relevant branch and semester.
- Organise subjects and their topics.
- Extract questions from original papers.
- Identify the subject and relevant syllabus topics for each question.
- Map questions to one or more relevant syllabi.
- Identify repeated and semantically similar questions.
- Preserve the source and provenance of all extracted content.

A question-to-syllabus mapping should retain enough information to identify which syllabus, branch, semester and topic it relates to.

## 8. AI and Analytics Principles

AI should improve question discovery and exam preparation without inventing academic information.

### AI responsibilities

AI may be used for:

- Semantic question matching.
- Syllabus-topic identification.
- Cross-branch question relevance.
- AI-generated answers and explanations.
- Study-priority recommendations based on available academic data.

### Deterministic application responsibilities

Normal application and database logic must calculate:

- Question counts.
- Question frequency.
- Repeated-question statistics.
- Historical marks distributions.
- Paper counts.
- Visitor and usage analytics.

An LLM must not invent or estimate historical statistics.

### Reliability requirements

- Recommendations must be grounded in available question papers and syllabi.
- Uncertain AI mappings must be flagged for manual review.
- Historical patterns must be presented as insights, not guaranteed examination predictions.
- Extracted questions and AI-generated insights must remain traceable to their source documents.
- The system must distinguish verified academic content from AI-generated content.

### Shared AI answer caching

To operate within a ₹0 initial budget and avoid redundant AI calls, Vidyapeethh uses a centralized, persistent PostgreSQL answer cache:

- Generate an answer once and reuse it whenever a student request has the same answer requirements.
- Differentiate cached answer variants by mark allocation (e.g., 1, 2, 5, 10, 15 marks), language, syllabus version, and answer format.
- Prevent duplicate AI generation when multiple requests arrive simultaneously for the same unanswered question.
- Maintain separate answer statuses (`ai_generated`, `admin_reviewed`, `verified`) and never automatically classify AI-generated answers as verified.

## 9. Admin Dashboard

A dedicated Admin Dashboard is required in Stage 1.

It will allow the project owner or authorised administrators to:

### Academic management
- Manage branches and semesters.
- Manage subjects and subject codes.
- Manage subject offerings.
- Upload and manage syllabi.

### Question-paper management
- Upload original PDFs.
- Enter examination metadata.
- Manage uploaded papers.
- View extraction status.

### Content review
- Review extracted questions.
- Correct extraction and OCR errors.
- Review syllabus-topic mappings.
- Flag uncertain mappings.
- Approve and publish content.

### Private website analytics

The Admin Dashboard should provide usage analytics, including:

- Total visitors.
- Estimated unique visitors.
- Daily, weekly and monthly traffic.
- Most visited subjects and topics.
- Most viewed and downloaded papers.
- New and returning visitor trends, where measurable.

Analytics must use genuine collected data. Visitor counts, visits and page views must be treated as different metrics.

Privacy-conscious analytics should be used. Personal student information must not be exposed through public statistics.

A public Impact Dashboard is not required in Stage 1. The project owner may decide to publish selected aggregate statistics later, once sufficient real usage data has been collected.

## 10. Authentication and Access

### Stage 1

- Student browsing does not require login.
- Students can access available learning content as guests.
- Admin functionality must require authorised access.
- Administrative permissions must be separate from ordinary student access.

### Stage 2

Optional student accounts and personal progress tracking are deferred.

The authentication provider and exact implementation approach are not yet decided.

## 11. Selected Technology Stack

| Layer | Selected technology |
|---|---|
| Frontend | Next.js + TypeScript |
| Backend | Python + FastAPI |
| Database | PostgreSQL (local PostgreSQL during development) |
| Data validation | Pydantic |
| PDF text extraction | PyMuPDF |
| Scanned PDF OCR & preprocessing | Tesseract + OpenCV |
| AI provider (initial) | Google Gemini API (free-tier model, configurable) |
| Open-weight AI experiments | Ollama + small quantized models (local evaluation) |
| File storage (Stage 1 initial) | Local filesystem behind a swappable storage interface |
| Admin authentication (Stage 1) | FastAPI JWT / HTTP-only cookie session with hashed admin credentials |
| UI design workflow | Google Stitch |
| Code editor | Visual Studio Code |
| AI coding guidance | ChatGPT |
| Version control / collaboration | Public GitHub repository |

### Infrastructure and Cost Policy

- Initial development operates on a **₹0 budget**. Do not introduce paid infrastructure, cloud GPUs, or paid subscriptions without explicit approval.
- Develop and test locally using local PostgreSQL, local document storage, and free-tier Gemini API quotas with persistent answer caching.

The following technical choices remain undecided:

- Hosting and deployment.
- Production infrastructure.
- Exact analytics implementation and privacy approach.
- Exact question-matching confidence thresholds.

## 12. Development Approach

- Build only what is needed for Stage 1.
- Prioritise a useful and reliable first release.
- Finalise requirements before implementing major features.
- Make technical decisions when enough information is available.
- Avoid premature complexity and unnecessary infrastructure.
- Develop in small, testable steps.
- Keep the codebase understandable and suitable for future contributors.
- Do not implement Stage 2 features unless explicitly approved.
- Do not silently change finalized product or architectural decisions.

## 13. Repository Information

- Project name: Vidyapeethh.
- GitHub repository: `vinayak-00001/VIDYAPEETHH`.
- Visibility: Public.
- Default branch: `main`.

## 14. Current Project Status

### Finalised decisions

- Project name: Vidyapeethh.
- Initial audience: MAKAUT B.Tech students.
- Initial release: Stage 1.
- Product direction: PYQ library plus AI-assisted exam preparation.
- Original PDFs and extracted questions will both be available.
- Subjects will be identified using official subject code and name, with manual review for uncertain matches.
- Subjects will be independent of branch and semester offerings.
- Questions can be discovered across branches and semesters based on syllabus relevance.
- Questions will be organised by syllabus topics.
- Original question-paper branch and semester will always be preserved.
- High-confidence cross-syllabus matches may appear automatically.
- Uncertain matches will be flagged for manual review.
- Strict branch, semester and subject filters will be available.
- All available MAKAUT semester examination paper categories will be supported.
- Question-paper uploads will be managed by the project owner or authorised administrators.
- A dedicated Admin Dashboard is required.
- Private website analytics will be available in the Admin Dashboard.
- Student browsing will not require mandatory login.
- Public Impact Dashboard is deferred.
- Student accounts and personal progress tracking are deferred to Stage 2.
- Selected stack: Next.js + TypeScript, Python + FastAPI, PostgreSQL, Pydantic, PyMuPDF, OpenCV, Tesseract, Google Gemini API (free tier) + local Ollama evaluation.
- Initial budget policy: ₹0 budget (local PostgreSQL, local PDF storage behind a swappable interface, centralized PostgreSQL shared AI answer caching).
- Stage 1 admin authentication: FastAPI JWT / HTTP-only cookie session with hashed admin credentials.
- Frontend design workflow: Google Stitch.
- Coding environment: Visual Studio Code.
- Public GitHub repository.

### Still undecided

- Hosting and deployment.
- Production infrastructure.
- Exact analytics implementation and privacy approach.
- Data sourcing, permissions and publication process for question papers and syllabi.
- Exact question-matching methodology and confidence thresholds.
- Exact Vision AI provider/model for hybrid document extraction (see [DOCUMENT_PROCESSING_CONTEXT.md](file:///Users/vinayakchaubey01/vidyapith%20/DOCUMENT_PROCESSING_CONTEXT.md)).

Do not silently convert undecided items into project requirements. Discuss and decide them when they become necessary.

**This document is the source of truth for the current finalized product requirements and project context.**
