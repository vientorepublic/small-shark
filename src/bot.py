import os
import asyncio
from typing import List
import time

import discord
from dotenv import load_dotenv
from discord.ext import commands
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

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "exaone3.5:2.4b")
SYSTEM_PROMPT = os.getenv("OLLAMA_SYSTEM_PROMPT", DEFAULT_SYSTEM_PROMPT)
BOT_PREFIX = os.getenv("BOT_PREFIX", "!")
REQUEST_TIMEOUT_SECONDS = float(os.getenv("OLLAMA_TIMEOUT", "120"))
SESSION_TIMEOUT_SECONDS = float(os.getenv("SESSION_TIMEOUT", "180"))
SESSION_MAX_TURNS = int(os.getenv("SESSION_MAX_TURNS", "10"))  # hard cap (safety net)
SESSION_TRIM_TURNS = int(os.getenv("SESSION_TRIM_TURNS", "8"))  # gradual slide starts here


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
                for i in range(0, len(line), max_len):
                    chunks.append(line[i : i + max_len])
                current = []
                current_len = 0
            else:
                current = [line]
                current_len = len(line)

    if current:
        chunks.append("".join(current))

    return chunks


intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix=BOT_PREFIX, intents=intents, help_command=None)
ollama = OllamaClient(
    base_url=OLLAMA_BASE_URL,
    model=OLLAMA_MODEL,
    timeout_seconds=REQUEST_TIMEOUT_SECONDS,
    system_prompt=SYSTEM_PROMPT,
)

# In-memory chat sessions with expiration. Keyed by (channel_id, user_id).
chat_sessions: dict[tuple[int, int], dict] = {}


def prune_history(history: List[dict], max_turns: int, trim_start: int) -> List[dict]:
    """Slide the context window one pair at a time once trim_start is reached.

    - trim_start: soft limit — oldest pair is dropped per new turn (sliding window).
    - max_turns: hard cap — bulk-trims only when limit is somehow exceeded.
    """
    max_messages = max_turns * 2
    trim_messages = trim_start * 2

    # Hard cap: safety net for out-of-band growth
    if len(history) > max_messages:
        return history[-max_messages:]

    # Gradual: once past trim_start, drop the oldest turn pair (user + assistant)
    if len(history) > trim_messages:
        return history[2:]

    return history


async def reply_with_ollama(
    message: discord.Message,
    prompt: str,
    history: List[dict] | None = None,
) -> str | None:
    async with message.channel.typing():
        try:
            answer = await ollama.chat(prompt, history=history)
        except Exception as exc:
            await message.reply(f"Error: {exc}", mention_author=False)
            return None

    for chunk in split_for_discord(answer):
        await message.reply(chunk, mention_author=False)
        await asyncio.sleep(0)

    return answer


@bot.event
async def on_ready() -> None:
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print(f"Ollama Server: {OLLAMA_BASE_URL} | model={OLLAMA_MODEL}")


@bot.command(name="ping")
async def ping(ctx: commands.Context) -> None:
    await ctx.reply("pong")


@bot.command(name="ask")
async def ask(ctx: commands.Context, *, prompt: str) -> None:
    answer = await reply_with_ollama(ctx.message, prompt)
    if answer is None:
        return


@bot.command(name="reset", aliases=["end"])
async def reset_session(ctx: commands.Context) -> None:
    session_key = (ctx.channel.id, ctx.author.id)
    if session_key in chat_sessions:
        del chat_sessions[session_key]
        await ctx.reply("대화가 종료되었어요.")
        return

    await ctx.reply("진행 중인 대화가 없어요. 저를 태그해서 대화를 시작하세요! `(예: @작은상어 안녕)`")


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot:
        return

    if message.content.startswith(BOT_PREFIX):
        await bot.process_commands(message)
        return

    if not bot.user:
        await bot.process_commands(message)
        return

    session_key = (message.channel.id, message.author.id)
    now = time.monotonic()
    session = chat_sessions.get(session_key)
    is_session_active = bool(session and session.get("expires_at", 0.0) > now)

    if session and not is_session_active:
        del chat_sessions[session_key]
        session = None

    if bot.user in message.mentions:
        mention_formats = (f"<@{bot.user.id}>", f"<@!{bot.user.id}>")
        prompt = message.content
        for mention in mention_formats:
            prompt = prompt.replace(mention, "")
        prompt = prompt.strip()

        if prompt:
            history = session.get("history", []) if session else []
            answer = await reply_with_ollama(message, prompt, history=history)
            if answer is None:
                return

            updated_history = history + [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": answer},
            ]
            chat_sessions[session_key] = {
                "history": prune_history(updated_history, SESSION_MAX_TURNS, SESSION_TRIM_TURNS),
                "expires_at": now + SESSION_TIMEOUT_SECONDS,
            }
            return

    if is_session_active:
        prompt = message.content.strip()
        if prompt:
            history = session.get("history", []) if session else []
            answer = await reply_with_ollama(message, prompt, history=history)
            if answer is None:
                return

            updated_history = history + [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": answer},
            ]
            chat_sessions[session_key] = {
                "history": prune_history(updated_history, SESSION_MAX_TURNS, SESSION_TRIM_TURNS),
                "expires_at": now + SESSION_TIMEOUT_SECONDS,
            }
            return

    await bot.process_commands(message)


@bot.command(name="help")
async def help_command(ctx: commands.Context) -> None:
    text = (
        "Commands:\n"
        f"{BOT_PREFIX}ping - health check\n"
        f"{BOT_PREFIX}ask <question> - send prompt to local Ollama\n"
        f"{BOT_PREFIX}reset ({BOT_PREFIX}end) - clear your active session\n"
        "@bot <question> - start context session\n"
        f"Session timeout: {int(SESSION_TIMEOUT_SECONDS)}s"
    )
    await ctx.reply(text)


def main() -> None:
    if not DISCORD_TOKEN:
        raise RuntimeError("DISCORD_TOKEN is not set. Configure your .env first.")
    bot.run(DISCORD_TOKEN)


if __name__ == "__main__":
    main()
