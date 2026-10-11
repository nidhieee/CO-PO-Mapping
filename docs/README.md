# AttainX Living Documentation

Welcome to the AttainX documentation system. These documents are explicitly designed as dense, narrative explanations of *why* architectural decisions were made, how modules interact, and what known technical debt exists.

They are **living documents**. Any time a significant bug is fixed, a new architectural decision is made, or a structural change occurs, the relevant document's "Known issues" or "Open questions" sections should be updated, and an entry added to its "Implementation timeline".

## 1. Project Management

- [PLAN.md](PLAN.md) — **Start here.** The master plan, bug list, and single source of truth for all current and future work.
- [Shared Decisions](shared_decisions.md) — The log of all major architectural and workflow decisions (both answered and pending).
- [manav-backlog.md](manav-backlog.md) – tasks owned by Manav (backend)
- `templates/` – reference files the output must follow, e.g. `NBA_Data_Collection_Template_DLD_DJ.xlsx`, the layout for the class-level end-of-semester report (DEC-29)

## 2. Module Documentation

For a new developer onboarding to the project, please read the modules in this order:

1. [Setup and Architecture](setup-and-architecture.md) — How to configure your local `.env`, dependencies, the Next.js UI structure, and the FastAPI architecture.
2. [Database](database.md) — The PostgreSQL table structure, UUID keys, and ORM layer.
3. [Courses and Classes](courses-and-classes.md) — The foundational academic hierarchy and the Course Policy upload workflow.
4. [Assessments](assessments.md) — How students are tracked, question papers are extracted, and marks are ingested.
5. [AI and Parsing](parsing.md) — How the backend communicates with the local Ollama LLM and extracts unstructured data.
6. [Attainment](attainment.md) — The core math engine generating CO/PO attainment and Excel reports.
