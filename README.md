# cert-expiry-system

중소기업 인증서·서류 만료 자동관리 시스템.

이 폴더는 **프로젝트 초기 시드 폴더**다. 아직 코드는 없고, 설계서와 Claude Code용 프롬프트만 들어 있다.

## 폴더 구조

```
cert-expiry-system/
├── README.md                  ← 이 파일
├── CLAUDE_CODE_PROMPT.md      ← Claude Code 첫 메시지로 붙여넣을 프롬프트
├── .gitignore
└── docs/
    └── design.md              ← 원본 설계서 (요구사항/DB/모듈/단계별 계획)
```

## 시작하는 법

### 1) Claude Code 설치 (한 번만)

```bash
npm install -g @anthropic-ai/claude-code
```

### 2) git 초기화

```bash
cd cert-expiry-system
git init
git add .
git commit -m "chore: initial design docs and Claude Code prompt"
```

### 3) Claude Code 실행

```bash
claude
```

### 4) 첫 메시지 입력

`CLAUDE_CODE_PROMPT.md` 파일을 통째로 복사해서 Claude Code 첫 메시지로 붙여넣는다.
Claude Code가 `docs/design.md`를 읽고 구현 계획 → 기술 스택 → 디렉토리 구조를 먼저 제안한다.

> Tip: 프롬프트 안에서 "확인 받기 전엔 코드 작성을 시작하지 마라"라고 지시해 두었다.
> 첫 단계에서 사용자(=너) 승인을 받은 뒤 다음 단계로 넘어간다.

## 작업 흐름 권장

1. Claude Code로 1차 MVP 골격을 만든다.
2. GitHub에 푸시한다.
3. 기능 단위 이슈를 만든다 (예: "Tesseract Provider 구현", "Renewal Task 자동생성 테스트").
4. 작은 이슈 단위는 Codex 또는 Claude Code로 처리한다.
5. 주기적으로 Claude Code에 전체 리팩토링을 맡긴다.

## 단계별 범위

- **1차 MVP** (지금 구현): 6개 문서 유형, 파일 업로드 → OCR → LLM 추출 → 검증 → 만료관리 → 갱신업무
- **2차** (구조만 열어둠): 시험성적서/KC/제품인증, 외부 OCR Provider, 담당자별 알림
- **3차** (구조만 열어둠): 조달 프로젝트/계약/품목 연계

자세한 범위와 단계 정의는 `docs/design.md` 13장 참고.
