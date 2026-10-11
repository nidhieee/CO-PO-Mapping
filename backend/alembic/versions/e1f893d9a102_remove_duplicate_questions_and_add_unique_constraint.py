"""remove duplicate questions and calculations and add unique constraint on question_no

Revision ID: e1f893d9a102
Revises: c0e8a71d2b34
Create Date: 2026-10-11 21:00:00.000000

Removes duplicate question sets per assessment (keeping the one referenced
by student_marks, else newest) and extra attainment calculations (keeping newest),
logging removed counts, and adds UNIQUE(assessment_id, question_no) constraint.
"""
import logging
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e1f893d9a102'
down_revision: Union[str, None] = 'c0e8a71d2b34'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    conn = op.get_bind()

    # 1. Clean up duplicate question sets per assessment.
    # If multiple questions share the same (assessment_id, question_no):
    # - keep the one referenced by student_marks (if any)
    # - otherwise keep the newest (highest created_at / id)
    # Delete question_co_mappings, question_attainment for the duplicates first if any.
    dup_questions = conn.execute(sa.text("""
        SELECT assessment_id, question_no, count(*)
        FROM questions
        GROUP BY assessment_id, question_no
        HAVING count(*) > 1
    """)).fetchall()

    if dup_questions:
        logger.info("Found %d duplicate (assessment_id, question_no) groups. Resolving...", len(dup_questions))
        for row in dup_questions:
            aid = row[0]
            qno = row[1]
            q_rows = conn.execute(sa.text("""
                SELECT q.id, q.created_at,
                       (SELECT count(*) FROM student_marks sm WHERE sm.question_id = q.id) as mark_count
                FROM questions q
                WHERE q.assessment_id = :aid AND q.question_no = :qno
                ORDER BY mark_count DESC, q.created_at DESC
            """), {"aid": aid, "qno": qno}).fetchall()

            # Keep first (highest mark_count, then newest created_at)
            keep_id = q_rows[0][0]
            delete_ids = [r[0] for r in q_rows[1:]]

            logger.info("For assessment %s question %s: keeping %s, deleting %s", aid, qno, keep_id, delete_ids)
            for did in delete_ids:
                # Remove child rows referencing this duplicate question
                conn.execute(sa.text("DELETE FROM question_attainment WHERE question_id = :qid"), {"qid": did})
                conn.execute(sa.text("DELETE FROM question_co_mappings WHERE question_id = :qid"), {"qid": did})
                conn.execute(sa.text("DELETE FROM student_marks WHERE question_id = :qid"), {"qid": did})
                conn.execute(sa.text("DELETE FROM questions WHERE id = :qid"), {"qid": did})

    # 2. Clean up extra calculations per assessment (keep newest completed calculation).
    dup_calcs = conn.execute(sa.text("""
        SELECT assessment_id, count(*)
        FROM attainment_calculations
        GROUP BY assessment_id
        HAVING count(*) > 1
    """)).fetchall()

    if dup_calcs:
        logger.info("Found %d assessments with multiple attainment calculations. Resolving...", len(dup_calcs))
        for row in dup_calcs:
            aid = row[0]
            calc_rows = conn.execute(sa.text("""
                SELECT id, created_at
                FROM attainment_calculations
                WHERE assessment_id = :aid
                ORDER BY created_at DESC
            """), {"aid": aid}).fetchall()

            keep_calc_id = calc_rows[0][0]
            delete_calc_ids = [r[0] for r in calc_rows[1:]]
            logger.info("For assessment %s: keeping calculation %s, deleting %s", aid, keep_calc_id, delete_calc_ids)
            for dcid in delete_calc_ids:
                # Remove reports referencing this calculation
                conn.execute(sa.text("DELETE FROM reports WHERE calculation_id = :cid"), {"cid": dcid})
                conn.execute(sa.text("DELETE FROM question_attainment WHERE calculation_id = :cid"), {"cid": dcid})
                conn.execute(sa.text("DELETE FROM co_attainment WHERE calculation_id = :cid"), {"cid": dcid})
                conn.execute(sa.text("DELETE FROM attainment_calculations WHERE id = :cid"), {"cid": dcid})

    # 3. Add UNIQUE constraint on questions(assessment_id, question_no)
    op.create_unique_constraint(
        'uq_questions_assessment_question_no',
        'questions',
        ['assessment_id', 'question_no']
    )


def downgrade() -> None:
    op.drop_constraint('uq_questions_assessment_question_no', 'questions', type_='unique')
