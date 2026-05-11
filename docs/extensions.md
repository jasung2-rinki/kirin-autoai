# 확장 노트 (2차·3차)

설계서 `docs/design.md` 13장의 2차·3차 확장 항목을 실제 코드 트리거 조건과 함께 정리한다.
**현재 구현되지 않은** 항목의 발자국 — 인터페이스/TODO 주석/마이그레이션 자리만 잡혀 있다.

---

## A. 처리 모델 전환: BackgroundTasks → Celery (3차)

### 현재 (1차 MVP)

- 업로드 후 OCR/LLM 파이프라인은 FastAPI `BackgroundTasks` 로 단일 프로세스 안에서 실행.
- 진입점: `app.services.extraction_service.run_extraction_pipeline(document_file_id: int) -> None`.
- 라우터(`app/api/routers/uploads.py`)는 `background_tasks.add_task(run_extraction_pipeline, df.id)`
  만 호출. OCR/LLM/Rule Engine 을 라우터에서 직접 호출하지 않으므로 큐 교체가 1줄로 가능.

### 전환 트리거 (다음 조건 중 하나)

1. **동시 업로드 5회/분 이상** 이 일상화되어 BackgroundTasks 가 처리 지연을 누적시킴.
2. **OCR/LLM 평균 처리 시간 10초 이상** (예: Document AI 호출, 또는 페이지 수 한도 상향).
3. **다중 인스턴스 배포** (수평 스케일). BackgroundTasks 는 인스턴스 메모리에 국한.
4. **재시도/스케줄 큐 기능** 이 필요 (지수 backoff, 시간 지정 재시도, 우선순위).

### 마이그레이션 단계

1. Redis (또는 RabbitMQ) 인프라 추가.
2. `celery` 의존성 추가, `app/celery_app.py` 작성.
3. `run_extraction_pipeline` 위에 `@celery_app.task(name="extraction.run")` 데코레이션.
4. 라우터의 `background_tasks.add_task(run_extraction_pipeline, df.id)` 를
   `run_extraction_pipeline.delay(df.id)` 로 교체.
5. `recover_stale_processing` 은 Celery 의 ack 기반 retry 로 대체.
6. 운영 인프라: Celery worker, beat (스케줄러 — `/admin/sweep` 을 cron 으로 교체), flower.

### 1차에서 만들어 둔 안전장치

- 모든 상태 변경에 `audit_log` 기록 (`app/core/audit_log.py`).
- 앱 시작 시 `recover_stale_processing()` — `processing` 상태로 `STALE_PROCESSING_MINUTES`
  이상 멈춘 row 를 `error` 로 마킹.
- `POST /uploads/{id}/retry` — `error` / `needs_review` row 재처리 트리거.

---

## B. OCR Provider 추가 (2차)

### 현재 인터페이스

```python
# app/providers/ocr/base.py
class OCRProvider(ABC):
    name: str
    @abstractmethod
    def extract(self, file_path: Path, *, mime_type: str | None = None) -> OCRResult: ...
```

### 추가 대상

- `GoogleDocumentAIProvider` — google-cloud-documentai SDK
- `AzureDocumentIntelligenceProvider` — azure-ai-formrecognizer SDK

### 전환 트리거

- 한국어 공문서 정확도 < 90% (Tesseract 한계).
- 표 인식이 필요한 시험성적서/KC 인증서 (2차 문서 범위) 가 들어오기 시작.
- 비용 < 신뢰성 트레이드오프가 정당해질 만큼 처리 건수 증가.

### 구현 단계

1. provider 파일 작성 (`pdf_text.py`, `tesseract.py` 패턴 따라).
2. `OCRProvider.name` 에 식별자 추가.
3. `app/providers/ocr/factory.py` 의 `get_ocr_provider()` 분기에 추가.
4. `app/config.py` 의 `OCR_PROVIDER` Literal 에 새 값 추가.
5. `document_files` 에 `ocr_provider_used` 컬럼 추가 마이그레이션 (어떤 provider 가 처리했는지
   추적). TODO 주석은 `app/db/models/document_file.py` 에 이미 있음.

---

## C. 시험성적서 / KC / 효율관리기자재 (2차 문서 범위)

### 현재 (1차)

- `certification_documents.product_item` 은 단일 문자열 컬럼.
- `_archive_old_versions` 는 (회사·문서종류·product_item) 그룹 기준으로 latest 판정.

### 2차 추가 범위

- `products`, `models`, `test_items` 테이블 정규화.
- `certification_documents` 에 `product_id`, `model_id` FK 추가 (마이그레이션 + 모델 TODO 위치).
- 시험성적서 최신본 판정은 (회사 + 문서종류 + 제품 + 모델 + 시험항목) 기준으로 확장
  (설계 11장 후반).
- 문서유형별 커스텀 추출 프롬프트 (`document_types.extraction_prompt_override` 컬럼,
  TODO 자리 있음).

---

## D. 조달 프로젝트 / 계약 / 품목 DB 연계 (3차)

### 핵심 흐름

```
프로젝트 (조달 입찰 등)
   └─ 필요서류 체크리스트
        └─ 매칭: 회사 × 문서종류 × 품목/모델/시험항목 → CertificationDocument (is_latest)
             └─ 만료/부족 표시
```

### 추가 테이블 (예정)

- `projects` (프로젝트 마스터, 조달번호, MAS 계약번호 등)
- `project_required_documents` (프로젝트별 필요서류 정의)
- `project_document_links` (프로젝트와 cert_doc 의 자동/수동 매칭 결과)

### 1차에서 자리 잡아둔 곳

- `certification_documents` 모델에 `TODO(3차): linked_project_ids` 주석.
- `renewal_tasks` 모델에 `TODO(3차): linked_project_id` 주석 (영향받는 프로젝트).
- 외부 데이터 (나라장터/홈택스 등)는 별도 프로젝트로 분리 (설계 13.3).

---

## E. 담당자별 알림 / 알림 채널 (2차)

### 현재 (1차)

- `expiry_alerts` row 만 생성. status='pending' 으로 들어가지만 실제 발송은 없음.

### 2차 추가

- `expiry_alerts` 에 `channel` (email/slack/kakao/telegram), `recipient_user_id`,
  `payload` (JSON) 컬럼 추가.
- `companies` 에 `assignee_user_id` 매핑 + `document_types` 에도 담당자 override.
- 발송 워커: cron 또는 sweep 에서 today 의 pending alert 를 채널별로 보냄.
- 실패 처리: status='failed' + retry.

---

## F. DB-backed Audit Log (2차/3차)

### 현재 (1차)

- `app/core/audit_log.py` 는 Python logging 으로 한 줄 기록.
- 이벤트: `document_file.created`, `document_file.status`, `document_file.dedup`,
  `certification_document.created`, `certification_document.archived`,
  `expiry_alert.created`, `renewal_task.created`, `renewal_task.completed`,
  `review_queue.created`, `review_queue.confirmed`, `review_queue.rejected`,
  `review_queue.deleted`.

### 2차 확장

- `audit_logs` 테이블 추가 (id, event, actor_user_id, target_entity_type, target_entity_id,
  payload JSON, created_at).
- `audit()` 함수를 dual-write: logging + DB insert.
- `/audit/logs` 조회 API.

---

## G. 운영 환경 전환 (SQLite → PostgreSQL)

### 준비된 부분

- 모든 모델과 마이그레이션이 dialect-agnostic SQLAlchemy 타입 사용.
- JSON 컬럼은 `sa.JSON` (JSONB 같은 Postgres-only 타입 회피).
- Boolean server_default 는 `sa.true()/false()` (양쪽 호환).
- `psycopg[binary]` 가 `pyproject.toml` 의 base dependency 에 이미 포함.

### 단계

1. PostgreSQL 인스턴스 준비.
2. `.env` 의 `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/cert`.
3. `python -m alembic upgrade head` — 같은 마이그레이션 그대로 동작.
4. (선택) JSON 인덱스가 필요하면 Postgres 전용 GIN 인덱스를 새 마이그레이션으로 추가
   (`dialect_name == 'postgresql'` 조건부 op).

---

## H. 권한 / 인증 (2차)

### 현재 (1차 MVP)

- 인증 없음. `uploaded_by` 등은 자유 문자열로 받음.
- 모든 사용자 = admin 가정.

### 2차

- OAuth2 / 세션 기반 로그인.
- 역할: admin / reviewer / viewer.
- 라우터 보호: `Depends(get_current_user)` + role 체크.
- audit_log 의 actor_user_id 채우기.
