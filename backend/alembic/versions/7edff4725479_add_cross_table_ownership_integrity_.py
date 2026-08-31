"""add cross-table ownership integrity constraints

Revision ID: 7edff4725479
Revises: 43657157521f
Create Date: 2026-08-30 15:35:31.195344

Reordered by hand after autogenerate: autogenerate emits operations in a
per-table diff order that does not respect cross-table dependencies
between these new composite unique constraints and the composite foreign
keys that reference them. This version is grouped into dependency-safe
phases instead:

  1. add new denormalized ownership columns
  2. add new plain (non-unique) indexes on those columns
  3. add new composite UNIQUE constraints (every FK target used below)
  4. drop the old single-column FKs being replaced
  5. add the new composite ownership FKs (now that every target from
     phase 3 exists)

All tables were empty at the time this migration was written (verified
via a rolled-back transactional smoke test in the same session), so
adding NOT NULL columns without a default is safe here — there is no
existing data to violate the constraint.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7edff4725479'
down_revision: Union[str, Sequence[str], None] = '43657157521f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Phase 1: new denormalized ownership columns ──
    op.add_column('course_outcomes', sa.Column('class_id', sa.UUID(), nullable=False))
    op.add_column('questions', sa.Column('class_id', sa.UUID(), nullable=False))
    op.add_column('question_co_mappings', sa.Column('class_id', sa.UUID(), nullable=False))
    op.add_column('marks_uploads', sa.Column('class_id', sa.UUID(), nullable=False))
    op.add_column('student_marks', sa.Column('assessment_id', sa.UUID(), nullable=False))
    op.add_column('student_marks', sa.Column('class_id', sa.UUID(), nullable=False))
    op.add_column('question_attainment', sa.Column('assessment_id', sa.UUID(), nullable=False))
    op.add_column('co_attainment', sa.Column('assessment_id', sa.UUID(), nullable=False))
    op.add_column('co_attainment', sa.Column('class_id', sa.UUID(), nullable=False))

    # ── Phase 2: plain indexes on the new columns ──
    op.create_index('ix_course_outcomes_class_id', 'course_outcomes', ['class_id'], unique=False)
    op.create_index('ix_questions_class_id', 'questions', ['class_id'], unique=False)
    op.create_index('ix_question_co_mappings_class_id', 'question_co_mappings', ['class_id'], unique=False)
    op.create_index('ix_marks_uploads_class_id', 'marks_uploads', ['class_id'], unique=False)
    op.create_index('ix_student_marks_assessment_id', 'student_marks', ['assessment_id'], unique=False)
    op.create_index('ix_question_attainment_assessment_id', 'question_attainment', ['assessment_id'], unique=False)
    op.create_index('ix_co_attainment_assessment_id', 'co_attainment', ['assessment_id'], unique=False)

    # ── Phase 3: composite UNIQUE constraints (every FK target used in Phase 5) ──
    op.create_unique_constraint('uq_classes_id_academic_year', 'classes', ['id', 'academic_year'])
    op.create_unique_constraint('uq_assessments_id_class_id', 'assessments', ['id', 'class_id'])
    op.create_unique_constraint('uq_course_policies_id_class_id', 'course_policies', ['id', 'class_id'])
    op.create_unique_constraint('uq_documents_id_class_id', 'documents', ['id', 'class_id'])
    op.create_unique_constraint('uq_course_outcomes_id_policy', 'course_outcomes', ['id', 'course_policy_id'])
    op.create_unique_constraint('uq_course_outcomes_id_class', 'course_outcomes', ['id', 'class_id'])
    op.create_unique_constraint('uq_program_outcomes_id_policy', 'program_outcomes', ['id', 'course_policy_id'])
    op.create_unique_constraint('uq_program_specific_outcomes_id_policy', 'program_specific_outcomes', ['id', 'course_policy_id'])
    op.create_unique_constraint('uq_questions_id_assessment_id', 'questions', ['id', 'assessment_id'])
    op.create_unique_constraint('uq_questions_id_class_id', 'questions', ['id', 'class_id'])
    op.create_unique_constraint('uq_students_id_class_id', 'students', ['id', 'class_id'])
    op.create_unique_constraint('uq_marks_uploads_id_assessment_id', 'marks_uploads', ['id', 'assessment_id'])
    op.create_unique_constraint('uq_marks_uploads_id_class_id', 'marks_uploads', ['id', 'class_id'])
    op.create_unique_constraint('uq_attainment_calculations_id_assessment', 'attainment_calculations', ['id', 'assessment_id'])

    # ── Phase 4: drop the old single-column FKs being replaced ──
    op.drop_constraint(op.f('course_policies_class_id_fkey'), 'course_policies', type_='foreignkey')
    op.drop_constraint(op.f('course_policies_document_id_fkey'), 'course_policies', type_='foreignkey')
    op.drop_constraint(op.f('course_outcomes_course_policy_id_fkey'), 'course_outcomes', type_='foreignkey')
    op.drop_constraint(op.f('co_po_mappings_co_id_fkey'), 'co_po_mappings', type_='foreignkey')
    op.drop_constraint(op.f('co_po_mappings_po_id_fkey'), 'co_po_mappings', type_='foreignkey')
    op.drop_constraint(op.f('co_po_mappings_pso_id_fkey'), 'co_po_mappings', type_='foreignkey')
    op.drop_constraint(op.f('questions_assessment_id_fkey'), 'questions', type_='foreignkey')
    op.drop_constraint(op.f('question_co_mappings_question_id_fkey'), 'question_co_mappings', type_='foreignkey')
    op.drop_constraint(op.f('question_co_mappings_co_id_fkey'), 'question_co_mappings', type_='foreignkey')
    op.drop_constraint(op.f('marks_uploads_assessment_id_fkey'), 'marks_uploads', type_='foreignkey')
    op.drop_constraint(op.f('marks_uploads_document_id_fkey'), 'marks_uploads', type_='foreignkey')
    op.drop_constraint(op.f('student_marks_marks_upload_id_fkey'), 'student_marks', type_='foreignkey')
    op.drop_constraint(op.f('student_marks_student_id_fkey'), 'student_marks', type_='foreignkey')
    op.drop_constraint(op.f('student_marks_question_id_fkey'), 'student_marks', type_='foreignkey')
    op.drop_constraint(op.f('attainment_calculations_marks_upload_id_fkey'), 'attainment_calculations', type_='foreignkey')
    op.drop_constraint(op.f('question_attainment_question_id_fkey'), 'question_attainment', type_='foreignkey')
    op.drop_constraint(op.f('question_attainment_co_id_fkey'), 'question_attainment', type_='foreignkey')
    op.drop_constraint(op.f('question_attainment_calculation_id_fkey'), 'question_attainment', type_='foreignkey')
    op.drop_constraint(op.f('co_attainment_calculation_id_fkey'), 'co_attainment', type_='foreignkey')
    op.drop_constraint(op.f('co_attainment_co_id_fkey'), 'co_attainment', type_='foreignkey')
    op.drop_constraint(op.f('reports_calculation_id_fkey'), 'reports', type_='foreignkey')

    # ── Phase 5: new composite ownership FKs (all Phase 3 targets now exist) ──
    op.create_foreign_key('fk_course_policies_class_year', 'course_policies', 'classes', ['class_id', 'academic_year'], ['id', 'academic_year'], ondelete='RESTRICT')
    op.create_foreign_key('fk_course_policies_document_class', 'course_policies', 'documents', ['document_id', 'class_id'], ['id', 'class_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_course_outcomes_policy_class', 'course_outcomes', 'course_policies', ['course_policy_id', 'class_id'], ['id', 'class_id'], ondelete='CASCADE')
    op.create_foreign_key('fk_co_po_mappings_co_same_policy', 'co_po_mappings', 'course_outcomes', ['co_id', 'course_policy_id'], ['id', 'course_policy_id'], ondelete='CASCADE')
    op.create_foreign_key('fk_co_po_mappings_po_same_policy', 'co_po_mappings', 'program_outcomes', ['po_id', 'course_policy_id'], ['id', 'course_policy_id'], ondelete='CASCADE')
    op.create_foreign_key('fk_co_po_mappings_pso_same_policy', 'co_po_mappings', 'program_specific_outcomes', ['pso_id', 'course_policy_id'], ['id', 'course_policy_id'], ondelete='CASCADE')
    op.create_foreign_key('fk_questions_assessment_class', 'questions', 'assessments', ['assessment_id', 'class_id'], ['id', 'class_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_question_co_mappings_question_class', 'question_co_mappings', 'questions', ['question_id', 'class_id'], ['id', 'class_id'], ondelete='CASCADE')
    op.create_foreign_key('fk_question_co_mappings_co_class', 'question_co_mappings', 'course_outcomes', ['co_id', 'class_id'], ['id', 'class_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_marks_uploads_assessment_class', 'marks_uploads', 'assessments', ['assessment_id', 'class_id'], ['id', 'class_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_marks_uploads_document_class', 'marks_uploads', 'documents', ['document_id', 'class_id'], ['id', 'class_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_student_marks_upload_assessment', 'student_marks', 'marks_uploads', ['marks_upload_id', 'assessment_id'], ['id', 'assessment_id'], ondelete='CASCADE')
    op.create_foreign_key('fk_student_marks_upload_class', 'student_marks', 'marks_uploads', ['marks_upload_id', 'class_id'], ['id', 'class_id'], ondelete='CASCADE')
    op.create_foreign_key('fk_student_marks_question_assessment', 'student_marks', 'questions', ['question_id', 'assessment_id'], ['id', 'assessment_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_student_marks_student_class', 'student_marks', 'students', ['student_id', 'class_id'], ['id', 'class_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_attainment_calculations_upload_assessment', 'attainment_calculations', 'marks_uploads', ['marks_upload_id', 'assessment_id'], ['id', 'assessment_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_question_attainment_calculation_assessment', 'question_attainment', 'attainment_calculations', ['calculation_id', 'assessment_id'], ['id', 'assessment_id'], ondelete='CASCADE')
    op.create_foreign_key('fk_question_attainment_question_assessment', 'question_attainment', 'questions', ['question_id', 'assessment_id'], ['id', 'assessment_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_question_attainment_question_co_mapping', 'question_attainment', 'question_co_mappings', ['question_id', 'co_id'], ['question_id', 'co_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_co_attainment_calculation_assessment', 'co_attainment', 'attainment_calculations', ['calculation_id', 'assessment_id'], ['id', 'assessment_id'], ondelete='CASCADE')
    op.create_foreign_key('fk_co_attainment_assessment_class', 'co_attainment', 'assessments', ['assessment_id', 'class_id'], ['id', 'class_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_co_attainment_co_class', 'co_attainment', 'course_outcomes', ['co_id', 'class_id'], ['id', 'class_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_reports_calculation_assessment', 'reports', 'attainment_calculations', ['calculation_id', 'assessment_id'], ['id', 'assessment_id'], ondelete='RESTRICT')


def downgrade() -> None:
    # ── reverse of Phase 5: drop new composite ownership FKs ──
    op.drop_constraint('fk_reports_calculation_assessment', 'reports', type_='foreignkey')
    op.drop_constraint('fk_co_attainment_co_class', 'co_attainment', type_='foreignkey')
    op.drop_constraint('fk_co_attainment_assessment_class', 'co_attainment', type_='foreignkey')
    op.drop_constraint('fk_co_attainment_calculation_assessment', 'co_attainment', type_='foreignkey')
    op.drop_constraint('fk_question_attainment_question_co_mapping', 'question_attainment', type_='foreignkey')
    op.drop_constraint('fk_question_attainment_question_assessment', 'question_attainment', type_='foreignkey')
    op.drop_constraint('fk_question_attainment_calculation_assessment', 'question_attainment', type_='foreignkey')
    op.drop_constraint('fk_attainment_calculations_upload_assessment', 'attainment_calculations', type_='foreignkey')
    op.drop_constraint('fk_student_marks_student_class', 'student_marks', type_='foreignkey')
    op.drop_constraint('fk_student_marks_question_assessment', 'student_marks', type_='foreignkey')
    op.drop_constraint('fk_student_marks_upload_class', 'student_marks', type_='foreignkey')
    op.drop_constraint('fk_student_marks_upload_assessment', 'student_marks', type_='foreignkey')
    op.drop_constraint('fk_marks_uploads_document_class', 'marks_uploads', type_='foreignkey')
    op.drop_constraint('fk_marks_uploads_assessment_class', 'marks_uploads', type_='foreignkey')
    op.drop_constraint('fk_question_co_mappings_co_class', 'question_co_mappings', type_='foreignkey')
    op.drop_constraint('fk_question_co_mappings_question_class', 'question_co_mappings', type_='foreignkey')
    op.drop_constraint('fk_questions_assessment_class', 'questions', type_='foreignkey')
    op.drop_constraint('fk_co_po_mappings_pso_same_policy', 'co_po_mappings', type_='foreignkey')
    op.drop_constraint('fk_co_po_mappings_po_same_policy', 'co_po_mappings', type_='foreignkey')
    op.drop_constraint('fk_co_po_mappings_co_same_policy', 'co_po_mappings', type_='foreignkey')
    op.drop_constraint('fk_course_outcomes_policy_class', 'course_outcomes', type_='foreignkey')
    op.drop_constraint('fk_course_policies_document_class', 'course_policies', type_='foreignkey')
    op.drop_constraint('fk_course_policies_class_year', 'course_policies', type_='foreignkey')

    # ── reverse of Phase 4: recreate old single-column FKs ──
    op.create_foreign_key(op.f('reports_calculation_id_fkey'), 'reports', 'attainment_calculations', ['calculation_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('co_attainment_co_id_fkey'), 'co_attainment', 'course_outcomes', ['co_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('co_attainment_calculation_id_fkey'), 'co_attainment', 'attainment_calculations', ['calculation_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key(op.f('question_attainment_calculation_id_fkey'), 'question_attainment', 'attainment_calculations', ['calculation_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key(op.f('question_attainment_co_id_fkey'), 'question_attainment', 'course_outcomes', ['co_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('question_attainment_question_id_fkey'), 'question_attainment', 'questions', ['question_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('attainment_calculations_marks_upload_id_fkey'), 'attainment_calculations', 'marks_uploads', ['marks_upload_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('student_marks_question_id_fkey'), 'student_marks', 'questions', ['question_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('student_marks_student_id_fkey'), 'student_marks', 'students', ['student_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('student_marks_marks_upload_id_fkey'), 'student_marks', 'marks_uploads', ['marks_upload_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key(op.f('marks_uploads_document_id_fkey'), 'marks_uploads', 'documents', ['document_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key(op.f('marks_uploads_assessment_id_fkey'), 'marks_uploads', 'assessments', ['assessment_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('question_co_mappings_co_id_fkey'), 'question_co_mappings', 'course_outcomes', ['co_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('question_co_mappings_question_id_fkey'), 'question_co_mappings', 'questions', ['question_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key(op.f('questions_assessment_id_fkey'), 'questions', 'assessments', ['assessment_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('co_po_mappings_pso_id_fkey'), 'co_po_mappings', 'program_specific_outcomes', ['pso_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key(op.f('co_po_mappings_po_id_fkey'), 'co_po_mappings', 'program_outcomes', ['po_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key(op.f('co_po_mappings_co_id_fkey'), 'co_po_mappings', 'course_outcomes', ['co_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key(op.f('course_outcomes_course_policy_id_fkey'), 'course_outcomes', 'course_policies', ['course_policy_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key(op.f('course_policies_document_id_fkey'), 'course_policies', 'documents', ['document_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key(op.f('course_policies_class_id_fkey'), 'course_policies', 'classes', ['class_id'], ['id'], ondelete='RESTRICT')

    # ── reverse of Phase 3: drop new composite unique constraints ──
    op.drop_constraint('uq_attainment_calculations_id_assessment', 'attainment_calculations', type_='unique')
    op.drop_constraint('uq_marks_uploads_id_class_id', 'marks_uploads', type_='unique')
    op.drop_constraint('uq_marks_uploads_id_assessment_id', 'marks_uploads', type_='unique')
    op.drop_constraint('uq_students_id_class_id', 'students', type_='unique')
    op.drop_constraint('uq_questions_id_class_id', 'questions', type_='unique')
    op.drop_constraint('uq_questions_id_assessment_id', 'questions', type_='unique')
    op.drop_constraint('uq_program_specific_outcomes_id_policy', 'program_specific_outcomes', type_='unique')
    op.drop_constraint('uq_program_outcomes_id_policy', 'program_outcomes', type_='unique')
    op.drop_constraint('uq_course_outcomes_id_class', 'course_outcomes', type_='unique')
    op.drop_constraint('uq_course_outcomes_id_policy', 'course_outcomes', type_='unique')
    op.drop_constraint('uq_documents_id_class_id', 'documents', type_='unique')
    op.drop_constraint('uq_course_policies_id_class_id', 'course_policies', type_='unique')
    op.drop_constraint('uq_assessments_id_class_id', 'assessments', type_='unique')
    op.drop_constraint('uq_classes_id_academic_year', 'classes', type_='unique')

    # ── reverse of Phase 2: drop new plain indexes ──
    op.drop_index('ix_co_attainment_assessment_id', table_name='co_attainment')
    op.drop_index('ix_question_attainment_assessment_id', table_name='question_attainment')
    op.drop_index('ix_student_marks_assessment_id', table_name='student_marks')
    op.drop_index('ix_marks_uploads_class_id', table_name='marks_uploads')
    op.drop_index('ix_question_co_mappings_class_id', table_name='question_co_mappings')
    op.drop_index('ix_questions_class_id', table_name='questions')
    op.drop_index('ix_course_outcomes_class_id', table_name='course_outcomes')

    # ── reverse of Phase 1: drop new columns ──
    op.drop_column('co_attainment', 'class_id')
    op.drop_column('co_attainment', 'assessment_id')
    op.drop_column('question_attainment', 'assessment_id')
    op.drop_column('student_marks', 'class_id')
    op.drop_column('student_marks', 'assessment_id')
    op.drop_column('marks_uploads', 'class_id')
    op.drop_column('question_co_mappings', 'class_id')
    op.drop_column('questions', 'class_id')
    op.drop_column('course_outcomes', 'class_id')
