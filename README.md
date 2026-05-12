# cert-expiry-system

중소기업 인증서·서류 만료 자동관리 시스템 (1차 MVP).

담당자가 PDF/이미지 파일을 업로드하면 OCR + LLM 으로 문서정보를 추출하고, Rule Engine 이
자동확정/확인필요를 판정하고, 만료알림과 갱신업무를 자동 생성한다.

## 폴더 구조

```
cert-expiry-system/
├── docs/
│   ├── design.md              ← 원본 설계서
│   └── extensions.md          ← 2차/3차 확장 노트 (BackgroundTasks → Celery 트리거 등)
├── backend/                   ← Python FastAPI 백엔드
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/versions/
│   │   └── 0001_initial_schema.py   ← 손으로 작성한 8 테이블 스키마
│   └── app/
│       ├── main.py            ← FastAPI 앱 + 정적 대시보드 mount
│       ├── config.py          ← pydantic-settings (.env)
│       ├── db/                ← SQLAlchemy 2.x models + session
│       ├── seeds/             ← document_types.json + seed_runner
│       ├── providers/         ← storage/ocr/llm provider 인터페이스 + 구현
│       ├── services/          ← upload, extraction, rule_engine, registry, expiry, renewal
│       ├── api/routers/       ← uploads/review/registry/expiry/renewal
│       ├── schemas/           ← Pydantic ExtractionResult (LLM 강제 출력 스키마)
│       └── core/              ← audit_log
├── frontend/dashboard/        ← 정적 HTML + Vanilla JS 대시보드 (5 페이지)
│   ├── index.html, upload.html, review.html, registry.html, expiry.html, renewal.html
│   └── static/api.js, styles.css
└── tests/                     ← pytest (rule engine + end-to-end + dedup/archive)
```

## 기술 스택

| 영역 | 선택 | 이유 |
|---|---|---|
| Backend | Python + FastAPI | OCR/PDF 생태계 (pdfplumber, pytesseract, pdf2image), 한국어 처리 레퍼런스, pydantic 으로 LLM 구조화 출력 강제 |
| DB | SQLAlchemy 2.x + Alembic | dialect-agnostic JSON 으로 SQLite (MVP) ↔ PostgreSQL (운영) 호환 |
| OCR | PDF 텍스트 추출 + Tesseract fallback | 비용 0, 한국어 가능. PDF 렌더링은 PyMuPDF — **Poppler 불필요** (pip 만으로 동작). Provider 추상화로 2차 확장에서 Google/Azure 교체 가능 |
| LLM | **Anthropic Claude (기본)** + OpenAI 옵션 | 한국어 공문서 추출 안정성 우선. 둘 다 tool use 강제로 schema-conforming JSON 보장 |
| Frontend | 정적 HTML + Vanilla JS | 1차 MVP 5 화면 가벼움. 공통 fetch/에러 처리는 `static/api.js` 단일 모듈에 분리해 React 교체 시 1 파일만 갈아끼움 |
| 비동기 | FastAPI BackgroundTasks | OCR/LLM 백그라운드. 3차 확장에서 Celery 전환 가능 (`run_extraction_pipeline.delay(id)`) |

## 빠르게 띄우기

### Windows (가장 간편)

프로젝트 루트에 `setup.bat` / `start.bat` 두 스크립트가 있다.

```cmd
:: 최초 1회: venv 생성 + 의존성 설치 + .env 생성 + DB 마이그레이션 + seed
setup.bat

:: 평소 사용: 서버 실행 + 기본 브라우저로 대시보드 자동 오픈
start.bat
```

- 접속 URL: **http://127.0.0.1:8000/** (start.bat 이 3초 후 자동으로 연다)
- 서버 종료: start.bat 콘솔창에서 **Ctrl+C**
- 다시 띄우려면 `start.bat` 만 실행 (setup 은 의존성 변경 시에만 재실행)

> 이전에 한 번 setup 을 돌렸던 환경이면, 의존성이 바뀐 뒤 (예: pdf2image → PyMuPDF 전환)
> 에는 `setup.bat` 을 다시 한 번 실행해 새 패키지를 설치하라. 이전 패키지 정리가 필요하면
> 가상환경 안에서 `pip uninstall -y pdf2image` 도 권장.

`setup.bat` 직후, `LLM_PROVIDER=anthropic` (기본) 으로 동작하려면 `backend\.env` 의
`ANTHROPIC_API_KEY` 를 채워야 한다. 키 없이 동작만 확인하려면 `.env` 의 `LLM_PROVIDER`
를 `mock` 으로 바꾼다 (Mock provider 가 keyword heuristic 으로 동작).

### macOS / Linux (또는 수동 실행)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate                # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

cp .env.example .env                     # ANTHROPIC_API_KEY 또는 LLM_PROVIDER=mock 설정

python -m alembic upgrade head
python -m app.seeds.seed_runner

uvicorn app.main:app --host 127.0.0.1 --port 8000
```

브라우저로 http://127.0.0.1:8000/ 접속 → 5 화면 (대시보드/업로드/확인필요/관리대장/만료예정/갱신업무).

## 환경변수 (.env)

| 변수 | 기본 | 설명 |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./cert.db` | 운영은 `postgresql+psycopg://...` |
| `STORAGE_PROVIDER` | `local` | `s3` / `gdrive` 는 2차 확장 |
| `STORAGE_LOCAL_DIR` | `./storage` | 업로드 원본 저장 위치 |
| `OCR_PROVIDER` | `auto` | `auto` / `pdf_text` / `tesseract` / `mock` |
| `OCR_TESSERACT_LANG` | `kor+eng` | Tesseract 언어 모델 |
| `OCR_MIN_TEXT_LENGTH` | `300` | PDF 텍스트 레이어가 이 길이 미만이면 Tesseract fallback |
| `LLM_PROVIDER` | `anthropic` | `anthropic` (기본) / `openai` / `mock` |
| `ANTHROPIC_API_KEY` | — | `LLM_PROVIDER=anthropic` 일 때 필수 |
| `ANTHROPIC_MODEL` | `claude-sonnet-4-6` | |
| `OPENAI_API_KEY` | — | `LLM_PROVIDER=openai` 일 때 필수 |
| `OPENAI_MODEL` | `gpt-4o-mini` | |
| `AUTO_CONFIRM_MIN_CONFIDENCE` | `0.90` | 자동확정 임계치 |
| `MAX_UPLOAD_SIZE_BYTES` | `20971520` (20MB) | |
| `MAX_PAGE_COUNT` | `10` | |
| `STALE_PROCESSING_MINUTES` | `10` | 앱 시작 시 N분 이상 `processing` 인 row 를 error 로 복구 |

## 테스트

```bash
cd backend
pytest -v
```

49 케이스: Rule Engine 단위 (정규화, 회사 매칭, 자동확정 분기 모서리) + 6 문서 유형 end-to-end
(자동확정 + 알림 + 갱신업무) + dedup/archive/demote/retry 시나리오. 모든 외부 호출은 mock
provider 로 대체되어 API 키 / Tesseract / 네트워크 없이 실행된다.

테스트는 매번 `alembic upgrade head` → `seed_runner.run_seed` 순으로 빈 SQLite 를 셋업한다.

## 처리 흐름 (한 화면)

```
POST /uploads
  │
  ├─ 사이즈/페이지수 검증 (20MB / 10p)
  ├─ file_sha256 계산
  ├─ DEDUP: 같은 hash + extraction_json 있는 row 존재?
  │   └─ YES → 새 row + 같은 stored_path + extraction_json 복사 + needs_review + review_queue
  │            (OCR/LLM 스킵)
  └─ NO → 저장 + row 생성 (status=uploaded) + BackgroundTask 등록 → 201

  [BackgroundTask] run_extraction_pipeline(id)
    uploaded → processing
      OCR.extract(path) → ocr_text + pages
      LLM.extract(text, hints) → ExtractionResult JSON
    → extracted
      rule_engine.evaluate(extraction)
      ├─ auto_confirm: registry_service.register_confirmed
      │   ├─ CertificationDocument 생성 (status: active/expiring_soon/expired)
      │   ├─ 같은 (회사·문서종류·품목) 의 기존 latest 비교
      │   │   ├─ 새가 더 신선: 기존 archived + renewal_task 자동 완료
      │   │   └─ 기존이 더 신선: 새 row 가 is_latest=False 강등
      │   ├─ 장기 인증형: expiry_alerts (T-90/60/30/14/0 중 미래만) 생성
      │   └─ renewal_start 이미 도래: renewal_task 생성
      │   → status=confirmed
      └─ else: send_to_review_queue (사유 list) → status=needs_review

  [실패 시] finally 가드가 비-터미널 상태를 error 로 강제 + last_error 기록
```

## 확장 (2차/3차)

`docs/extensions.md` 참고. 1차 MVP 에서 자리만 잡아둔 항목:

- OCR Provider: Google Document AI / Azure Document Intelligence
- 시험성적서/KC/효율관리기자재 — 품목·모델·시험항목 정규화
- 알림 채널 (이메일/슬랙/카카오워크/텔레그램) + 담당자 매핑
- BackgroundTasks → Celery (트리거 조건 + 마이그레이션 단계 명시)
- 조달 프로젝트 / 계약 / 품목 DB 연계
- DB-backed audit_log + 권한

## 라이선스

(설정 미정)
