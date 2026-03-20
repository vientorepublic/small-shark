# 작은상어 🦈

`discord.py` + 로컬 `Ollama` REST API 기반 Discord 챗봇

> 기본 시스템 프롬프트 기준 **작은상어**는 의인화된 상어 캐릭터입니다.
> 지능이 낮고 순진한 매력을 가진 수컷 상어로, 상어 이모지(🦈🫧🌊)와 변형 말투를 즐겨 씁니다.
> `OLLAMA_SYSTEM_PROMPT` 환경변수로 프롬프트를 교체하면 다른 캐릭터로 바꿀 수 있습니다.

## 프로젝트 구조

```
src/
  main.py           # 진입점
  discord_adapter.py # discord.py 이벤트 및 명령어 어댑터
  bot_service.py    # 세션 관리 및 Ollama 연동 로직
  ollama_client.py  # Ollama REST API 클라이언트
.env.example        # 환경변수 샘플
requirements.txt
```

## 기본 모델: EXAONE 3.5

기본값으로 LG AI Research의 **[EXAONE 3.5](https://github.com/LG-AI-EXAONE/EXAONE-3.5)** 모델을 사용합니다.

- **모델**: `exaone3.5:2.4b` (Ollama 레지스트리 기준)
- **특징**: 한국어·영어 이중 언어에 최적화된 instruction-tuned 모델로, 한국어 대화 품질이 우수합니다.
- **요구 사양**: 2.4B 파라미터 기준 약 2~3GB VRAM (CPU 추론도 가능)

```bash
ollama pull exaone3.5:2.4b
```

`OLLAMA_MODEL` 환경변수를 변경하면 다른 Ollama 모델로 교체할 수 있습니다.

## 시작하기

### 사전 준비

- Python 3.11+
- 로컬에서 실행 중인 [Ollama](https://ollama.com) 서버
- 사용할 모델 pull (`ollama pull exaone3.5:2.4b` 등)
- Discord 봇 토큰 ([Discord Developer Portal](https://discord.com/developers/applications))

### 설치 및 실행

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # DISCORD_TOKEN 등 값 입력
python src/main.py
```

### Discord 봇 설정

Developer Portal에서 다음 항목을 활성화해야 합니다.

- **Message Content Intent** (Privileged Gateway Intents)
- 서버에 봇 초대 시 **Send Messages** 권한 부여

## 환경변수

| 변수                   | 기본값                   | 설명                                          |
| ---------------------- | ------------------------ | --------------------------------------------- |
| `DISCORD_TOKEN`        | (필수)                   | Discord 봇 토큰                               |
| `OLLAMA_BASE_URL`      | `http://127.0.0.1:11434` | Ollama 서버 주소                              |
| `OLLAMA_MODEL`         | `exaone3.5:2.4b`         | 사용할 모델 이름                              |
| `OLLAMA_SYSTEM_PROMPT` | 작은상어 기본 프롬프트   | 봇 전체에 적용되는 시스템 프롬프트            |
| `BOT_PREFIX`           | `!`                      | 명령어 접두사                                 |
| `OLLAMA_TIMEOUT`       | `120`                    | Ollama 요청 타임아웃 (초)                     |
| `SESSION_TIMEOUT`      | `180`                    | 멘션 세션 유지 시간 (초)                      |
| `SESSION_TRIM_TURNS`   | `8`                      | 슬라이딩 윈도우 시작 기준 턴 수 (소프트 한계) |
| `SESSION_MAX_TURNS`    | `10`                     | 컨텍스트 히스토리 최대 턴 수 (하드 캡)        |

## 명령어

| 명령어                | 설명                               |
| --------------------- | ---------------------------------- |
| `!ping`               | 봇 상태 확인                       |
| `!ask <질문>`         | 히스토리 없이 단발성 질문          |
| `@봇 <질문>`          | 멘션으로 대화 세션 시작            |
| (세션 중 일반 메시지) | 멘션 없이 대화 이어 가기           |
| `!reset` / `!end`     | 현재 채널의 내 대화 세션 즉시 종료 |
| `!help`               | 명령어 목록 출력                   |

## 세션 동작 방식

1. `@봇 <질문>` 으로 세션 시작 → 대화 히스토리 생성
2. 이후 같은 채널에서 일반 메시지를 보내면 멘션 없이도 이전 맥락 유지
3. 마지막 대화 기준으로 `SESSION_TIMEOUT`초 경과 시 세션 자동 만료
4. 히스토리가 `SESSION_TRIM_TURNS`를 넘으면 새 턴마다 가장 오래된 1쌍씩 삭제 (슬라이딩 윈도우)
5. `!reset` 또는 `!end` 로 즉시 종료 가능

## 라이선스

MIT
