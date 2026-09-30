# AttainX Living Documentation

Welcome to the AttainX documentation system. These documents are explicitly designed as dense, narrative explanations of *why* architectural decisions were made, how modules interact, and what known technical debt exists.

They are **living documents**. Any time a significant bug is fixed, a new architectural decision is made, or a structural change occurs, the relevant document's "Corrections" or "Open Questions" sections should be updated, and an entry added to its "Implementation Timeline".

## Reading Order

For a new developer onboarding to the project, please read the modules in this order:

1. [Environment Setup](environment-setup.md) — How to configure your local `.env` and dependencies (PostgreSQL/Supabase, Ollama).
2. [Frontend Architecture](frontend-architecture.md) — The Next.js UI structure and its current (disconnected) mock-data state.
3. [Database Schema](database-schema.md) — The PostgreSQL table structure, UUID keys, and ORM layer.
4. [Courses & Classes](courses-classes.md) — The foundational academic hierarchy.
5. [Students & Assessments](students-assessments.md) — How students are tracked and evaluations are structured.
6. [Course Policy Parsing](course-policy-parsing.md) — The AI pipeline for extracting outcomes and mappings from PDFs.
7. [Question Paper Parsing](question-paper-parsing.md) — The AI pipeline for extracting questions and CO tags.
8. [Marks Processing](marks-processing.md) — Ingesting Excel mark sheets and upserting students.
9. [Attainment Calculation](attainment-calculation.md) — The core math engine generating CO/PO attainment reports.
10. [AI Integration](ai-integration.md) — How the backend communicates with the local Ollama LLM.
