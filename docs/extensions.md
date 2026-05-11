# 확장 노트 (2차·3차) — 구조만 열어둔 항목

설계서 `docs/design.md` 13장의 2차·3차 확장 항목을 실제 코드 트리거 조건과 함께 정리한다.
이 문서는 **현재 구현되지 않은** 항목의 발자국 — 인터페이스/TODO 주석/마이그레이션 자리만
잡혀 있다.

각 항목은 commit 5 단계에서 보강될 예정이다.

---

## A. 처리 모델 전환: BackgroundTasks → Celery (3차)

### 현재 (1차 MVP)

- 업로드 후 OCR/LLM 파이프라인은 FastAPI ``BackgroundTasks`` 로 단일 프로세스 안에서 실행.
- 진입점: `app.services.extraction_service.run_extraction_pipeline(document_file_id: int) -> None`.
- 라우터(`app/api/routers/uploads.py`)는 `background_tasks.add_task(run_extraction_pipeline, df.id)`
  만 호출. OCR/LLM/Rule Engine 을 라우터에서 직접 호출하지 않으므로 큐 교체가 1줄로 가능.

### 전환 트리거 (다음 조건 중 하나)

1. **동시 업로드 5회/분 이상** 이 일상화되어 BackgroundTasks 가 처리 지연을 누적시킴.
2. **OCR/LLM 평균 처리 시간 10초 이상** (예: Tesseract 미설치로 Document AI 호출, 또는
   페이지 수 한도를 늘림). 이 경우 워크로드가 길어져 앱 재시작 시 손실 가능성↑.
3. **다중 인스턴스 배포** (수평 스케일)이 필요해짐. BackgroundTasks 는 인스턴스 메모리에
   국한되므로 작업이 한 인스턴스에 묶임.
4. **재시도/스케줄 큐 기능** 이 필요 (지수 backoff, 시간 지정 재시도, 우선순위).

### 마이그레이션 단계

1. Redis(또는 RabbitMQ) 인프라 추가.
2. `celery` 의존성 추가, `app/celery_app.py` 작성.
3. `run_extraction_pipeline` 위에 `@celery_app.task(name="extraction.run")` 데코레이션.
4. 라우터의 `background_tasks.add_task(run_extraction_pipeline, df.id)` 를
   `run_extraction_pipeline.delay(df.id)` 로 교체.
5. `recover_stale_processing` 은 Celery 의 ack 기반 retry 로 대체 가능.
6. 운영 인프라: Celery worker 프로세스, beat (스케줄러), flower (모니터링).

### 1차에서 만들어 둔 안전장치

- 모든 상태 변경에 `audit_log` 기록 (`app/core/audit_log.py`).
- 앱 시작 시 `recover_stale_processing()` — `processing` 상태로
  `STALE_PROCESSING_MINUTES` 이상 멈춘 row 를 `error` 로 마킹.
- `POST /uploads/{id}/retry` — `error` / `needs_review` row 재처리 트리거.

---

## B. OCR Provider 추가 (2차)

- 인터페이스: `app.providers.ocr.base.OCRProvider` 그대로.
- 추가 대상: `GoogleDocumentAIProvider`, `AzureDocumentIntelligenceProvider`.
- 전환 트리거: 한국어 공문서 정확도 < 90%, 또는 표 인식이 필요한 시험성적서/KC 인증서가
  들어오기 시작.
- `OCR_PROVIDER` env 분기에 추가 + `factory.py` 가 새 provider 를 라우팅.

---

## C. 시험성적서/KC 등 품목·모델 기준 관리 (2차)

- 1차 MVP 의 `certification_documents.product_item` 은 단일 문자열.
- 2차에서는 별도 테이블로 정규화 예정 (`products`, `models`, `test_items`).
- 모델 코드에 `TODO(2차)` 주석으로 자리만 표시.

---

## D. 조달 프로젝트 / 계약 / 품목 DB 연계 (3차)

- 인증서가 어떤 프로젝트/계약에 영향을 주는지 자동 매칭.
- `certification_documents`, `renewal_tasks` 모델에 `TODO(3차)` 주석으로 자리만 표시.
- 자세한 범위는 설계서 13.3 참고.

---

## E. 담당자별 알림 / 알림 채널 (2차)

- 1차 MVP 는 `expiry_alerts` 만 생성. 실제 발송 로직은 없음.
- 2차에서 `channel` (email/slack/kakao/telegram), `recipient_user_id`, `payload` 컬럼 추가
  예정 — 모델에 `TODO(2차)` 주석.
