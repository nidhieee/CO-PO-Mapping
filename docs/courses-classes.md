# Courses & Classes

This module handles the core academic hierarchy: Courses (the subject definition) and Classes (the specific instance of a course being taught in a given academic year).

## Design & Architecture

The hierarchy is strictly `Course → Class`. A `Course` (e.g., "Database Management Systems") is a global entity defined by a unique `code` and `name`. A `Class` represents a specific offering of that course in a given `academic_year` (e.g., "TE-COMP-A").

The backend explicitly splits these two concepts to ensure that course-level metadata (like abbreviation and department) doesn't need to be duplicated for every class. The primary key for both models is a UUID (`backend/models/course.py`).

We chose to use UUIDs instead of auto-incrementing integers to prevent ID enumeration and ease distributed data generation. However, the frontend currently uses "slugs" (`course_slug`, `class_slug`) in its mock data and URL routing, which creates a known misalignment that must be addressed when integrating the two layers.

## Corrections & Bug Fixes

None yet; the backend implementation for courses and classes has been stable. However, an architectural review noted that `number_of_classes` is a computed field in the frontend `DataProvider.tsx` and doesn't map directly to a database column, emphasizing the need for robust data-mapping when the API client is built.

## Open Questions / Deferred

- **Slug vs. UUID Routing:** Should the frontend be refactored to use UUIDs in the URL (e.g., `/classes/[uuid]`), or should the backend be updated to store and query by a generated slug? The current decision is to migrate the frontend routing from slugs to UUIDs to match the established database schema.
- **Semester Storage:** The frontend `Course` type includes `semester`, but the backend `Course` model does not (it's on the `Class` model). The integration layer needs to resolve this data location.

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | Created core `courses` and `classes` tables via Alembic (`43657157521f`). |
| 2026-09-02 | Added cross-table ownership integrity constraints (`7edff4725479`). |
| 2026-09-05 | Documented module boundaries and identified slug-vs-UUID routing gap. |
