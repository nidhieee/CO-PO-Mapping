import os
import sys
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, Class, CoursePolicy
from services import assessment_service, class_service, course_policy_service
from services.errors import ConflictError


def test_draft_classes_hidden_from_queries():
    """Verify draft classes are hidden by default and included when include_drafts=True."""
    q_default = class_service.apply_class_filters(select(Class), include_drafts=False)
    sql_default = str(q_default.compile(dialect=postgresql.dialect()))
    assert "classes.setup_status !=" in sql_default

    q_drafts = class_service.apply_class_filters(select(Class), include_drafts=True)
    sql_drafts = str(q_drafts.compile(dialect=postgresql.dialect()))
    assert "classes.setup_status !=" not in sql_drafts

    # Archiving was removed in T0.14 (DEC-32): no archived_at filter anywhere
    assert "archived_at" not in sql_default
    assert not hasattr(Class, "archived_at")
    assert not hasattr(Assessment, "archived_at")


def test_cp_success_activates_class():
    """Verify that successful Course Policy extraction marks the class active."""
    mock_db = MagicMock()
    mock_class = MagicMock(spec=Class)
    mock_class.id = uuid.uuid4()
    mock_class.academic_year = "2026-27"
    mock_class.setup_status = "draft"

    with patch("services.course_policy_service.get_class", return_value=mock_class), \
         patch("services.course_policy_service.process_cp", return_value={
             "parsed_data": {
                 "metadata": {"course_name": "Test Course"},
                 "course_outcomes": [{"id": "CO1", "description": "Outcome 1"}],
                 "program_outcomes": [],
                 "co_po_mapping": {},
             },
             "validation": {"valid": True},
         }):
        
        admin = SimpleNamespace(id=uuid.uuid4(), role="ADMIN")
        policy, validation = course_policy_service.process_and_persist_course_policy(
            mock_db, admin, class_id=mock_class.id, content=b"%PDF-1.4 test", filename="policy.pdf"
        )
        assert mock_class.setup_status == "active"
