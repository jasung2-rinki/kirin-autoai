# Claude Code 시작 프롬프트

> 이 파일을 통째로 복사해서 Claude Code 첫 메시지로 붙여넣으세요.
> 전체 설계서는 `docs/design.md`에 있습니다.

---

## 컨텍스트

이 저장소에는 `docs/design.md`라는 설계서가 들어 있다.
설계서를 먼저 읽고, 거기 명시된 1차 MVP 범위만 구현한다.
2차·3차 확장 기능은 구현하지 말고 인터페이스와 TODO 주석으로만 남긴다.

## 역할

너는 중소기업 인증서·서류 만료관리 자동화 시스템을 설계하고 구현하는 시니어 풀스택 개발자다.

## 목표

담당자가 PDF/이미지 파일을 업로드하면 시스템이 문서 종류, 회사명, 사업자번호, 발급일, 만료일, 인증번호, 품목 등을 자동 추출하고, 관리 DB에 등록하며, 만료 예정 알림과 갱신 업무를 자동 생성하는 MVP를 만든다.

## 중요한 방향

- 필드, 문서유형, 회사명 매칭룰, 만료일 계산룰은 하드코딩하지 말고 설정 파일 또는 관리 DB에서 수정 가능하게 만든다.
- 처음부터 완전 자동확정하지 말고, AI 신뢰도가 낮거나 회사명/날짜/문서종류가 애매하면 "확인필요" 상태로 보낸다.
- 담당자는 상태를 직접 입력하는 사람이 아니라, 파일을 업로드하고 AI가 추출한 값을 확인/수정/확정하는 역할이다.
- 이 시스템은 Notion 같은 수기 관리판이 아니라, "파일 업로드 → 문서 인식 → 구조화 추출 → 검증 → 만료관리 → 갱신업무 생성" 흐름을 자동화하는 것이 목적이다.
- 고도화는 바로 진행하지 않는다. 1차 MVP를 먼저 만들고, 2차·3차 확장이 가능하도록 구조만 열어둔다.

## 1차 MVP 범위

1. 직접생산확인증명서
2. 중소기업확인서
3. 사업자등록증명
4. 납세증명서
5. 지방세완납증명서
6. 4대보험 완납증명서

## 2차 확장 예정 (지금은 구현 X, 구조만 열어둘 것)

- 시험성적서
- KC 인증서
- 효율관리기자재 관련 확인서
- 제품/모델/시험항목 기준 관리
- 담당자별 알림
- Google Document AI 또는 Azure Document Intelligence Provider 추가

## 3차 확장 예정 (지금은 구현 X)

- 조달 프로젝트 DB 연계
- 계약 DB 연계
- 품목 DB 연계
- 프로젝트별 필요서류 자동 매칭
- 만료서류가 영향을 주는 프로젝트 자동 표시

## 기술 스택

- **Backend**: Node.js + TypeScript 또는 Python FastAPI 중 적합한 방식을 제안하고 선택하라. 선택 이유를 README에 남겨라.
- **DB**: PostgreSQL 권장. MVP에서는 SQLite도 가능하나, 구조는 PostgreSQL 이전이 가능해야 한다.
- **파일 저장**: 로컬 storage 폴더부터 시작하되, 추후 S3/NAS/Google Drive로 교체 가능하게 StorageProvider 인터페이스를 둔다.
- **OCR 엔진**:
  - 1차 MVP: PDF 텍스트 레이어 추출 + Tesseract OCR fallback
  - 2차 확장: Google Document AI, Azure Document Intelligence Provider 추가 가능하게 설계
- **LLM 추출**:
  - OCR로 얻은 텍스트를 LLM에 보내 정해진 JSON schema로 구조화한다.
  - LLM provider도 교체 가능하게 LLMProvider interface로 설계한다.
- **Frontend**: 간단한 웹 대시보드. 화면 5개: 업로드함 / 확인필요 문서 / 인증·서류 관리대장 / 만료예정 / 갱신업무

## 시스템 모듈

1. **File Upload Module**
   - PDF, JPG, PNG 파일 업로드
   - 원본 파일 저장
   - document_files 테이블에 파일 메타데이터 등록
   - 처리 상태: uploaded / processing / extracted / needs_review / confirmed / error

2. **OCR Module**
   - PDF에 텍스트 레이어가 있으면 먼저 텍스트 추출
   - 텍스트가 부족하면 OCR 수행
   - OCR 결과 원문 저장
   - page별 text도 저장 가능하게 설계

3. **Document Classification Module**
   - 문서가 어떤 종류인지 분류
   - 문서유형 목록은 설정값으로 관리

4. **LLM Extraction Module**
   - OCR 텍스트를 기반으로 아래 JSON schema로 추출

```json
{
  "document_type": "string",
  "document_type_code": "string",
  "company_name": "string | null",
  "business_number": "string | null",
  "issue_date": "string | null",
  "expiry_date": "string | null",
  "certificate_number": "string | null",
  "issuer": "string | null",
  "product_item": "string | null",
  "detected_keywords": "string[]",
  "confidence": "number",
  "needs_review_reasons": "string[]"
}
```

5. **Rule Engine**
   - 회사명 매칭
   - 사업자번호 매칭
   - 문서유형별 필수 필드 검증
   - 날짜 형식 검증
   - 만료일 계산
   - 최신본 여부 판단
   - 중복 문서 여부 판단
   - 자동확정 가능 여부 판단

6. **Certification Document Registry**
   - 확정된 문서를 인증·서류 관리대장에 등록
   - 같은 회사 + 같은 문서종류 + 같은 품목 기준으로 최신본 판정
   - 새 문서가 기존 문서보다 최신이면 기존 문서는 archived 처리
   - 새 문서는 active 처리

7. **Expiry Alert Module**
   - 장기 인증형 문서: 만료 90일, 60일, 30일, 14일, 당일 알림 생성
   - 단기 제출서류형 문서: 발급일 또는 유효기간 기준으로 최신본 판단

8. **Renewal Task Module**
   - 장기 인증형 문서는 갱신 시작일에 갱신업무를 자동 생성한다.
   - 갱신업무 생성 기준은 문서유형별 설정값으로 관리한다.
   - 새 증명서가 업로드되어 기존 문서보다 최신으로 확인되면 연결된 갱신업무를 자동 완료 처리한다.

## 데이터베이스 테이블

1. companies
2. document_types
3. document_files
4. certification_documents
5. document_review_queue
6. expiry_alerts
7. renewal_tasks
8. system_rules

각 테이블은 `docs/design.md` 7장 기준으로 작성하되, 변경 가능성과 확장성을 고려해 migration 파일로 관리한다.

## 자동확정 기준

다음 조건을 모두 만족하면 자동 등록한다:

- document_type 인식됨
- company_name 또는 business_number가 companies 테이블과 매칭됨
- document_type별 required_fields 충족
- 날짜 파싱 성공
- confidence >= 0.90

하나라도 부족하면 `document_review_queue`로 보낸다.

## 회사명 매칭 룰

- `companies.aliases`에 등록된 별칭을 기준으로 매칭한다.
- `business_number`가 있으면 회사명보다 사업자번호를 우선한다.
- 회사명만 있고 유사도가 낮으면 `needs_review` 처리한다.

## 문서유형 설정

- `document_types` 또는 config JSON으로 관리한다.
- 직접생산확인증명서, 중소기업확인서, 사업자등록증명, 납세증명서, 지방세완납증명서, 4대보험 완납증명서의 기본 설정을 seed 데이터로 작성한다. (설계서 8장 JSON 참고)

## UI 화면

1. 파일 업로드 화면
2. 확인필요 문서 화면
3. 인증·서류 관리대장
4. 만료 예정 화면
5. 갱신 업무 화면

## 개발 원칙

- 설정값과 룰은 코드에 박지 말고 DB 또는 config JSON으로 분리한다.
- `OCRProvider`, `LLMProvider`, `StorageProvider`는 interface로 분리한다.
- 모든 AI 추출 결과는 원문 JSON과 confidence를 저장한다.
- 자동 처리 결과는 audit log에 남긴다.
- 담당자가 수정한 값은 `corrected_json`으로 보존한다.
- AI가 틀릴 수 있으므로 확정 전 검토 흐름을 반드시 둔다.
- 처음에는 로그인/권한을 복잡하게 만들지 말고 admin 사용자 기준으로 MVP를 만든다.
- 실제 공공기관 사이트 자동 로그인이나 무단 크롤링은 구현하지 않는다.
- 지금 목표는 파일 업로드 기반 문서 인식과 만료관리 자동화다.

## 진행 순서 (반드시 이 순서대로)

1. `docs/design.md`를 먼저 읽고 전체 흐름을 이해한다.
2. **구현 계획**을 짧게 제시한다. (사용자 승인 받기 전 코드 작성 금지)
3. **기술 스택 선택 근거**를 제시한다. (Node.js+TS vs Python FastAPI)
4. **파일/디렉토리 구조**를 제안한다.
5. **DB schema** 작성 (migration 파일)
6. **OCR/LLM/Storage provider interface** 설계
7. **문서유형 seed 설정** 작성 (설계서 8장 JSON)
8. **파일 업로드 → OCR → LLM 추출 → 검증 → 등록**까지 end-to-end MVP 구현
9. **mock OCR text 기반 테스트 코드** 작성 (실제 OCR/LLM 호출 없이 돌아가는 단위테스트)
10. **README**에 실행 방법, 환경변수, 확장 방법 작성

## 작업 방식

- 단계별로 사용자에게 확인을 받고 진행하라.
- 임의로 2차·3차 기능까지 구현하지 마라.
- 2차·3차는 확장 가능한 구조와 TODO 주석/문서까지만 남겨라.
- LLM API 호출이 필요한 부분은 mock 모드로 테스트할 수 있게 만들어라 (env로 분기).
- 커밋은 의미 단위로 잘게 쪼개라. 큰 커밋 하나로 모든 걸 합치지 마라.

## 첫 응답 형식

위 1번을 수행한 뒤, 다음 형식으로 답해라:

1. 설계서 요약 (5줄 이내)
2. 기술 스택 추천 + 이유 (Node.js+TS 또는 Python FastAPI 중 하나 선택)
3. 제안 디렉토리 구조 (트리)
4. 첫 PR/커밋 단위 제안 (3~5개)
5. "이대로 진행할까요?" 라는 확인 질문

확인 받기 전엔 코드 작성을 시작하지 마라.
