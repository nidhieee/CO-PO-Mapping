# AttainX — Attainment Calculation

This module is responsible for the core mathematical logic of computing Course Outcome (CO) and Program Outcome (PO) attainment based on student marks and defined thresholds.

## Design & Architecture

The attainment computation relies heavily on `backend/modules/attainment/attainment_service.py`, which is called by the API endpoint at `backend/routes/attainment.py` (via `backend/services/attainment_calc_service.py`). 

The logic flows as follows:
1. Fetch all processed questions and their mapped COs for an assessment.
2. Fetch the ingested student marks for those questions.
3. Compute the percentage of students scoring above a threshold (currently fixed at 40% of the question's max marks) to determine question attainment level.
4. Aggregate question attainment levels into an overall CO attainment score based on predefined institutional formulas.
5. Generate an Excel report summarizing the findings.

See [docs/marks-processing.md § Marks Processing](marks-processing.md) for how the inputs are generated.

## Corrections & Bug Fixes

- **Legacy Route Conflict**: We discovered two completely parallel implementations for calculating attainment. The legacy `POST /attainment` route in `main.py` runs independently from the new database-backed `routes/attainment.py` flow. The legacy route also suffers from a bug where it statically overwrites `output/Attainment_Report.xlsx`, causing concurrency and data-loss issues for concurrent users. The new API-driven flow properly isolates reports.
- **Disk Write Race Condition**: We identified a bug in `report_service.py` where the `.xlsx` file is written to disk *before* the DB transaction is committed. If a database constraint fails, the system creates orphaned files on the file system.

## Open Questions / Deferred

- **Dynamic Thresholding**: The 40% threshold for "success" on a question is currently hardcoded in the algorithm. Should this be a configurable parameter per Course Policy or per Assessment? 
- **Report Storage Strategy**: The system currently saves Excel files locally in `output/reports/`. This will fail in stateless containerized environments (e.g., Docker on AWS ECS or Vercel). We need to decide on an object storage solution (e.g., S3 or Supabase Storage).

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | Initial attainment formulas implemented in `attainment_service.py`. |
| 2026-09-05 | Identified duplicate legacy routes and the file-system race condition. |
