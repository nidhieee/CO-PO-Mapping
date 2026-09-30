# Frontend Architecture

This document describes the structure and state of the Next.js frontend application.

## Design & Architecture

The frontend is built using Next.js 16.2 (App Router), React 19, and Tailwind CSS. The folder structure follows standard App Router conventions, with dynamic routes for deep linking: `/[courseSlug]/[classSlug]/[assessmentSlug]`.

State management is entirely localized using React Context (`DataProvider.tsx`). This context provider currently initializes with hardcoded JSON fixtures (`mock/dashboard.json`, `mock/classes.json`) rather than fetching data from the FastAPI backend.

## Corrections & Bug Fixes

- **Complete Disconnection**: The single largest architectural issue is that the frontend and backend are completely disconnected. Zero HTTP calls (`fetch`, `axios`) exist in the frontend codebase to mutate or read data from the running Python backend. All CRUD operations (adding assessments, updating classes) merely modify transient React state and are lost upon page refresh.
- **Hardcoded Analytics**: The charts (`WorkspaceChartsSection.tsx`) and tables (`WorkspaceTablesSection.tsx`) render hardcoded mock data constants regardless of which assessment is being viewed.

## Open Questions / Deferred

- **Routing Paradigms (Slug vs UUID)**: The frontend relies on human-readable "slugs" in its URLs and state objects (e.g., `course_slug`). The backend database strictly uses UUIDs as primary keys and has no notion of slugs. 
  - **Decision Made:** We will migrate the frontend routing to use UUIDs (`/courses/[uuid]`) to align with the backend, rather than altering the backend schema to support slug generation and indexing.
- **Error Handling & Loading States**: Because the frontend relies on synchronous mock data, it completely lacks `Suspense` boundaries, loading spinners, and `try/catch` error handling logic. This will require significant UI rework during the API integration phase.

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | Initial Next.js App Router scaffolding and static UI component creation. |
| 2026-09-05 | Documented the critical API disconnection and finalized the decision to migrate routing from Slugs to UUIDs. |
