"""Lazy initialization of external resources.

Azure Functions has no async startup hook, so Blob Storage, MongoDB and the
VectorStore are initialized on first use: every activity awaits
`ensure_resources()` before doing any work.
"""

import asyncio

from app.core.blob_storage import init_blob_storage
from app.core.database import init_database
from app.rag.vectorstore import init_vectorstore

_lock = asyncio.Lock()
_ready = False


async def ensure_resources() -> None:
    """Initialize Blob Storage, MongoDB and the VectorStore once, before first use.

    The first call initializes them under a lock, whereas concurrent callers wait
    for it. A failure leaves them uninitialized, so the next call retries.
    """
    global _ready
    if _ready:
        return
    async with _lock:
        if _ready:
            return
        await init_blob_storage()
        await init_database()
        init_vectorstore()
        _ready = True
