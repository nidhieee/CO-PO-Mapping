"""cascade_course_policies_academic_year

Revision ID: c8f1b2d3e4a5
Revises: b9e2d4f7a813
Create Date: 2026-10-14 20:00:00.000000

T2.2c (DEC-58). When a Course Policy is saved or edited, its academic year
overrides the owning class's academic year. Updating classes.academic_year
cascades to course_policies.academic_year via ON UPDATE CASCADE on
fk_course_policies_class_year.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "c8f1b2d3e4a5"
down_revision: Union[str, None] = "b9e2d4f7a813"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("fk_course_policies_class_year", "course_policies", type_="foreignkey")
    op.create_foreign_key(
        "fk_course_policies_class_year",
        "course_policies",
        "classes",
        ["class_id", "academic_year"],
        ["id", "academic_year"],
        ondelete="RESTRICT",
        onupdate="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_course_policies_class_year", "course_policies", type_="foreignkey")
    op.create_foreign_key(
        "fk_course_policies_class_year",
        "course_policies",
        "classes",
        ["class_id", "academic_year"],
        ["id", "academic_year"],
        ondelete="RESTRICT",
    )
