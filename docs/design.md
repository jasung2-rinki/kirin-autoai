# 인증서·서류 만료 자동관리 시스템 설계서 및 개발 프롬프트

## 1. 프로젝트 목적

이 프로젝트의 목적은 담당자가 인증서·증명서·서류 파일을 업로드하면 시스템이 문서 내용을 자동으로 인식하고, 발급일·만료일·회사명·사업자번호·품목·인증번호 등을 추출하여 만료관리와 갱신업무 생성을 자동화하는 것이다.

핵심 목표는 다음과 같다.

- 담당자는 문서 상태를 직접 입력하지 않는다.
- 담당자는 PDF, 이미지, 스캔본 등 원본 파일을 업로드한다.
- 시스템이 문서종류, 회사명, 발급일, 만료일, 인증번호, 품목 등을 자동 추출한다.
- 시스템이 유효기간, 만료예정, 만료 상태를 자동 계산한다.
- 장기 인증형 문서는 만료 전 갱신업무를 자동 생성한다.
- 단기 제출서류형 문서는 제출 시점에 최신본 여부를 판단한다.
- AI 인식 결과가 애매하면 담당자 확인 화면으로 보낸다.

이 시스템은 단순한 문서대장이 아니라 `파일 업로드 → 문서 인식 → 구조화 추출 → 검증 → 등록 → 만료 알림 → 갱신업무 생성` 흐름을 자동화하는 업무 시스템이다.

---

## 2. 1차 MVP 범위

1차 목표는 모든 인증업무를 완전 자동화하는 것이 아니다. 우선 파일 업로드 기반 문서 인식과 만료관리 자동화를 구현한다.

### 2.1 1차 대상 문서

| 구분 | 문서명 | 관리 방식 |
|---|---|---|
| 장기 인증형 | 직접생산확인증명서 | 만료일 기준 갱신업무 생성 |
| 장기 인증형 | 중소기업확인서 | 만료일 기준 갱신업무 생성 |
| 단기 제출서류형 | 사업자등록증명 | 발급일 기준 최신본 관리 |
| 단기 제출서류형 | 납세증명서 | 문서 내 유효기간 기준 관리 |
| 단기 제출서류형 | 지방세완납증명서 | 문서 내 유효기간 기준 관리 |
| 단기 제출서류형 | 4대보험 완납증명서 | 문서 내 유효기간 기준 관리 |

### 2.2 2차 확장 대상

| 구분 | 문서명 | 비고 |
|---|---|---|
| 시험자료 | 시험성적서 | 품목, 모델, 시험항목 기준 관리 필요 |
| 제품인증 | KC 인증서 | 품목·모델 기준 관리 필요 |
| 제품인증 | 효율관리기자재 관련 확인서 | 제품별 관리 필요 |
| 조달자료 | MAS 계약 관련 서류 | 계약번호·품목 연계 필요 |
| 우수제품 | 조달우수제품 신청·지정 관련 서류 | 프로젝트 업무와 연계 필요 |

---

## 3. 문서 유형 구분

### 3.1 장기 인증형 문서

장기 인증형 문서는 만료 전에 갱신 준비가 필요한 문서다.

예시:

- 직접생산확인증명서
- 중소기업확인서
- 제품 인증서
- 시험성적서
- KC 인증서
- 효율관리기자재 관련 확인서

관리 방식:

```text
만료일 확인
↓
만료 90일/60일/30일/14일 전 알림
↓
갱신업무 자동 생성
↓
새 문서 업로드 시 기존 문서 구버전 처리
↓
새 문서 기준 다음 갱신일 자동 설정
```

### 3.2 단기 제출서류형 문서

단기 제출서류형 문서는 특정 신청이나 제출 시점에 최신본 여부가 중요한 문서다.

예시:

- 사업자등록증명
- 납세증명서
- 지방세완납증명서
- 4대보험 완납증명서
- 법인등기부등본
- 인감증명서
- 사용인감계

관리 방식:

```text
발급일 또는 유효기간 확인
↓
문서 등록
↓
특정 프로젝트 제출 시점에 최신본 여부 판단
↓
오래된 문서면 재발급 요청
```

단기 제출서류는 매일 만료 알림을 많이 보내면 업무 피로도가 높아진다. 따라서 단기 제출서류는 일반 만료 알림보다 `제출 업무 연결 시 최신본 검사`가 더 중요하다.

---

## 4. 전체 시스템 흐름

```text
담당자 파일 업로드
↓
파일 저장 및 원본 DB 등록
↓
PDF 텍스트 레이어 추출
↓
텍스트 부족 시 OCR 수행
↓
OCR 또는 추출 텍스트 저장
↓
LLM이 문서정보를 JSON으로 구조화
↓
Rule Engine이 회사명·사업자번호·날짜·문서유형 검증
↓
자동확정 가능 여부 판단
↓
자동확정 가능: 인증·서류 관리대장 등록
자동확정 불가: 확인필요 큐로 이동
↓
만료일 기준 알림 생성
↓
장기 인증형 문서는 갱신 시작일에 갱신업무 자동 생성
↓
새 문서가 들어오면 기존 문서 구버전 처리 및 갱신업무 완료 처리
```

---

## 5. 문서 인식 엔진 방향

### 5.1 1차 문서 인식 엔진

1차 MVP는 다음 구조를 추천한다.

```text
PDF 텍스트 추출 우선
+ OCR fallback
+ LLM 구조화 추출
+ Rule Engine 검증
```

구성:

- PDF에 텍스트 레이어가 있으면 먼저 텍스트를 추출한다.
- 텍스트가 없거나 너무 적으면 OCR을 수행한다.
- OCR 결과 또는 PDF 추출 텍스트를 LLM에 전달한다.
- LLM은 정해진 JSON schema로 문서 정보를 추출한다.
- Rule Engine이 회사명, 사업자번호, 날짜, 문서유형, 필수 필드 충족 여부를 검증한다.
- 신뢰도가 낮으면 담당자 확인으로 보낸다.

추천 OCR 후보:

- Tesseract OCR
- Google Document AI
- Azure Document Intelligence

1차 MVP에서는 비용과 속도를 고려해 `Tesseract OCR + PDF 텍스트 추출 + LLM 구조화 추출`부터 시작한다. 다만 OCR 엔진은 교체 가능하도록 `OCRProvider` 인터페이스로 설계한다.

### 5.2 OCR Provider 구조

OCR 엔진은 하드코딩하지 않는다.

```text
OCRProvider Interface
├─ PdfTextProvider
├─ TesseractProvider
├─ GoogleDocumentAIProvider
└─ AzureDocumentIntelligenceProvider
```

1차에서는 `PdfTextProvider`와 `TesseractProvider`만 구현한다.
2차 이후 정확도가 부족한 문서부터 Google Document AI 또는 Azure Document Intelligence를 붙인다.

---

## 6. LLM 추출 JSON Schema

LLM은 문서를 자유롭게 설명하지 말고 반드시 아래 형식으로 반환해야 한다.

```json
{
  "document_type": "직접생산확인증명서",
  "document_type_code": "DIRECT_PRODUCTION_CERT",
  "company_name": "주식회사 기린",
  "business_number": "000-00-00000",
  "issue_date": "2026-05-01",
  "expiry_date": "2028-04-30",
  "certificate_number": "제2026-00000호",
  "issuer": "중소기업유통센터",
  "product_item": "데스크톱컴퓨터",
  "detected_keywords": ["직접생산확인증명서", "유효기간"],
  "confidence": 0.92,
  "needs_review_reasons": []
}
```

필드 설명:

| 필드 | 설명 |
|---|---|
| document_type | 문서명 |
| document_type_code | 내부 문서유형 코드 |
| company_name | 문서에서 추출한 회사명 |
| business_number | 사업자번호 |
| issue_date | 발급일 |
| expiry_date | 만료일 또는 유효기간 종료일 |
| certificate_number | 인증번호, 확인번호, 증명번호 등 |
| issuer | 발급기관 |
| product_item | 품목 또는 제품명 |
| detected_keywords | 문서유형 판단에 사용된 키워드 |
| confidence | AI 추출 신뢰도 |
| needs_review_reasons | 확인필요 사유 |

---

## 7. 데이터베이스 설계 초안

### 7.1 companies

회사 마스터.

| 필드 | 설명 |
|---|---|
| id | 회사 ID |
| canonical_name | 표준 회사명 |
| business_number | 사업자번호 |
| aliases | 회사명 별칭 JSON |
| active | 사용 여부 |
| created_at | 생성일 |
| updated_at | 수정일 |

예시 aliases:

```json
["주식회사 기린", "㈜기린", "기린", "KIRIN"]
```

### 7.2 document_types

문서유형 설정 테이블.

| 필드 | 설명 |
|---|---|
| id | 문서유형 ID |
| code | 문서유형 코드 |
| name | 문서명 |
| category | 장기인증 / 단기증명 / 시험자료 / 제품인증 등 |
| is_long_term_certification | 장기 인증형 여부 |
| default_validity_days | 기본 유효기간 |
| renewal_start_days_before_expiry | 만료 며칠 전 갱신업무 생성할지 |
| required_fields | 필수 필드 JSON |
| keywords | 문서 인식 키워드 JSON |
| active | 사용 여부 |

### 7.3 document_files

업로드된 원본 파일 관리.

| 필드 | 설명 |
|---|---|
| id | 파일 ID |
| original_filename | 원본 파일명 |
| stored_path | 저장 경로 |
| mime_type | 파일 형식 |
| uploaded_by | 업로드자 |
| upload_status | uploaded / processing / extracted / needs_review / confirmed / error |
| ocr_text | OCR 또는 텍스트 추출 결과 |
| extraction_json | LLM 추출 원본 JSON |
| created_at | 생성일 |
| updated_at | 수정일 |

### 7.4 certification_documents

확정 등록된 인증·서류 관리대장.

| 필드 | 설명 |
|---|---|
| id | 문서 ID |
| company_id | 회사 ID |
| document_type_id | 문서유형 ID |
| document_file_id | 원본 파일 ID |
| document_name | 문서명 |
| company_name_extracted | 추출 회사명 |
| business_number_extracted | 추출 사업자번호 |
| issue_date | 발급일 |
| expiry_date | 만료일 |
| certificate_number | 인증번호 |
| issuer | 발급기관 |
| product_item | 품목 |
| status | active / expiring_soon / expired / archived |
| is_latest | 최신본 여부 |
| archived_at | 구버전 처리일 |
| created_at | 생성일 |
| updated_at | 수정일 |

### 7.5 document_review_queue

AI 인식 결과 확인필요 문서.

| 필드 | 설명 |
|---|---|
| id | 검토 ID |
| document_file_id | 파일 ID |
| extracted_json | AI 추출 결과 |
| review_status | pending / confirmed / rejected |
| review_reason | 확인필요 사유 |
| confirmed_by | 확정자 |
| confirmed_at | 확정일 |
| corrected_json | 담당자 수정값 |

### 7.6 expiry_alerts

만료 알림 테이블.

| 필드 | 설명 |
|---|---|
| id | 알림 ID |
| certification_document_id | 대상 문서 ID |
| alert_type | 90일전 / 60일전 / 30일전 / 14일전 / 당일 |
| alert_date | 알림 예정일 |
| sent_at | 발송일 |
| status | pending / sent / skipped |

### 7.7 renewal_tasks

갱신업무 테이블.

| 필드 | 설명 |
|---|---|
| id | 업무 ID |
| certification_document_id | 기준 문서 ID |
| company_id | 회사 ID |
| document_type_id | 문서유형 ID |
| title | 업무명 |
| status | pending / preparing / submitted / completed / on_hold |
| start_date | 시작일 |
| due_date | 만료일 |
| completed_at | 완료일 |
| completed_by_document_id | 완료를 발생시킨 새 문서 ID |

### 7.8 system_rules

변경 가능한 시스템 룰.

| 필드 | 설명 |
|---|---|
| id | 룰 ID |
| rule_key | 룰 키 |
| rule_value | 룰 값 JSON |
| description | 설명 |
| active | 사용 여부 |

---

## 8. 문서유형 설정 예시

```json
[
  {
    "code": "DIRECT_PRODUCTION_CERT",
    "name": "직접생산확인증명서",
    "category": "장기인증",
    "is_long_term_certification": true,
    "renewal_start_days_before_expiry": 60,
    "required_fields": ["company_name", "business_number", "issue_date", "expiry_date"],
    "keywords": ["직접생산확인증명서", "직접생산", "중소기업유통센터"]
  },
  {
    "code": "SME_CONFIRMATION",
    "name": "중소기업확인서",
    "category": "장기인증",
    "is_long_term_certification": true,
    "renewal_start_days_before_expiry": 45,
    "required_fields": ["company_name", "business_number", "issue_date", "expiry_date"],
    "keywords": ["중소기업확인서", "중소기업", "유효기간"]
  },
  {
    "code": "BUSINESS_REGISTRATION_CERT",
    "name": "사업자등록증명",
    "category": "단기증명",
    "is_long_term_certification": false,
    "default_validity_days": 90,
    "required_fields": ["company_name", "business_number", "issue_date"],
    "keywords": ["사업자등록증명", "사업자등록", "홈택스"]
  },
  {
    "code": "TAX_PAYMENT_CERT",
    "name": "납세증명서",
    "category": "단기증명",
    "is_long_term_certification": false,
    "required_fields": ["company_name", "business_number", "issue_date", "expiry_date"],
    "keywords": ["납세증명서", "유효기간", "국세"]
  },
  {
    "code": "LOCAL_TAX_PAYMENT_CERT",
    "name": "지방세완납증명서",
    "category": "단기증명",
    "is_long_term_certification": false,
    "required_fields": ["company_name", "business_number", "issue_date", "expiry_date"],
    "keywords": ["지방세", "완납", "유효기간"]
  },
  {
    "code": "FOUR_MAJOR_INSURANCE_CERT",
    "name": "4대보험 완납증명서",
    "category": "단기증명",
    "is_long_term_certification": false,
    "required_fields": ["company_name", "business_number", "issue_date", "expiry_date"],
    "keywords": ["4대보험", "완납증명서", "국민건강보험"]
  }
]
```

---

## 9. 자동확정 기준

AI 추출 결과가 아래 조건을 모두 만족하면 자동 등록한다.

```text
문서유형 인식됨
회사명 또는 사업자번호가 companies 테이블과 매칭됨
문서유형별 required_fields 충족
날짜 파싱 성공
confidence >= 0.90
```

아래 조건 중 하나라도 해당하면 확인필요로 보낸다.

```text
문서유형 불명확
회사명 불일치
사업자번호 불일치
발급일 없음
필수 만료일 없음
품목 불명확
중복 문서 가능성 있음
confidence < 0.90
날짜가 비정상 범위임
```

---

## 10. 상태 자동 변경 룰

```text
만료일 없음 → 확인필요
오늘 < 만료일 - 30일 → 유효
만료일 - 30일 <= 오늘 < 만료일 → 만료임박
오늘 >= 만료일 → 만료
갱신업무 생성됨 → 갱신진행중
새 문서 등록됨 → 기존 문서 구버전 처리, 새 문서 유효 처리
```

문서별 알림 기준은 `document_types` 또는 `system_rules`에서 수정할 수 있어야 한다.

---

## 11. 새 문서 등록 시 기존 문서 교체 룰

같은 회사, 같은 문서유형, 같은 품목의 새 문서가 들어오면 아래 기준으로 최신본 여부를 판단한다.

```text
새 문서 발급일 > 기존 문서 발급일
또는
새 문서 만료일 > 기존 문서 만료일
```

최신본으로 판단되면 다음 처리를 수행한다.

```text
기존 문서: archived 처리
기존 문서 is_latest = false
새 문서: active 처리
새 문서 is_latest = true
연결된 갱신업무가 있으면 completed 처리
새 만료일 기준 다음 알림 생성
```

시험성적서, 제품인증서 등 2차 확장 문서는 아래 기준까지 추가한다.

```text
같은 회사
+ 같은 문서유형
+ 같은 제품/품목
+ 같은 모델
+ 같은 시험항목
```

---

## 12. 화면 구성

### 12.1 파일 업로드 화면

- PDF/JPG/PNG 드래그앤드롭 업로드
- 업로드 목록 표시
- 처리 상태 표시
- 원본 파일 보기

### 12.2 확인필요 문서 화면

- 원본 파일 미리보기
- AI 추출값 표시
- 담당자 수정 가능
- 확정 / 반려 버튼
- 확인필요 사유 표시

### 12.3 인증·서류 관리대장

- 회사
- 문서명
- 품목
- 발급일
- 만료일
- 남은 일수
- 상태
- 최신 여부
- 원본 보기

### 12.4 만료 예정 화면

- 90일 이내 만료 문서
- 60일 이내 만료 문서
- 30일 이내 만료 문서
- 만료 문서

### 12.5 갱신 업무 화면

- 자동 생성된 갱신업무 목록
- 대상 문서
- 회사
- 만료일
- 현재 상태
- 새 문서 업로드 시 자동 완료 여부

---

## 13. 단계별 고도화 계획

## 13.1 1차: 파일 업로드 기반 만료관리 MVP

목표:

- 담당자가 파일을 업로드하면 문서정보를 추출한다.
- 문서종류, 회사명, 발급일, 만료일을 자동 인식한다.
- 관리대장에 등록한다.
- 만료예정 알림과 갱신업무를 생성한다.

범위:

- 직접생산확인증명서
- 중소기업확인서
- 사업자등록증명
- 납세증명서
- 지방세완납증명서
- 4대보험 완납증명서

기술:

- 로컬 파일 저장
- PDF 텍스트 추출
- Tesseract OCR fallback
- LLM JSON 추출
- PostgreSQL 또는 SQLite
- 간단한 웹 대시보드

완료 기준:

- 파일 업로드 가능
- OCR/텍스트 추출 가능
- LLM JSON 추출 가능
- 자동확정/확인필요 분기 가능
- 확정 문서 관리대장 등록 가능
- 만료일 기준 알림 데이터 생성 가능
- 장기 인증형 갱신업무 자동 생성 가능

## 13.2 2차: 정확도 및 업무연계 고도화

목표:

- 문서 인식 정확도를 높인다.
- 시험성적서, 제품인증서, 품목·모델 기준 관리를 추가한다.
- 실제 인증 갱신업무 체크리스트와 연계한다.

추가 범위:

- 시험성적서
- KC 인증서
- 효율관리기자재 관련 확인서
- 품목·모델·시험항목별 관리
- 갱신업무별 필요서류 체크리스트
- 담당자별 알림

기술:

- Google Document AI 또는 Azure Document Intelligence Provider 추가
- OCR 품질 비교 기능
- 문서유형별 커스텀 추출 프롬프트
- 알림 채널 연동: 이메일, 슬랙, 카카오워크, 텔레그램 중 선택
- 파일 저장소를 S3/NAS/Google Drive 중 하나로 확장

완료 기준:

- OCR Provider 교체 가능
- 문서별 추출 정확도 비교 가능
- 시험성적서의 제품/모델/시험항목 관리 가능
- 갱신업무별 부족서류 자동 표시 가능
- 담당자별 알림 가능

## 13.3 3차: 조달·계약·프로젝트 연계 자동화

목표:

- 인증서류가 실제 조달 프로젝트, MAS 계약, 우수제품 신청, 납품·청구 업무와 연결되도록 한다.
- 단순 만료관리를 넘어 “이 서류가 어떤 업무에 영향을 주는지”를 자동 판단한다.

추가 범위:

- 조달 프로젝트 DB
- 계약 DB
- 품목 DB
- 제출서류 체크리스트 자동 생성
- 업무별 필요서류 자동 매칭
- 만료서류가 영향을 주는 프로젝트 자동 표시
- 새 인증서 등록 시 관련 프로젝트 상태 자동 갱신

기술:

- 나라장터/내부 계약 데이터 연계 준비
- 홈택스/은행/세금계산서 연계는 별도 프로젝트로 분리 가능
- 업무규칙 엔진 고도화
- Audit Log 강화
- 권한 관리

완료 기준:

- 특정 프로젝트에 필요한 서류 목록 자동 생성
- 보유 서류 중 사용 가능한 최신본 자동 매칭
- 부족하거나 만료된 서류 자동 표시
- 갱신 완료 문서가 관련 프로젝트에 자동 반영
- 회사 × 품목 × 인증 × 계약 기준 영향도 확인 가능

---

## 14. Claude Code/Codex 작업 판단

### 추천 결론

이 프로젝트의 1차 설계와 초기 구현은 Claude Code에 맡기는 것을 추천한다.

이유:

- 현재 작업은 단순 코드 수정이 아니라 업무 구조, DB 구조, provider 추상화, 단계별 확장성을 같이 설계해야 한다.
- Claude Code는 코드베이스 이해, 기능 구현, 버그 수정, 개발 작업 자동화에 적합한 터미널 기반 코딩 도구다.
- 설계 의도를 길게 설명하고 파일 구조를 잡는 작업에는 Claude Code가 더 적합하다.
- Codex는 이미 구조가 잡힌 뒤 기능 단위 구현, 리팩토링, 테스트 보강, 버그 수정에 쓰는 것이 좋다.

### 역할 분리

| 단계 | 추천 도구 | 이유 |
|---|---|---|
| 1차 아키텍처 설계 | Claude Code | 긴 요구사항 정리와 구조 설계에 유리 |
| DB schema 작성 | Claude Code | 전체 도메인 모델링 필요 |
| End-to-end MVP 생성 | Claude Code | 여러 파일 생성과 구조화 작업에 적합 |
| 특정 기능 구현 | Codex | 범위가 명확한 코드 작업에 적합 |
| 테스트 코드 추가 | Codex | 구체적인 테스트 보강에 적합 |
| 버그 수정 | Codex | 짧은 수정 작업에 적합 |
| 리팩토링 | Claude Code 또는 Codex | 규모에 따라 선택 |

### 운영 방식 추천

```text
1. Claude Code로 전체 프로젝트 골격 생성
2. GitHub에 초기 커밋
3. 기능 단위 이슈 생성
4. Codex로 작은 이슈 단위 구현 또는 테스트 보강
5. Claude Code로 전체 흐름 점검 및 리팩토링
```

---

## 15. Claude Code용 최종 프롬프트

```text
너는 중소기업 인증서·서류 만료관리 자동화 시스템을 설계하고 구현하는 시니어 풀스택 개발자다.

목표:
담당자가 PDF/이미지 파일을 업로드하면 시스템이 문서 종류, 회사명, 사업자번호, 발급일, 만료일, 인증번호, 품목 등을 자동 추출하고, 관리 DB에 등록하며, 만료 예정 알림과 갱신 업무를 자동 생성하는 MVP를 만든다.

중요한 방향:
- 필드, 문서유형, 회사명 매칭룰, 만료일 계산룰은 하드코딩하지 말고 설정 파일 또는 관리 DB에서 수정 가능하게 만든다.
- 처음부터 완전 자동확정하지 말고, AI 신뢰도가 낮거나 회사명/날짜/문서종류가 애매하면 “확인필요” 상태로 보낸다.
- 담당자는 상태를 직접 입력하는 사람이 아니라, 파일을 업로드하고 AI가 추출한 값을 확인/수정/확정하는 역할이다.
- 이 시스템은 Notion 같은 수기 관리판이 아니라, “파일 업로드 → 문서 인식 → 구조화 추출 → 검증 → 만료관리 → 갱신업무 생성” 흐름을 자동화하는 것이 목적이다.
- 고도화는 바로 진행하지 않는다. 1차 MVP를 먼저 만들고, 2차·3차 확장이 가능하도록 구조만 열어둔다.

1차 MVP 범위:
1. 직접생산확인증명서
2. 중소기업확인서
3. 사업자등록증명
4. 납세증명서
5. 지방세완납증명서
6. 4대보험 완납증명서

2차 확장 예정:
- 시험성적서
- KC 인증서
- 효율관리기자재 관련 확인서
- 제품/모델/시험항목 기준 관리
- 담당자별 알림
- Google Document AI 또는 Azure Document Intelligence Provider 추가

3차 확장 예정:
- 조달 프로젝트 DB 연계
- 계약 DB 연계
- 품목 DB 연계
- 프로젝트별 필요서류 자동 매칭
- 만료서류가 영향을 주는 프로젝트 자동 표시

기술 스택:
- Backend: Node.js + TypeScript 또는 Python FastAPI 중 적합한 방식을 제안하고 선택하라.
- DB: PostgreSQL 권장. MVP에서는 SQLite도 가능하나, 구조는 PostgreSQL 이전이 가능해야 한다.
- 파일 저장: 로컬 storage 폴더부터 시작하되, 추후 S3/NAS/Google Drive로 교체 가능하게 StorageProvider 인터페이스를 둔다.
- OCR 엔진:
  - 1차 MVP: PDF 텍스트 레이어 추출 + Tesseract OCR fallback
  - 2차 확장: Google Document AI, Azure Document Intelligence Provider 추가 가능하게 설계
- LLM 추출:
  - OCR로 얻은 텍스트를 LLM에 보내 정해진 JSON schema로 구조화한다.
  - LLM provider도 교체 가능하게 LLMProvider interface로 설계한다.
- Frontend:
  - 간단한 웹 대시보드
  - 화면: 업로드함 / 확인필요 문서 / 인증·서류 관리대장 / 만료예정 / 갱신업무

시스템 모듈:
1. File Upload Module
   - PDF, JPG, PNG 파일 업로드
   - 원본 파일 저장
   - document_files 테이블에 파일 메타데이터 등록
   - 처리 상태: uploaded / processing / extracted / needs_review / confirmed / error

2. OCR Module
   - PDF에 텍스트 레이어가 있으면 먼저 텍스트 추출
   - 텍스트가 부족하면 OCR 수행
   - OCR 결과 원문 저장
   - page별 text도 저장 가능하게 설계

3. Document Classification Module
   - 문서가 어떤 종류인지 분류
   - 문서유형 목록은 설정값으로 관리

4. LLM Extraction Module
   - OCR 텍스트를 기반으로 아래 JSON schema로 추출

JSON schema:
{
  "document_type": string,
  "document_type_code": string,
  "company_name": string | null,
  "business_number": string | null,
  "issue_date": string | null,
  "expiry_date": string | null,
  "certificate_number": string | null,
  "issuer": string | null,
  "product_item": string | null,
  "detected_keywords": string[],
  "confidence": number,
  "needs_review_reasons": string[]
}

5. Rule Engine
   - 회사명 매칭
   - 사업자번호 매칭
   - 문서유형별 필수 필드 검증
   - 날짜 형식 검증
   - 만료일 계산
   - 최신본 여부 판단
   - 중복 문서 여부 판단
   - 자동확정 가능 여부 판단

6. Certification Document Registry
   - 확정된 문서를 인증·서류 관리대장에 등록
   - 같은 회사 + 같은 문서종류 + 같은 품목 기준으로 최신본 판정
   - 새 문서가 기존 문서보다 최신이면 기존 문서는 archived 처리
   - 새 문서는 active 처리

7. Expiry Alert Module
   - 장기 인증형 문서: 만료 90일, 60일, 30일, 14일, 당일 알림 생성
   - 단기 제출서류형 문서: 발급일 또는 유효기간 기준으로 최신본 판단

8. Renewal Task Module
   - 장기 인증형 문서는 갱신 시작일에 갱신업무를 자동 생성한다.
   - 갱신업무 생성 기준은 문서유형별 설정값으로 관리한다.
   - 새 증명서가 업로드되어 기존 문서보다 최신으로 확인되면 연결된 갱신업무를 자동 완료 처리한다.

데이터베이스 테이블:
1. companies
2. document_types
3. document_files
4. certification_documents
5. document_review_queue
6. expiry_alerts
7. renewal_tasks
8. system_rules

각 테이블은 설계서 기준으로 작성하되, 변경 가능성과 확장성을 고려해 migration 파일로 관리한다.

자동확정 기준:
- document_type 인식됨
- company_name 또는 business_number가 companies 테이블과 매칭됨
- document_type별 required_fields 충족
- 날짜 파싱 성공
- confidence >= 0.90
위 조건을 만족하면 자동 등록한다.
하나라도 부족하면 document_review_queue로 보낸다.

회사명 매칭 룰:
- companies.aliases에 등록된 별칭을 기준으로 매칭한다.
- business_number가 있으면 회사명보다 사업자번호를 우선한다.
- 회사명만 있고 유사도가 낮으면 needs_review 처리한다.

문서유형 설정:
- document_types 또는 config JSON으로 관리한다.
- 직접생산확인증명서, 중소기업확인서, 사업자등록증명, 납세증명서, 지방세완납증명서, 4대보험 완납증명서의 기본 설정을 seed 데이터로 작성한다.

UI 화면:
1. 파일 업로드 화면
2. 확인필요 문서 화면
3. 인증·서류 관리대장
4. 만료 예정 화면
5. 갱신 업무 화면

개발 원칙:
- 설정값과 룰은 코드에 박지 말고 DB 또는 config JSON으로 분리한다.
- OCRProvider, LLMProvider, StorageProvider는 interface로 분리한다.
- 모든 AI 추출 결과는 원문 JSON과 confidence를 저장한다.
- 자동 처리 결과는 audit log에 남긴다.
- 담당자가 수정한 값은 corrected_json으로 보존한다.
- AI가 틀릴 수 있으므로 확정 전 검토 흐름을 반드시 둔다.
- 처음에는 로그인/권한을 복잡하게 만들지 말고 admin 사용자 기준으로 MVP를 만든다.
- 실제 공공기관 사이트 자동 로그인이나 무단 크롤링은 구현하지 않는다.
- 지금 목표는 파일 업로드 기반 문서 인식과 만료관리 자동화다.

먼저 할 일:
1. 전체 아키텍처 제안
2. 기술 스택 선택 근거 제시
3. DB schema 작성
4. OCR/LLM/Storage provider interface 설계
5. 문서유형 seed 설정 작성
6. 파일 업로드 → OCR → LLM 추출 → 검증 → 등록까지 end-to-end MVP 구현
7. mock OCR text 기반 테스트 코드 작성
8. README에 실행 방법, 환경변수, 확장 방법 작성

작업 방식:
- 먼저 구현 계획을 짧게 제시하라.
- 그다음 파일 구조를 제안하라.
- 이후 실제 코드를 작성하라.
- 임의로 2차·3차 기능까지 구현하지 마라.
- 2차·3차는 확장 가능한 구조와 TODO 문서까지만 남겨라.
```

---

## 16. Codex용 세부 작업 프롬프트 예시

Claude Code가 전체 골격을 만든 뒤, Codex에는 아래처럼 작은 단위로 작업시키는 것이 좋다.

### 16.1 OCR Provider 추가 프롬프트

```text
현재 프로젝트의 OCRProvider 인터페이스를 기준으로 TesseractProvider를 구현해줘.
요구사항:
- PDF 텍스트 추출 결과가 비어 있거나 300자 미만이면 Tesseract OCR을 실행한다.
- OCR 결과와 에러 로그를 document_files에 저장한다.
- 한국어+영어 인식을 기본으로 한다.
- 단위 테스트를 추가한다.
- 기존 인터페이스는 깨지지 않게 한다.
```

### 16.2 Rule Engine 테스트 추가 프롬프트

```text
Rule Engine의 자동확정/확인필요 분기 테스트를 추가해줘.
테스트 케이스:
1. confidence 0.95, 회사명 매칭, 필수필드 충족 → 자동확정
2. confidence 0.80 → 확인필요
3. 사업자번호 불일치 → 확인필요
4. 발급일 누락 → 확인필요
5. 만료일이 과거 → 만료 상태 처리
기존 코드 구조를 유지하고 테스트만 보강해줘.
```

### 16.3 갱신업무 자동생성 프롬프트

```text
장기 인증형 문서의 갱신업무 자동생성 기능을 구현해줘.
조건:
- document_types.is_long_term_certification = true
- expiry_date - renewal_start_days_before_expiry <= today
- 이미 열린 renewal_task가 없을 것
동작:
- renewal_tasks에 pending 상태 업무 생성
- title은 “{회사명} {문서명} 갱신” 형식
- 중복 생성 방지 테스트 추가
```

