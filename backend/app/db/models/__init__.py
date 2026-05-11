"""모델 모듈 — Alembic metadata 등록용 일괄 import.

새 모델을 추가하면 반드시 이 파일에서도 import 해야 `Base.metadata` 에 등록되고
`alembic revision --autogenerate` 가 동작한다.
"""
from app.db.models.certification_document import CertificationDocument  # noqa: F401
from app.db.models.company import Company  # noqa: F401
from app.db.models.document_file import DocumentFile  # noqa: F401
from app.db.models.document_type import DocumentType  # noqa: F401
from app.db.models.expiry_alert import ExpiryAlert  # noqa: F401
from app.db.models.renewal_task import RenewalTask  # noqa: F401
from app.db.models.review_queue import DocumentReviewQueue  # noqa: F401
from app.db.models.system_rule import SystemRule  # noqa: F401
