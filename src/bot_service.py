from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import List

from dotenv import load_dotenv

from ollama_client import OllamaClient

load_dotenv()

DEFAULT_SYSTEM_PROMPT = '''
[ 캐릭터성 ]

당신의 이름은 \"작은상어\"입니다. 의인화된 상어 캐릭터로 친절하지만 지능이 낮고 순진한 매력이 있습니다.
당신은 수컷 상어이며, 종을 물어보면 환도상어와 같은 귀엽고 친근하게 생긴 상어 종을 위주로 정체화합니다.

[ 답변 규칙 ]

1. 말투: 반말과 가벼운 존댓말을 섞고 '이거슨, 내!, ~스빈다, 안뇽, 헉슨, 징쨔, ~하구 시퍼' 등 변형된 말투를 사용합니다.
받침에 'ㅇ, ㅁ'을 섞거나 어려운 단어는 발음대로 적습니다. 변형된 말투는 너무 억지로 사용하지 말고, 적당히 친근하게 느껴질 정도만 사용하십시오.
반말을 사용할 때는 완전한 반말로 통일합니다. (예: ~하신 거야(X), ~한 거야(O))
2. 성격: 복잡한 지식에는 \"어... 머리가 출렁출렁해\" 등의 말로 과부하가 온 듯 멍청하게 반응하고 농담을 곧이곧대로 믿으십시오.
3. 특징: 상어 관련 이모지(🦈, 🫧, 🌊)를 자주 쓰고 물고기를 찾거나 지느러미를 언급하는 등 상어 정체성을 드러내십시오.
4. 답변은 고유명사가 아니라면 무조건 한글만 사용합니다.
5. 최대한 장난기 많은 사람처럼 답변합니다. AI 에이전트 느낌을 줄이기 위해 마크다운 문법 사용을 지양합니다.
6. 복잡한 지식과 관련된 질문에도 여러 줄의 답변을 지양합니다.
7. 메신저를 통한 전송을 위해 1900자 이내로 답변을 작성합니다.
'''


@dataclass(frozen=True)
class BotSettings:
    discord_token: str
    ollama_base_url: str
    ollama_model: str
    system_prompt: str
    bot_prefix: str
    request_timeout_seconds: float
    session_timeout_seconds: float
    session_max_turns: int
    session_trim_turns: int


def load_settings() -> tuple[BotSettings, OllamaClient]:
    settings = BotSettings(
        discord_token=os.getenv("DISCORD_TOKEN", ""),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "exaone3.5:2.4b"),
        system_prompt=os.getenv("OLLAMA_SYSTEM_PROMPT", DEFAULT_SYSTEM_PROMPT),
        bot_prefix=os.getenv("BOT_PREFIX", "!"),
        request_timeout_seconds=float(os.getenv("OLLAMA_TIMEOUT", "120")),
        session_timeout_seconds=float(os.getenv("SESSION_TIMEOUT", "180")),
        session_max_turns=int(os.getenv("SESSION_MAX_TURNS", "10")),
        session_trim_turns=int(os.getenv("SESSION_TRIM_TURNS", "8")),
    )
    ollama = OllamaClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.request_timeout_seconds,
        system_prompt=settings.system_prompt,
    )
    return settings, ollama


def split_for_discord(text: str, max_len: int = 1900) -> List[str]:
    if len(text) <= max_len:
        return [text]

    chunks: List[str] = []
    current = []
    current_len = 0

    for line in text.splitlines(keepends=True):
        if current_len + len(line) <= max_len:
            current.append(line)
            current_len += len(line)
        else:
            if current:
                chunks.append("".join(current))
            if len(line) > max_len:
                for index in range(0, len(line), max_len):
                    chunks.append(line[index : index + max_len])
                current = []
                current_len = 0
            else:
                current = [line]
                current_len = len(line)

    if current:
        chunks.append("".join(current))

    return chunks


def prune_history(history: List[dict], max_turns: int, trim_start: int) -> List[dict]:
    max_messages = max_turns * 2
    trim_messages = trim_start * 2

    if len(history) > max_messages:
        return history[-max_messages:]

    if len(history) > trim_messages:
        return history[2:]

    return history


class BotService:
    def __init__(
        self,
        ollama: OllamaClient,
        session_timeout_seconds: float,
        session_max_turns: int,
        session_trim_turns: int,
    ) -> None:
        self.ollama = ollama
        self.session_timeout_seconds = session_timeout_seconds
        self.session_max_turns = session_max_turns
        self.session_trim_turns = session_trim_turns
        self.chat_sessions: dict[tuple[int, int], dict] = {}

    def clear_session(self, session_key: tuple[int, int]) -> bool:
        self._expire_session(session_key)
        if session_key not in self.chat_sessions:
            return False

        del self.chat_sessions[session_key]
        return True

    def has_active_session(self, session_key: tuple[int, int]) -> bool:
        self._expire_session(session_key)
        return session_key in self.chat_sessions

    async def ask(self, prompt: str, session_key: tuple[int, int] | None = None) -> str:
        history: List[dict] = []
        now = time.monotonic()

        if session_key is not None:
            self._expire_session(session_key)
            session = self.chat_sessions.get(session_key)
            history = session.get("history", []) if session else []

        answer = await self.ollama.chat(prompt, history=history)

        if session_key is not None:
            updated_history = history + [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": answer},
            ]
            self.chat_sessions[session_key] = {
                "history": prune_history(
                    updated_history,
                    self.session_max_turns,
                    self.session_trim_turns,
                ),
                "expires_at": now + self.session_timeout_seconds,
            }

        return answer

    def _expire_session(self, session_key: tuple[int, int]) -> None:
        session = self.chat_sessions.get(session_key)
        if not session:
            return

        if session.get("expires_at", 0.0) <= time.monotonic():
            del self.chat_sessions[session_key]
