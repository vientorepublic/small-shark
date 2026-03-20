from __future__ import annotations

import asyncio

import discord
from discord.ext import commands

from bot_service import BotService, load_settings, split_for_discord

settings, ollama = load_settings()
bot_service = BotService(
    ollama=ollama,
    session_timeout_seconds=settings.session_timeout_seconds,
    session_max_turns=settings.session_max_turns,
    session_trim_turns=settings.session_trim_turns,
)

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(
    command_prefix=settings.bot_prefix,
    intents=intents,
    help_command=None,
)


async def reply_with_ollama(
    message: discord.Message,
    prompt: str,
    session_key: tuple[int, int] | None = None,
) -> str | None:
    async with message.channel.typing():
        try:
            answer = await bot_service.ask(prompt, session_key=session_key)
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
    print(f"Ollama Server: {settings.ollama_base_url} | model={settings.ollama_model}")


@bot.command(name="ping")
async def ping(ctx: commands.Context) -> None:
    await ctx.reply("pong")


@bot.command(name="ask")
async def ask(ctx: commands.Context, *, prompt: str) -> None:
    await reply_with_ollama(ctx.message, prompt)


@bot.command(name="reset", aliases=["end"])
async def reset_session(ctx: commands.Context) -> None:
    session_key = (ctx.channel.id, ctx.author.id)
    if bot_service.clear_session(session_key):
        await ctx.reply("대화가 종료되었어요.")
        return

    await ctx.reply("진행 중인 대화가 없어요. 저를 태그해서 대화를 시작하세요! `(예: @작은상어 안녕)`")


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot:
        return

    if message.content.startswith(settings.bot_prefix):
        await bot.process_commands(message)
        return

    if not bot.user:
        await bot.process_commands(message)
        return

    session_key = (message.channel.id, message.author.id)

    if bot.user in message.mentions:
        mention_formats = (f"<@{bot.user.id}>", f"<@!{bot.user.id}>")
        prompt = message.content
        for mention in mention_formats:
            prompt = prompt.replace(mention, "")
        prompt = prompt.strip()

        if prompt:
            answer = await reply_with_ollama(message, prompt, session_key=session_key)
            if answer is None:
                return
            return

    if bot_service.has_active_session(session_key):
        prompt = message.content.strip()
        if prompt:
            answer = await reply_with_ollama(message, prompt, session_key=session_key)
            if answer is None:
                return
            return

    await bot.process_commands(message)


@bot.command(name="help")
async def help_command(ctx: commands.Context) -> None:
    text = (
        "Commands:\n"
        f"{settings.bot_prefix}ping - health check\n"
        f"{settings.bot_prefix}ask <question> - send prompt to local Ollama\n"
        f"{settings.bot_prefix}reset ({settings.bot_prefix}end) - clear your active session\n"
        "@bot <question> - start context session\n"
        f"Session timeout: {int(settings.session_timeout_seconds)}s"
    )
    await ctx.reply(text)


def main() -> None:
    if not settings.discord_token:
        raise RuntimeError("DISCORD_TOKEN is not set. Configure your .env first.")
    bot.run(settings.discord_token)
