"""문서유형(document_types) seed runner.

정책:
- 기본 동작은 "없으면 INSERT, 있으면 SKIP". 즉, admin 이 DB 에서 편집한 값은 보호된다.
- ``--force`` 를 주면 같은 ``code`` 의 row 를 UPDATE 한다 (수동 동기화용).
- 멱등성 보장. 여러 번 실행해도 안전.

사용:
    python -m app.seeds.seed_runner                # 신규만 INSERT
    python -m app.seeds.seed_runner --force        # 같은 code 면 UPDATE
    python -m app.seeds.seed_runner --json path    # 시드 파일 경로 override

또한 ``run_seed(session, force=False)`` 를 app 부팅 시 또는 테스트 conftest 에서 직접 호출 가능.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.document_type import DocumentType
from app.db.session import SessionLocal


DEFAULT_SEED_PATH = Path(__file__).resolve().parent / "document_types.json"


@dataclass
class SeedSummary:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0

    def __str__(self) -> str:
        return (
            f"document_types seed: "
            f"inserted={self.inserted}, updated={self.updated}, skipped={self.skipped}"
        )


def _load_seed_entries(json_path: Path) -> list[dict[str, Any]]:
    text = json_path.read_text(encoding="utf-8")
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError(f"seed file must be a JSON array of objects: {json_path}")
    return data


def _apply_entry_to_model(model: DocumentType, entry: dict[str, Any]) -> None:
    model.name = entry["name"]
    model.category = entry["category"]
    model.is_long_term_certification = bool(entry["is_long_term_certification"])
    model.default_validity_days = entry.get("default_validity_days")
    model.renewal_start_days_before_expiry = entry.get("renewal_start_days_before_expiry")
    model.required_fields = list(entry.get("required_fields", []))
    model.keywords = list(entry.get("keywords", []))


def run_seed(
    session: Session,
    *,
    force: bool = False,
    json_path: Path | None = None,
) -> SeedSummary:
    """idempotent seed. ``force=True`` 면 같은 code 라도 UPDATE."""
    path = json_path or DEFAULT_SEED_PATH
    entries = _load_seed_entries(path)
    summary = SeedSummary()

    for entry in entries:
        code = entry["code"]
        existing = session.execute(
            select(DocumentType).where(DocumentType.code == code)
        ).scalar_one_or_none()

        if existing is None:
            new_dt = DocumentType(code=code)
            _apply_entry_to_model(new_dt, entry)
            session.add(new_dt)
            summary.inserted += 1
        elif force:
            _apply_entry_to_model(existing, entry)
            summary.updated += 1
        else:
            summary.skipped += 1

    session.commit()
    return summary


def _cli() -> None:
    parser = argparse.ArgumentParser(description="Seed document_types from JSON.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="기존 row 도 UPDATE (admin 이 DB 에서 수정한 값을 덮어쓰니 주의)",
    )
    parser.add_argument(
        "--json",
        type=Path,
        default=None,
        help=f"시드 JSON 경로 (기본: {DEFAULT_SEED_PATH})",
    )
    args = parser.parse_args()

    with SessionLocal() as session:
        summary = run_seed(session, force=args.force, json_path=args.json)
        print(summary)


if __name__ == "__main__":
    _cli()
