"""Text Embeddings Inference (TEI) 客户端，对接虚拟机 Docker embedding 服务。"""

from __future__ import annotations

import asyncio

import httpx
from langchain_core.embeddings import Embeddings

_DEFAULT_RETRIES = 3
_RETRY_BACKOFF_SEC = 1.0


class TEIEmbeddings(Embeddings):
    """调用 TEI `/embed` 接口，与 day06 虚拟机 embedding 容器兼容。"""

    def __init__(
        self,
        base_url: str,
        timeout: float = 180.0,
        max_retries: int = _DEFAULT_RETRIES,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries

    def _normalize(self, texts: list[str]) -> list[str]:
        return [text.replace("\n", " ") for text in texts]

    def _should_retry(self, exc: Exception) -> bool:
        if isinstance(exc, httpx.HTTPStatusError):
            return exc.response.status_code >= 500
        return isinstance(
            exc,
            (
                httpx.ConnectError,
                httpx.ReadTimeout,
                httpx.WriteTimeout,
                httpx.ConnectTimeout,
                httpx.RemoteProtocolError,
            ),
        )

    async def _post_embed(self, texts: list[str]) -> list[list[float]]:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        f"{self.base_url}/embed",
                        json={"inputs": texts},
                    )
                    response.raise_for_status()
                    return response.json()
            except Exception as exc:
                last_exc = exc
                if attempt + 1 >= self.max_retries or not self._should_retry(exc):
                    raise
                await asyncio.sleep(_RETRY_BACKOFF_SEC * (attempt + 1))
        if last_exc:
            raise last_exc
        raise RuntimeError("embed request failed")

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        texts = self._normalize(texts)
        response = httpx.post(
            f"{self.base_url}/embed",
            json={"inputs": texts},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        texts = self._normalize(texts)
        return await self._post_embed(texts)

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    async def aembed_query(self, text: str) -> list[float]:
        return (await self.aembed_documents([text]))[0]
