# Attainment Calculation and Reports

## 1. Purpose

This module is responsible for the core mathematical logic of computing Course Outcome (CO) and Program Outcome (PO) attainment based on student marks and defined thresholds, and generating the resulting Excel reports.

## 2. How it works now

### 2.1 The calculation (engine v4, the DLD template method — T4.1, attempts M2.3c, sets M2.5b)

The formulas are pure functions in `backend/modules/attainment/engine.py` (Decimal arithmetic, no database). `backend/services/attainment_calc_service.py` runs them on Generate and stores the result; `backend/services/class_attainment_service.py` combines the stored results for the class. Rules decided by Nidhi (DEC-84–DEC-90).

**Per question** (only leaf questions count; a question with sub-parts is scored through them, DEC-67):

- A student **attained** a question when `mark >= 0.40 × max marks` (`ATTAINMENT_THRESHOLD = 0.40`, the one constant; the calculation stores 40 from it).
- **Attempted** is decided per student and per **top-level question** (Q1, Q2 …), not per leaf (M2.3c, NEW-20, DEC-107; supersedes "blank = not attempted" in DEC-85 / DEC-86), in `engine.attempt_marks`:
  - **Absent:** a student with AB and no number anywhere in the assessment (every cell AB, or AB and blanks) is left out of everything.
  - Any leaf of the question has a number → the question is **attempted**; each blank (or AB) leaf of it counts as **0**.
  - All its leaves blank / AB and the question is **compulsory** (in no optional group) → attempted, every leaf **0**.
  - All its leaves blank / AB and the question is in an **optional group** → **not attempted**; its leaves are left out.
  - AB in some cells of a student who has numbers elsewhere: those AB cells count as blank, and the marks check warns `PARTLY_ABSENT` "SAP …: AB in some questions only.".
  - A marks-only card's single Marks column is one compulsory question: blank for a present student is 0.
  - So the leaves of one top-level question always have the same attempting count (a student who wrote Q4(a) and left Q4(b) blank counts on both, with Q4(b) = 0).
- **Question %** = attained ÷ attempted × 100 (a blank counted as 0 never attains). A question nobody attempted has no value (stored as NULL) and is left out of every average.

**Per assessment:**

- **Assessment CO %** = the simple average of the question % of every question tagged with that CO (a question with two COs counts fully for both). A CO none of whose questions has a value gets no CO %.
- **Several sets (Set A / B, M2.5b, DEC-112): each student is scored with their own set's CO tags.** The sets share their structure (numbers, marks, optional questions — enforced by M2.5); only the CO tags may differ. For question q and CO c, the students counted are those whose set tags q with c: question-CO % = passing ÷ attempting among them (the attempt rule above unchanged). The card's CO % for c = the simple average of those question-CO % over the questions some set tags with c and someone attempted (`engine.set_co_results` / `engine.set_co_percentages`). With one set this is exactly the rule above. A student without a stored set counts with the primary set's tags.
  - *Example (DM MT-1 style):* Set A tags Q3 CO1 and Q4 CO2, Set B the other way round. Q3's CO1 % is over the Set A students who attempted Q3, its CO2 % over the Set B students who did; likewise Q4. CO1 % averages Q3 (Set A students), Q4 (Set B students) and the questions both sets tag CO1. Worked numbers: `backend/tests/test_m25b_student_sets.py` (CO1 80, CO2 70; Set A's tags for everyone would give 70.83 and 61.11).
  - The **question table** (`question_attainment` rows, the workspace table, the workbooks' question block) stays the plain per-question % over all students, with the primary set's COs; the per-(question, CO) results are stored in the calculation's `input_snapshot["question_co"]` (question id, CO, attempted, attained, %).
- **Marks-only assessments** (Project, Lab Exam, ICA, …): the single Marks column counts for the COs tested on the card — the COs the course policy's "Assessments and Mapping to Course Outcomes" table ticks for it, else all the course policy's COs (DEC-93, M2.4, DEC-108; see courses-and-classes.md), editable in Edit assessment. No extra step before Generate.

**Per class** (`GET /api/v1/classes/{id}/attainment`, worked out on every read, so it follows each Generate, replace and unlock):

- **Class CO %** = Σ(weight × assessment CO %) ÷ Σ weight over the assessments that have a calculation and test that CO. **Weight** = the assessment's marks in the course policy scheme (its scaled marks when the scheme scales it), else its max marks, else its paper's total (DEC-87). Each CO lists the contributing assessments with their % and weight.
- **PO % / PSO %** = Σ(strength × class CO %) ÷ Σ strength over the COs mapped to it (strength 1–3 from the course policy) that have a value; a PO / PSO with no mapped CO has no value (DEC-88).
- "Based on N of M assessments": M = the class's assessments that count, N = those with a calculation.
- Every calculated assessment counts except the term-end exam (TEE / end-term / Final Exam), which is never part of ICA attainment: it gets no card, no marks template and no Generate (DEC-91, DEC-92). ICA cards count like the others.
- **Card order** (NEW-27, `services/card_order.py`), the same in the class workbook (Details sheets, consolidated blocks, ICA rows, charts), the class attainment API, the class's card list and the verify script: cards made from the course policy's scheme first, in scheme order (a split row's cards by name, numbers as numbers: Class Test 2 before Class Test 10), then cards added by hand by when they were created, then by name (compared in Python, never by the database's collation), then by id.

**% only, no levels** (DEC-85). Values are stored at full precision; the UI rounds to 2 decimals for display.

**What is stored** (one calculation per assessment, `calculation_version = "v4-dld"` since M2.5b — same numbers as `v3-dld` for a one-set paper; a calculation made before M2.3c says `v2-dld` and keeps its old numbers until Generate is run again): a `question_attainment` row per (leaf question, CO) with `valid_student_count` (attempted), `students_above_threshold` (attained), `threshold_marks` and `attainment_percentage` (NULL when nobody attempted it); a `co_attainment` row per CO with a value. Generate replaces the previous calculation with its results and reports in the same transaction (T0.4). Gates as before: the CP, the QP (not for marks-only) and the marks verified (DEC-69). Generate refuses (422) an old upload whose marks are on a whole-question column instead of the leaves ("…Replace them using the template, then generate.") and marks where nobody attempted a question tagged with a CO.

**Where it shows:** the assessment workspace after Generate (CO % chips; a table of question, CO, attempted, attained, %) and the class dashboard's Attainment section (a card per CO with "from k assessments" and a tooltip of each assessment's % and weight, a PO / PSO row, "Based on N of M assessments", empty state "Generate an assessment to see attainment"). The class section reloads after any Generate, replace, unlock or change of a card's COs tested (DataProvider `attainmentVersion`).

**Still as before:**
- **JSON numbers (B-07):** Decimal fields are serialized as JSON numbers (`JsonDecimal`).
- **Generate trigger (T0.4):** only when the teacher clicks Generate; never on upload or replace. Replacing a QP or marks deletes the calculation and reports.
- The "overall attainment %" on the workspace statistics is the simple average of the assessment CO % (DEC-08).

### 2.2 Report Generation

The report is generated by `backend/modules/report/report_generator.py` and saved to an absolute directory (`REPORTS_DIR`, default `<backend>/output/reports/`).

**How it works now (T0.6 / B-08, B-14, B-15):**
- Reports are built from saved database rows via the `ReportContext` dataclass (`report_service.py`), resolving course, class, policy, questions, and calculation data cleanly rather than relying on raw AI extracted JSON.
- Field mismatches between raw extraction and schema models are resolved: Course Details correctly populates `Program Name:`, and the `Mapping (POs+SOs)` sheet populates CO, PO, and PSO codes with their mapped integer strengths.
- Multi-CO questions in the `Question Attainment` sheet are consolidated to a single row per question (e.g. `CO(s)` cell showing `"CO1, CO3"`), fixing row duplication (B-14).
- Reports are written to an absolute directory path configured via env `REPORTS_DIR` (created automatically if missing) (B-15).
- Report generation checks that the supplied `course_policy_id` belongs to the calculation's class, raising a 409 `OwnershipMismatchError` on mismatch.
- Report downloads reuse the existing calculation report on disk if one already exists; a `regenerate=true` query flag allows forcing a fresh recalculation and file rewrite (B-15).
- The frontend `DownloadSection.tsx` has a single "Download Attainment Report" action; the backend reuses the existing report or creates it. The UI no longer sends `regenerate=true` (UX-03).

**DLD template = styling only (M2.3b, DEC-105):** both reports lay their attainment tables out like the department's DLD template (`docs/templates/NBA_Data_Collection_Template_DLD_DJ.xlsx`) — light-yellow header fill, thin borders, bold Times New Roman row labels (wrapped), Cambria for the CO summary, the template's label wording — but **none of its formulas are copied**: they hold constant cut-offs and hard-coded divisors (see §3). On any contradiction: Manav's rules > the engine (`modules/attainment/engine.py`) > the template.

**Live formulas (M2.3, NEW-16, NEW-17; layout M2.3b):** the per-assessment report (`report_service._report_marks` → `generate_report(..., marks=...)`) carries the marks the calculation used and works every number out with Excel formulas, the engine's method written out. Sheets, in order:
1. **Course Details** — values (course metadata).
2. **Mapping (POs+SOs)** — values. The template's top block (Student Outcomes) holds the **PSOs** with their own CO × PSO grid ("Program Specific Outcomes:", "Mapping of PSOs"); the "Mapping of COs to POs" grid has the POs only. No PSOs in the course policy: the block is left out and A1 says "No PSOs in the course policy.". COs, POs and PSOs are in number order (CO1 < CO2 < CO10, PO1 < PO2 < PO10).
3. **Attainment** — the DLD question block and CO summary (`report_generator.write_attainment_blocks`, shared with the class workbook):
   - **Question block** from **B3**: row labels in column B — `Question No.`, `COs`, `Students passing the Question` `=COUNTIF(Marks!<col>4:<col>N, ">="&ROUND(Marks!<col>2*Settings!$B$1, 10))`, `Students attempting the Question` `=SUM(Marks!<Attempted column of its top-level question>)` (the attempt rule, M2.3c), `% Attainment` `=IF(attempting=0, "", passing/attempting*100)` — one column per leaf question in question-number order (NEW-19) from column C.
   - **CO summary** from **C9**: the assessment's name in capitals, then `COs` with one column per CO the paper tests (COs of the course policy it does not test are not shown), then `Average % Attainment` `=IFERROR(SUMPRODUCT(QMap!<CO row>, <% row>) / SUMPRODUCT(QMap!<CO row>, --ISNUMBER(<% row>)), "")`: the simple average of the % of that CO's questions that have one; a two-CO question counts for both. A bar chart of the averages sits under it.
4. **Marks** — SAP ID | Roll no | Name | one column per leaf question (D onwards); row 2 Max marks, row 3 CO, students from row 4 with a number, `AB` or blank exactly as stored (the calculation's upload). The inputs: change a mark and every % follows. Nothing else is on this sheet.
5. **QMap** — CO × question, 1 / 0 (input): one row per CO, the questions across in the Attainment sheet's column order.
6. **Settings** — B1 the threshold (0.40, from `ATTAINMENT_THRESHOLD`), workbook name `Threshold`; every threshold formula references `Settings!$B$1`.
7. **Workings** (hidden — `sheet_state` "hidden", not veryHidden, so Unhide shows it; M2.4, DEC-109) — the attempt rule's **helper columns** (M2.3c), one row per student aligned with the Marks rows (Workings row 4 = Marks row 4): A the SAP ID (a link to Marks), B `Absent` `=IF(AND(COUNTIF(<row's leaf cells>,"AB")>0,COUNT(<them>)=0),1,0)`, then one `Attempted <Qn>` per top-level question `=IF(Absent=1,0,IF(COUNT(<its leaf cells>)>0,1,IF(<compulsory>=1,1,0)))`; `<compulsory>` is the 1 / 0 cell in row 2 under its header (an input; `Compulsory (1/0)` labels row 2 in A). The leaf cells are references to the Marks sheet. On the T3.2 paper: Absent in B, Attempted Q1–Q4 in C–F.

**Several sets (M2.5b, DEC-112):** **Marks** gets a **Set** column in D (the student's set, an input) and the questions move to E onwards. **QMap** becomes the tag grid: A `Set`, B `CO \ Question`, the questions across from C, one row per (set, CO) with 1 / 0 (inputs). On **Workings**, to the right of the attempt columns (on the T3.2 paper from H), the table "Per set: each student with their own set's COs": `Question` | `CO` | `Students passing` | `Students attempting` | `% Attainment`, one row per (question, CO) some set tags:
   - passing `=Σ over sets L  QMap!<tag of L, CO, question> * COUNTIFS(Marks!$D$4:$D$N,"L", Marks!<question column>, ">="&ROUND(Marks!<max>*Settings!$B$1,10))`
   - attempting `=Σ over sets L  QMap!<tag> * SUMIFS(Workings!<Attempted column of its top-level question>, Marks!$D$4:$D$N, "L")`
   - % `=IF(attempting=0,"",passing/attempting*100)`.
   The Attainment sheet's CO summary is then `=IFERROR(AVERAGE(<that CO's % cells in this table>),"")`; the question block is unchanged (all students). Changing a student's set in Marks!D or a tag in QMap moves the numbers.

`ROUND(…, 10)` on the threshold: 0.4 × 1.5 is 0.6000000000000001 in floating point, so a mark of exactly 0.6 would fail in Excel while the engine (Decimal) counts it. Every % cell has number format `0.00` (full precision kept). The legacy pipeline (`modules/attainment/attainment_service.py`, behind `ENABLE_LEGACY_ROUTES`) has no student roster: called without `marks`, the Attainment sheet holds its computed values in the same layout and Marks, QMap and Settings are not written. There is no per-student sheet (DEC-105).

### 2.3 Legacy vs API Routes

There are two completely parallel implementations for calculating attainment. The legacy `POST /attainment` route in `main.py` runs independently from the new database-backed `routes/attainment.py` flow. The legacy route statically overwrites `output/Attainment_Report.xlsx`, causing concurrency and data-loss issues for concurrent users. 

(T0.9 plans to lock down or remove the legacy routes; DEC-16 tracks the decision).

## 3. Known issues

- **B-08** — Report Mapping sheet has no IDs or strengths; "Program Name" is blank. → [PLAN.md T0.6](PLAN.md) (DONE 2026-10-11)
- **B-11** — Threshold is hardcoded to 0.40 but also stored as 40. → FIXED (T4.1): one constant.
- **B-12** — Optional questions ignored; absent students implicitly excluded. → FIXED (T4.1): blank and AB are not attempts; only leaves count. Refined in M2.3c (NEW-20): attempts per top-level question, blanks inside an attempted question are 0.
- **B-13** — Premature rounding (to 1 decimal) breaks spreadsheet reproducibility. → FIXED (T4.1): full precision stored, rounded for display only.
- **B-14** — Question Attainment sheet duplicates rows for multi-CO questions. → [PLAN.md T0.6](PLAN.md) (DONE 2026-10-11)
- **B-15** — Reports written to relative path; every Download generates a new file. → [PLAN.md T0.6](PLAN.md) (DONE 2026-10-11)
- Disk Write Race Condition — `.xlsx` is written before DB commit.
### 2.4 Class Attainment Workbook (DLD Template Format — T4.2)

The class attainment workbook (`backend/modules/report/class_workbook_generator.py` and `backend/services/class_report_service.py`) follows the block layout and styling of the department DLD template (`docs/templates/NBA_Data_Collection_Template_DLD_DJ.xlsx`), excluding the survey sheets (DEC-29); its numbers follow the engine, not the template's formulas (DEC-105).

**Workbook Structure (6 sheets; live formulas audited in M2.3, NEW-16b):**
1. **Course Details**: Institute/department header, course name, course code, semester, division, academic year, and faculty name.
2. **Mapping (POs+SOs)**: CO descriptions, PO and PSO descriptions, and the CO × (PO+PSO) correlation matrix with integer strengths (1–3). POs and PSOs in number order (PO1, PO2 … PO10, NEW-17). No PSOs in the course policy: "No PSOs in the course policy." under the PO list and the grid titled "Mapping of COs to POs".
3. **Assessment Tools(List)**: Assessment tools used (e.g. Class Test-1, Assignment, Lab Evaluation), evaluation scheme marks, scaled marks, weightage, and target attainment %.
4. **`<Assessment>(Details & Grades)`** (one sheet per assessment card):
   - Table of students with SAP ID, Roll No, Student Name, followed by leaf question columns.
   - Max marks and CO mapping rows below the headers.
   - Under the grid (two rows below the last student) the DLD **question block** (`Question No.`, `COs`, `Students passing the Question` `=COUNTIF(col_range, ">="&ROUND(max*Settings!$B$1, 10))`, `Students attempting the Question` `=SUM(<the Attempted column of its top-level question>)`, `% Attainment` `=IF(attempting=0, "", passing/attempting*100)`, labels in column B, one column per question from C) and the **CO summary** (the card's name in capitals, `COs` with only the COs the card tests, `Average % Attainment` `=IFERROR(AVERAGE(<that CO's question % cells>), "")`), written by the same `write_attainment_blocks` as the per-assessment report (M2.3b). The threshold comes from the Settings cell, never a constant.
   - **Helper columns** (M2.3c) are not on this sheet: they are on the workbook's one hidden **Workings** sheet (M2.4, DEC-109), a block per card titled with its Details sheet name — header row SAP ID | `Absent` | one `Attempted <Qn>` per top-level question, then the compulsory flags (1 / 0, labelled `Compulsory (1/0)`), then one row per student of the grid in the same order — the same formulas as the per-assessment Workings sheet, over the Details sheet's marks. A marks-only card gets `Absent` and `Attempted Marks` (compulsory). The blocks are stacked with one empty row between them; Workings is the last sheet.
   - **Several sets (M2.5b):** a `Set` column in C after the name, the questions from D. The card's Workings block gets, right of its attempt columns, the same tag grid (set, CO × question, 1 / 0) and the same per-set table as the per-assessment report — COUNTIFS / SUMIFS over the Details sheet's Set column — and the card's CO summary averages that table's % cells. The ICA table keeps its shape (it links to the CO summary).
   - **Freeze (M2.7b, NEW-26):** only rows 1–2 (the assessment name and the question table's header) are frozen (`A3`). It used to freeze at the first student row, below the whole question list: with a long paper the frozen part was taller than the window and the sheet could not scroll.
   - A marks-only card's single "Marks" column has the card's max marks (the one the engine used), not its scheme weight; the marks are those of the calculation's upload.
5. **CO Attainment Analysis**:
   - Consolidated student performance across all assessments linking to the Details sheets via dynamic `=IFERROR(INDEX/MATCH, "AB")` formulas. **Each card's block of columns has its own fill (M2.7b)** on every cell of the block — the merged name header, Mapping to COs, Max Marks, the column labels and every student row — in card order, cycling: green `92D050`, yellow `FFFF00`, orange `FFC000`, blue `00B0F0`, grey `D0CECE` (the DLD template's consolidated sheet; its grey is theme lt2 darker 10%). SAP ID / Name and the attempting / passing / % rows under the table keep their style.
   - Per-student overall percentage and passing/attempting summary.
   - **ICA: all assessments** (M2.3b; was "CO Attainment through Direct Assessment Tools"): header `Assessment` | `Weight (marks)` | one column per CP CO; one row per counted card (the TEE and ICA totals never appear) with its weight — the card's course policy scheme marks, fallback its max marks — and a link to its `Average % Attainment` cell, **blank** where the card does not test the CO; last row `Weighted average % Attainment` `=IFERROR(SUMPRODUCT(weights, values) / SUMPRODUCT(weights, --(values<>"")), "")` per CO — the dashboard's class CO %. A CO a card does not test is left out of that CO's average; a CO no card tests is blank.
   - **Overall CO table + 2 charts (M2.7b)**, after the last table (two empty rows above, so no table above moves): `Course Outcome` | `CO Attainment %`, one row per CP CO in order, each % a link to that CO's `Weighted average % Attainment` cell of the ICA table (`=<col>$<row>`; blank when no card tests the CO), filled light blue `9DC3E6` like the template, `0.00`. Right of it (top-left in column D of its header row) the bar chart **"CO Attainment"** (categories the CO codes, values the table's % cells, y axis 0–100, no legend); below that (17 rows lower) the clustered bar chart **"CO Attainment through Direct Access Tool"** (categories the ICA table's card rows, one series per CO from its column, legend at the bottom, y axis 0–120). Both live references; colours from the template's theme accents (`5B9BD5`, `ED7D31`, `A5A5A5` …).
   - **PO / PSO Attainment Matrix**: Calculates direct attainment per PO/PSO, a formula on every row (an unmapped one evaluates to blank, the engine's None):
     `=IFERROR(SUMPRODUCT(strengths, final CO %) / SUMPRODUCT(strengths, --ISNUMBER(final CO %)), "")`. Strengths and weights are cells. No PSOs: the table is titled "PO Attainment through COs" and "No PSOs in the course policy." follows it.
   - Freeze panes, borders, bold headers, and 2-decimal formatting applied across all sheets.
6. **Settings**: B1 the threshold (0.40), named `Threshold`; every threshold formula references it.
7. **Workings** (hidden, M2.4): the attempt rule's helper columns, a block per card (see 4. above).

What stays a value in this workbook: inputs (marks, max marks, CO tags, weights, mapping strengths, course details) and a CO cell for a CO the assessment does not test (blank: the engine has no value either).

**Workflow and Permissions:**
- Generated via `POST /api/v1/classes/{class_id}/report`, downloaded via `GET /api/v1/classes/{class_id}/report/download`, and status queried via `GET /api/v1/classes/{class_id}/report/status`.
- **Generation Gate**: The button is enabled only when every assessment card for the class has a calculation. If any card is uncalculated, the endpoint returns 409 Conflict with `details={"pending": [card_names]}`.
- Storage: Stored at `REPORTS_DIR / class_{class_id}.xlsx` and tracked as a `Document` with `document_type="CLASS_REPORT"`. Latest generation atomically replaces previous file.
- Ownership: Owner or Admin only; non-owners receive 404 Not Found.
- Audit Trail: Audited under `report.class_generate` and `report.class_download`.

### 2.4b Checking a class's numbers end to end (M2.6, ATTAIN-VERIFY)

From `backend/`: `python -m scripts.verify_attainment --class <class slug or id> [--course <course slug>] [--out verify.md]`. Read-only (a READ ONLY transaction, rolled back; the workbooks are built in memory with `report_service.build_report_bytes` / `class_report_service.build_class_workbook` and evaluated with pycel; nothing is saved). Exit 0 = every check agrees, 1 = a difference, 2 = the class was not found (or the slug is ambiguous: add `--course`).

- **Second opinion:** `scripts/verify_attainment.py` works the numbers out again from the stored marks with its own plain loops (nothing imported from `engine.py`): leaf questions, 40% of max, attempts per top-level question (DEC-107), question %, a card's CO % (marks-only: its one column for the card's COs), class CO % weighted by scheme marks → max marks → paper total, TEE and ICA totals never counted, PO / PSO % by strength.
- **Compared, tolerance 0.01:** per card — the stored calculation (attempting, passing, % per question; CO %) and the per-assessment report's Attainment sheet; per class — each card's weight, the dashboard (`class_attainment_service`) and the class workbook (ICA "Weighted average % Attainment" row, PO / PSO table).
- **Several sets (M2.5b):** the second opinion scores each student with their own set's tags (its own loops), compares every "Qn CO (own set) %" with the stored `question_co` and the card's CO % with the stored one; "Every student has a set" is a difference when a student of a several-set card has no stored set (they are scored with the primary's tags), and an unknown label is one too.
- **Also checked:** a parent question never carries counts (B-06); no TEE / ICA total among the dashboard's weights or the workbook's ICA rows; every calculation is from the current engine version, else "regenerate <card>".
- **Output:** a markdown table per card and for the class — item | second opinion | stored | dashboard | workbook | OK / DIFF — and "N checks, M differences". Labels are question numbers, CO / PO codes and card names only; never a student.
- **Skipped, to do, partial (M2.6b):** a check that cannot run is `SKIPPED — <reason>` and is not a difference (listed in a "Skipped (n): …" line under the summary): pycel missing → "pycel not installed: run python -m pip install -r backend/requirements-dev.txt" (also printed once at the start; the other checks still run), a workbook that cannot be built → its real reason (a missing module by name, else the error's first line). A section **Cards without a calculation** lists every card (not the TEE / ICA) with no calculation or one from an old engine — `TO DO — … press Generate on <card>`. The class report refuses (409) while a card has no calculation; the script then builds the class workbook from the calculated cards only (`build_class_workbook(require_all=False)`: in memory, never saved) and the Class section's column reads "Workbook (partial: N of M cards)" — its CO % is the weighted average over those cards, as the dashboard's "Based on N of M".
- **Found while building it:** the per-assessment report's CO average for a one-question card (every marks-only card) used `SUMPRODUCT` over one-cell ranges, which pycel cannot evaluate (Excel can); it is now `=IF(AND(QMap!$B$<row>=1,ISNUMBER(<% cell>)),<% cell>,"")`, the same value.

### 2.5 Pure Math Module & How to Change a Formula (for Manav)

The core calculation logic is isolated from database and I/O operations into pure functions in `backend/modules/attainment/engine.py` (also available via `backend/services/attainment/engine.py`):

- **Data Models**:
  - `EngineQuestion(id, max_marks, co_ids, unit, optional)`: A leaf question's immutable definition; `unit` = its top-level question, `optional` = that question is in an optional group (the attempt rule, M2.3c).
  - `QuestionResult`: Outcome of calculating a question (`attempted`, `attained`, `percentage`, `threshold_marks`).
  - `Contribution(key, percentage, weight)`: One assessment's share in a class CO %.

- **Pure Engine Functions**:
  1. `calculate_question(question, marks)`:
     Evaluates student marks against `ATTAINMENT_THRESHOLD * max_marks`. Blank and "AB" are excluded. Returns `QuestionResult`.
  2. `calculate_assessment_cos(questions, marks)`:
     Computes simple average of question % for each CO tested.
  3. `calculate_class_cos(assessments)`:
     Computes weighted average across contributing assessments for each CO:
     $$\text{Class CO \%} = \frac{\sum (\text{weight} \times \text{Assessment CO \%})}{\sum \text{weight}}$$
  4. `calculate_program_outcomes(class_cos, mappings)`:
     Computes strength-weighted attainment for POs and PSOs:
     $$\text{PO \%} = \frac{\sum (\text{strength} \times \text{CO \%})}{\sum \text{strength}}$$

- **How to Adjust Calculations**:
  - *Change attainment threshold*: Modify `ATTAINMENT_THRESHOLD = Decimal("0.40")` in `backend/modules/attainment/engine.py`.
  - *Change attempt definition*: `attempt_marks(questions, students)` in `engine.py` (with `is_absent` / `partly_absent`) — the one place; Generate, the workspace table and class attainment use its result. The two workbooks repeat it in their `Absent` / `Attempted <Qn>` helper columns (`report_generator.write_attempt_columns`), so change both together.
  - *Change weighting*: Class weights are determined by CP scheme marks (or fallback max marks) passed into `Contribution`.
  - *Unit Tests*: Run `pytest backend/tests/test_t41_attainment.py` and `pytest backend/tests/test_t42_class_report.py` to verify mathematical parity between Python engine and live Excel formulas evaluated with `pycel`.

## 3. Known issues

- **B-08** — Report Mapping sheet has no IDs or strengths; "Program Name" is blank. → [PLAN.md T0.6](PLAN.md) (DONE 2026-10-11)
- **B-11** — Threshold is hardcoded to 0.40 but also stored as 40. → FIXED (T4.1): one constant.
- **B-12** — Optional questions ignored; absent students implicitly excluded. → FIXED (T4.1): blank and AB are not attempts; only leaves count. Refined in M2.3c (NEW-20): attempts per top-level question, blanks inside an attempted question are 0.
- **B-13** — Premature rounding (to 1 decimal) breaks spreadsheet reproducibility. → FIXED (T4.1): full precision stored, rounded for display only.
- **B-14** — Question Attainment sheet duplicates rows for multi-CO questions. → [PLAN.md T0.6](PLAN.md) (DONE 2026-10-11)
- **B-15** — Reports written to relative path; every Download generates a new file. → [PLAN.md T0.6](PLAN.md) (DONE 2026-10-11)
- Disk Write Race Condition — `.xlsx` is written before DB commit.
- **DLD template formulas (not used, DEC-105)** — `docs/templates/NBA_Data_Collection_Template_DLD_DJ.xlsx` is styling only. Its formulas: constant cut-offs typed into every COUNTIF (`">=0.8"`, `">=1.6"`); Class Test-2 uses 60% (`">=1.2"` for 2 marks, `">=2.4"` for 4) instead of 40%; CO Attainment Analysis uses `">=2.4"` on every column, including 1-mark lab columns (no one can pass), 7.5-, 8- and 10-mark columns; CT-1 CO-1 average `=SUM(C78:H78,J78)/7` and CT-2 CO-2 `=SUM(C78:J78)/8` divide by a typed count; an untested CO is a typed `0` (pulls averages down) or `__`; `% Attainment` `=(C76/C77)*100` has no guard against no attempts; the direct-tools table holds typed numbers, not links.
- Orphaned report documents (`class_id = None`).

## 4. Open questions

- D-3, D-4, D-5, D-6, D-7 — answered (DEC-84–DEC-93, decided by Nidhi, 2026-10-16).
- [D-14](shared_decisions.md) — Retention policy for generated reports on disk/S3?

## 5. Implementation timeline

| Date | Changes | Source |
|---|---|---|
| 2026-08-28 | Initial attainment formulas implemented in `attainment_service.py`. | attainment-calculation.md |
| 2026-09-05 | Identified duplicate legacy routes and the file-system race condition. | attainment-calculation.md |
| 2026-09-10 | Added fallback simple average for "overall attainment %" (DEC-08). | manav_work.md |
| 2026-09-30 | Full audit identified math bugs (B-11, B-12, B-13) and report generation bugs (B-08, B-14, B-15). | Audit of 2026-09-30 (§5) |
| 2026-10-11 | Decimal fields serialized as JSON numbers via `JsonDecimal`, preventing NaN% on the frontend (B-07). | PLAN.md T0.3 |
| 2026-10-11 | Report built from saved DB rows via `ReportContext` (B-08); consolidated Question Attainment rows per question (B-14); absolute `REPORTS_DIR`, report reuse and `regenerate=true` flag (B-15); class policy ownership 409 check. | PLAN.md T0.6 |
| 2026-10-11 | T0.4: Attainment calculated strictly on teacher Generate click (never on upload/replace); one calculation per assessment; existing calculations and reports atomically replaced on Generate; downstream calculations and reports wiped immediately on QP or marks replace. | PLAN.md T0.4 |
| 2026-10-11 | UX-03: removed the "Regenerate Report" button and the frontend `regenerate` argument; Download reuses or creates the report. D-12 answered: the final class report follows the NBA template in docs/templates without the two survey sheets (DEC-29); marks & attainment work deferred (DEC-30). | PLAN.md UX-03 |
| 2026-10-16 | T4.1: engine v2, the DLD template method (DEC-84–DEC-90): leaf questions only, 40% threshold as one constant, blank / AB not attempts, question % = attained / attempted, assessment CO % = average of its questions, class CO % weighted by CP scheme marks, PO / PSO % by mapping strength; % only, full precision; `GET /classes/{id}/attainment`; TEE / ICA not counted; marks-only COs tested. Fixes B-11, B-12, B-13. | PLAN.md T4.1 |
| 2026-10-16 | T4.1b (DEC-91–DEC-93): only the TEE is left out (ICA counts again and gets its card); marks-only cards test all the CP's COs by default, no gate. | PLAN.md T4.1b |
| 2026-10-17 | T4.2: Class attainment workbook in DLD template format (`backend/modules/report/class_workbook_generator.py` and `services/class_report_service.py`) with 5 sheets and live Excel formulas (COUNT, COUNTIF, INDEX/MATCH, SUMPRODUCT); pycel validation; gate 409 pending list; frontend report generation button with pending tooltip; distinct SAP ID student counts; template protection (`lockStructure`); standardized rejection message; profile width expanded. | PLAN.md T4.2 |
| 2026-10-22 | M2.3 (NEW-16, NEW-17): per-assessment report with live formulas — new sheets Marks (the calculation's marks: number, AB or blank), QMap (question × CO) and Settings (threshold cell `Threshold`); Question Attainment and CO Attainment are formulas over them. Class workbook audited: threshold from the Settings cell (with ROUND), CO averages wrapped in IFERROR, a PO / PSO formula on every row, marks-only max marks and marks from the calculation. PSOs in the top block of the per-assessment mapping sheet; no PSOs → "No PSOs in the course policy." in both reports. POs / PSOs in number order in both reports, the CP read API, class attainment API, CP review and class dashboard. `0.00` on every % cell. | PLAN.md M2.3 |
| 2026-10-22 | M2.3b (DEC-105): DLD-style attainment tables in both reports — shared `write_attainment_blocks` (question block: Question No. / COs / Students passing the Question / Students attempting the Question / % Attainment; CO summary: name in capitals, only the COs tested, Average % Attainment); per-assessment report: one Attainment sheet replaces Question Attainment and CO Attainment, QMap is CO × question; class workbook: blocks under each grid, "ICA: all assessments" table with `Weight (marks)` and `Weighted average % Attainment`; COs in number order; template used for styling only. | PLAN.md M2.3b |
| 2026-10-22 | M2.3c (NEW-19, NEW-20; DEC-106, DEC-107): engine v3 (`v3-dld`) — attempts decided per student and top-level question in `engine.attempt_marks` (absent = AB and no number; any answered part → blank parts 0; compulsory question left blank → 0; fully blank optional question → not attempted; marks-only blank → 0); `PARTLY_ABSENT` marks-check warning; both workbooks gain `Absent` / `Attempted <Qn>` helper columns (`write_attempt_columns`) and `Students attempting the Question` is their SUM; every question list is read in question-number order (`question_numbers.sort_questions`). | PLAN.md M2.3c |
| 2026-10-22 | M2.4 (DEC-108, DEC-109): the attempt helper columns move off the Marks / Details sheets onto a hidden `Workings` sheet (`report_generator.write_attempt_block`; per-assessment: rows aligned with Marks; class workbook: a block per card), formulas reference it, results unchanged; no-paper cards' COs come from the course policy's CO × assessment table (fallback all COs). | PLAN.md M2.4 |
| 2026-10-22 | M2.6 (ATTAIN-VERIFY tooling): `scripts/verify_attainment.py` — a separate second opinion compared with the stored results, the dashboard and both workbooks (pycel), plus B-06 / TEE / ICA / engine-version checks; results on a real class pending Manav's run. One-question CO average in the per-assessment report made pycel-evaluable. | PLAN.md M2.6 |
| 2026-10-22 | M2.6b: verify script — SKIPPED (with the real reason, pycel install hint) is not a difference; "Cards without a calculation" section; partial class workbook from the calculated cards. | PLAN.md M2.6b |
| 2026-10-22 | M2.5b (DEC-112): engine v4 (`v4-dld`) — with several sets each student is scored with their own set's CO tags (`engine.set_co_results` / `set_co_percentages`; per-(question, CO) results in `input_snapshot.question_co`; the question table unchanged); per-assessment report: Set column in Marks!D, QMap one block per set, per-set COUNTIFS / SUMIFS table on Workings, CO summary averages it; class workbook the same on each Details sheet / Workings block; verify script: same rule, "Every student has a set". One set: same numbers as v3. | PLAN.md M2.5b |
| 2026-10-23 | M2.7b (NEW-26): class workbook — Details sheets freeze only rows 1–2 (`A3`; the freeze below the question list stopped scrolling); each card's block of the consolidated table in its own fill (template green, yellow, orange, blue, grey, cycling); an overall CO table (links to the ICA table's weighted row, `9DC3E6`, `0.00`) with the charts "CO Attainment" (0–100) and "CO Attainment through Direct Access Tool" (one series per CO, 0–120) after the last table. Nothing else changed. | PLAN.md M2.7b |
| 2026-10-23 | NEW-27: one deterministic card order (`services/card_order.py`): scheme order, then cards added by hand by created_at, then name, then id — the class workbook, class attainment API and verify script no longer depend on the database's collation or on equal created_at values. | PLAN.md NEW-27 |
