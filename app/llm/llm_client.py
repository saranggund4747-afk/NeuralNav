import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from openai import APIStatusError, AsyncOpenAI, OpenAI

from app.config import LLM_CONCURRENCY, OPENAI_API_KEY, OPENAI_MODEL


def sanitize_chat_history(history: list[dict[str, str]] | None) -> list[dict[str, str]]:
    """Keep only user/assistant turns with non-empty content; cap at the last 4."""
    if not history:
        return []
    out: list[dict[str, str]] = []
    for m in history:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        content = m.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str):
            continue
        text = content.strip()
        if not text:
            continue
        out.append({"role": role, "content": text})
    return out[-4:]


def build_openai_messages(
    system_prompt: str,
    history: list[dict[str, str]] | None,
    user_message: str,
) -> list[dict[str, str]]:
    """System first, then optional history, then the current user message (retrieval + question)."""
    mid = sanitize_chat_history(history)
    return [
        {"role": "system", "content": system_prompt},
        *mid,
        {"role": "user", "content": user_message},
    ]


def _client() -> OpenAI:
    if not OPENAI_API_KEY:
        raise ValueError("Set OPENAI_API_KEY in the environment for LLM features.")
    return OpenAI(api_key=OPENAI_API_KEY)


@asynccontextmanager
async def async_openai_client() -> AsyncIterator[AsyncOpenAI]:
    """One AsyncOpenAI per asyncio.run(); close before the loop exits (avoids httpx aclose vs closed loop)."""
    if not OPENAI_API_KEY:
        raise ValueError("Set OPENAI_API_KEY in the environment for LLM features.")
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)
    try:
        yield client
    finally:
        await client.close()


def chat_completion(
    system_prompt: str,
    user_message: str,
    *,
    temperature: float = 0.2,
    model: str | None = None,
    history: list[dict[str, str]] | None = None,
) -> str:
    response = _client().chat.completions.create(
        model=model or OPENAI_MODEL,
        messages=build_openai_messages(system_prompt, history, user_message),
        temperature=temperature,
    )
    return (response.choices[0].message.content or "").strip()


@asynccontextmanager
async def _sem_acquire(sem: asyncio.Semaphore | None):
    if sem is None:
        yield
        return
    async with sem:
        yield


async def async_chat_completion(
    client: AsyncOpenAI,
    system_prompt: str,
    user_message: str,
    *,
    temperature: float = 0.2,
    model: str | None = None,
    history: list[dict[str, str]] | None = None,
    semaphore: asyncio.Semaphore | None = None,
) -> str:
    m = model or OPENAI_MODEL
    last_err: Exception | None = None
    for attempt in range(6):
        try:
            async with _sem_acquire(semaphore):
                response = await client.chat.completions.create(
                    model=m,
                    messages=build_openai_messages(system_prompt, history, user_message),
                    temperature=temperature,
                )
            return (response.choices[0].message.content or "").strip()
        except APIStatusError as e:
            last_err = e
            if e.status_code == 429 and attempt < 5:
                await asyncio.sleep(min(2 ** attempt, 30))
                continue
            raise
        except Exception as e:
            last_err = e
            if attempt < 5:
                await asyncio.sleep(min(2 ** attempt, 10))
                continue
            raise
    assert last_err is not None
    raise last_err


async def async_chat_completion_stream(
    client: AsyncOpenAI,
    system_prompt: str,
    user_message: str,
    *,
    temperature: float = 0.2,
    model: str | None = None,
    history: list[dict[str, str]] | None = None,
    semaphore: asyncio.Semaphore | None = None,
) -> AsyncGenerator[str, None]:
    """Yield text deltas from an OpenAI chat completion stream."""
    m = model or OPENAI_MODEL
    last_err: Exception | None = None
    for attempt in range(6):
        try:
            async with _sem_acquire(semaphore):
                stream = await client.chat.completions.create(
                    model=m,
                    messages=build_openai_messages(system_prompt, history, user_message),
                    temperature=temperature,
                    stream=True,
                )
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
            return
        except APIStatusError as e:
            last_err = e
            if e.status_code == 429 and attempt < 5:
                await asyncio.sleep(min(2**attempt, 30))
                continue
            raise
        except Exception as e:
            last_err = e
            if attempt < 5:
                await asyncio.sleep(min(2**attempt, 10))
                continue
            raise
    assert last_err is not None
    raise last_err


def default_llm_semaphore() -> asyncio.Semaphore:
    return asyncio.Semaphore(LLM_CONCURRENCY)
