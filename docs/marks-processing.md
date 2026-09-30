# Marks Processing

This module handles the ingestion and parsing of student mark sheets (Excel format) and correlates them with the extracted questions.

## Design & Architecture

The entry point is `backend/routes/marks.py`, delegating to `backend/services/marks_upload_service.py` and the parsing logic in `backend/modules/marks/marks_service.py`. The system processes `.xls` and `.xlsx` files using `pandas` and `openpyxl`.

The core responsibility of this module is to map columns in an Excel sheet (representing questions) to the `Question` records already residing in the database for a given assessment. It implicitly creates `Student` records via Upsert logic based on the `roll_number` found in the rows.

## Corrections & Bug Fixes

- **Silent Parsing Failures**: The parser wraps sheet processing in a generic `except Exception` block that returns a `{"status": "success"}` dictionary with an embedded error string. Because the outer service only checks if `status != "success"`, complete parsing failures are silently swallowed, resulting in zero marks being uploaded without alerting the user.
- **Dead Attainment Code**: Early versions of the marks module included functions like `calculate_question_attainment` and `calculate_co_attainment`. These are completely unused and unsafe (they contain zero-division bugs). All attainment logic has been correctly relocated to the dedicated `attainment` module.

## Open Questions / Deferred

- **Student Uniqueness**: Students are identified uniquely by `roll_number` within a `class_id`. The system assumes the Excel sheet's roll numbers are perfectly consistent across different assessments. Typographical errors in the sheet could spawn duplicate student records.
- **Memory Inefficiency**: To count uploaded students, `marks_upload_service.py` fetches all distinct IDs into a Python list rather than running a SQL `COUNT` aggregate.

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | Initial Excel parser and marks persistence layer created. |
| 2026-09-05 | Identified silent failure patterns and dead legacy code in the parsing logic. |
