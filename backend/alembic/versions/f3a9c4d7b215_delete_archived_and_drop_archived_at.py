"""delete archived classes/assessments and drop archived_at

Revision ID: f3a9c4d7b215
Revises: e1f893d9a102
Create Date: 2026-10-11 22:30:00.000000

T0.14 / DEC-32: archiving is removed — deletes cascade down the hierarchy
instead. This migration:

1. Permanently deletes every already-archived class and assessment together
   with everything under it (the same tree services/cascade_delete.py
   removes), including the generated report files in REPORTS_DIR.
2. Drops classes.archived_at and assessments.archived_at with their indexes.

⚠ Step 1 is irreversible: downgrade() re-adds the (empty) columns but
cannot bring the deleted rows back. Unarchive anything you want to keep
BEFORE running this migration.
"""
import os
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3a9c4d7b215'
down_revision: Union[str, None] = 'e1f893d9a102'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Same default as services/report_service.py
_REPORTS_DIR = Path(
    os.environ.get("REPORTS_DIR", str(Path(__file__).resolve().parents[2] / "output" / "reports"))
).resolve()

# Classes to delete, and the assessments to delete: archived ones plus every
# assessment of an archived class.
_DOOMED_CLASSES = "SELECT id FROM classes WHERE archived_at IS NOT NULL"
_DOOMED_ASSESSMENTS = (
    "SELECT id FROM assessments WHERE archived_at IS NOT NULL "
    f"OR class_id IN ({_DOOMED_CLASSES})"
)


def upgrade() -> None:
    bind = op.get_bind()

    # Remember what is only reachable through rows deleted below
    report_ids = [
        row[0] for row in bind.execute(sa.text(
            f"SELECT id FROM reports WHERE assessment_id IN ({_DOOMED_ASSESSMENTS})"
        ))
    ]
    op.execute(
        "CREATE TEMPORARY TABLE _t14_doomed_documents ON COMMIT DROP AS "
        f"SELECT document_id AS id FROM reports WHERE document_id IS NOT NULL AND assessment_id IN ({_DOOMED_ASSESSMENTS}) "
        "UNION "
        f"SELECT document_id FROM marks_uploads WHERE document_id IS NOT NULL AND assessment_id IN ({_DOOMED_ASSESSMENTS}) "
        "UNION "
        f"SELECT document_id FROM course_policies WHERE document_id IS NOT NULL AND class_id IN ({_DOOMED_CLASSES}) "
        "UNION "
        f"SELECT id FROM documents WHERE class_id IN ({_DOOMED_CLASSES})"
    )

    # ── Assessment trees (children first; the foreign keys are RESTRICT) ──
    op.execute(f"DELETE FROM reports WHERE assessment_id IN ({_DOOMED_ASSESSMENTS})")
    # question_attainment / co_attainment rows cascade from their calculation
    op.execute(f"DELETE FROM attainment_calculations WHERE assessment_id IN ({_DOOMED_ASSESSMENTS})")
    op.execute(f"DELETE FROM student_marks WHERE assessment_id IN ({_DOOMED_ASSESSMENTS})")
    op.execute(f"DELETE FROM marks_uploads WHERE assessment_id IN ({_DOOMED_ASSESSMENTS})")
    # question_co_mappings rows cascade from their question
    op.execute(f"DELETE FROM questions WHERE assessment_id IN ({_DOOMED_ASSESSMENTS})")
    op.execute(f"DELETE FROM assessments WHERE id IN ({_DOOMED_ASSESSMENTS})")

    # ── Class trees ──
    op.execute(f"DELETE FROM students WHERE class_id IN ({_DOOMED_CLASSES})")
    # course_outcomes, program_outcomes, program_specific_outcomes and
    # co_po_mappings rows cascade from their course policy
    op.execute(f"DELETE FROM course_policies WHERE class_id IN ({_DOOMED_CLASSES})")
    op.execute("DELETE FROM documents WHERE id IN (SELECT id FROM _t14_doomed_documents)")
    op.execute("DELETE FROM classes WHERE archived_at IS NOT NULL")

    # Generated report files of the deleted reports
    for report_id in report_ids:
        try:
            (_REPORTS_DIR / f"{report_id}.xlsx").unlink(missing_ok=True)
        except OSError:
            pass

    op.drop_index('ix_assessments_archived_at', table_name='assessments')
    op.drop_index('ix_classes_archived_at', table_name='classes')
    op.drop_column('assessments', 'archived_at')
    op.drop_column('classes', 'archived_at')


def downgrade() -> None:
    # Re-adds the columns only; rows deleted by upgrade() are gone for good.
    op.add_column(
        'classes',
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        'assessments',
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index('ix_classes_archived_at', 'classes', ['archived_at'])
    op.create_index('ix_assessments_archived_at', 'assessments', ['archived_at'])
