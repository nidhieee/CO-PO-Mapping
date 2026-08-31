"""Application/domain service layer.

Each module here contains the business logic for one area of the
domain (Course, Class, Course Policy, Assessment, Question, Marks,
Attainment, Report). Services take a SQLAlchemy `Session` and plain
Python values as arguments and return ORM objects or raise a
`services.errors.ServiceError` subclass — they never depend on FastAPI
request/response objects, so they're testable and callable outside of
an HTTP request.
"""
