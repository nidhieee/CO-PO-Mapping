"""student_sap_id_and_absent_marks

Revision ID: b7e4c1d9a352
Revises: e4c9a2b7d518
Create Date: 2026-10-16 12:00:00.000000

T3.2 (marks template; SAP ID is the student key, DEC-79).

  students.sap_id         the student's SAP ID, digits only, unique per
                          class (NULLs allowed: older students whose
                          identifier is not all digits)
  students.roll_no        roll number from the marks template, optional
  student_marks.absent    true when the cell said "AB" (absent); marks is
                          NULL then. Blank (not attempted) is NULL with
                          absent = false, 0 is 0.

Backfill: sap_id = student_identifier where that is all digits and not
already taken in the class. Identifiers that are not all digits are
listed (class id and identifier) in the migration output, so they can be
fixed by hand; they keep working as before but cannot be matched by a
template upload until they get a SAP ID.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "b7e4c1d9a352"
down_revision: Union[str, None] = "e4c9a2b7d518"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("students", sa.Column("sap_id", sa.String(), nullable=True))
    op.add_column("students", sa.Column("roll_no", sa.String(), nullable=True))
    op.add_column(
        "student_marks",
        sa.Column("absent", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    bind = op.get_bind()
    # One SAP ID per class: the first student (oldest) with that identifier wins
    bind.execute(sa.text("""
        UPDATE students s SET sap_id = btrim(s.student_identifier)
        WHERE btrim(s.student_identifier) ~ '^[0-9]+$'
          AND s.id = (
              SELECT s2.id FROM students s2
              WHERE s2.class_id = s.class_id
                AND btrim(s2.student_identifier) = btrim(s.student_identifier)
              ORDER BY s2.created_at, s2.id LIMIT 1
          )
    """))
    others = bind.execute(sa.text("""
        SELECT class_id, student_identifier FROM students
        WHERE sap_id IS NULL ORDER BY class_id, student_identifier
    """)).all()
    print(f"[b7e4c1d9a352] students without a SAP ID (identifier not all digits): {len(others)}")
    for row in others:
        print(f"[b7e4c1d9a352]   class {row.class_id}: {row.student_identifier!r}")

    op.create_check_constraint("ck_students_sap_id_digits", "students", "sap_id ~ '^[0-9]+$'")
    op.create_unique_constraint("uq_students_class_sap_id", "students", ["class_id", "sap_id"])


def downgrade() -> None:
    op.drop_constraint("uq_students_class_sap_id", "students", type_="unique")
    op.drop_constraint("ck_students_sap_id_digits", "students", type_="check")
    op.drop_column("student_marks", "absent")
    op.drop_column("students", "roll_no")
    op.drop_column("students", "sap_id")
