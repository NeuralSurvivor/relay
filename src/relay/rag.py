"""The embed and retrieve nodes. Vectors are stored in DuckDB."""

import hashlib
import time
from contextlib import closing

from relay.api import RetryableError, backoff, post, resolve_model
from relay.db import get_conn
from relay.documents import load_chunks

BATCH = 64


def _connect():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            collection VARCHAR NOT NULL,
            model      VARCHAR NOT NULL,
            source     VARCHAR NOT NULL,
            text       VARCHAR NOT NULL,
            digest     VARCHAR NOT NULL,
            embedding  DOUBLE[] NOT NULL,
            PRIMARY KEY (collection, model, source, digest)
        )
    """)
    return conn


def _embed(texts: list[str], model: str, timeout: float) -> tuple[list, int]:
    vectors, tokens = [], 0
    for start in range(0, len(texts), BATCH):
        payload = {"model": model, "input": texts[start : start + BATCH]}
        for attempt in (1, 2, 3):
            try:
                reply = post("/embeddings", payload, timeout)
                break
            except RetryableError:
                if attempt == 3:
                    raise
                backoff(attempt)
        rows = sorted(reply["data"], key=lambda row: row["index"])
        if len(rows) != len(payload["input"]):
            raise RuntimeError("API returned the wrong number of embeddings")
        vectors += [row["embedding"] for row in rows]
        tokens += (reply.get("usage") or {}).get("prompt_tokens") or 0
    return vectors, tokens


def run_embed(inputs: dict) -> dict:
    started = time.perf_counter()
    path = inputs.get("path") or None
    value = inputs.get("text")
    if bool(path) == (value is not None):
        raise ValueError("set exactly one of text or path")
    max_tokens = int(inputs.get("max_tokens", 256))
    model = resolve_model(inputs, "RELAY_EMBEDDING_MODEL")
    if path:
        pieces = load_chunks(path=path, max_tokens=max_tokens)
    else:
        documents = value if isinstance(value, list) else [value]
        if not all(isinstance(d, str) for d in documents):
            raise ValueError("text must be a string or a list of strings")
        pieces = [
            p for d in documents for p in load_chunks(text=d, max_tokens=max_tokens)
        ]
    pieces = list(dict.fromkeys(pieces))
    if not pieces:
        raise ValueError("there is no text to embed")

    collection = inputs.get("collection", "default")
    source = inputs.get("source") or path or ""
    vectors, tokens = _embed(pieces, model, inputs.get("timeout", 120))
    rows = [
        (collection, model, source, p, hashlib.sha256(p.encode()).hexdigest(), v)
        for p, v in zip(pieces, vectors, strict=True)
    ]
    with closing(_connect()) as conn:
        conn.execute("BEGIN")
        # A named source is replaced, so old chunks do not linger after an edit.
        if source:
            conn.execute(
                "DELETE FROM chunks WHERE collection = ? AND source = ?",
                [collection, source],
            )
        conn.executemany("INSERT OR REPLACE INTO chunks VALUES (?,?,?,?,?,?)", rows)
        conn.execute("COMMIT")

    latency = round((time.perf_counter() - started) * 1000)
    print(
        f"[embed] model={model} chunks={len(rows)} "
        f"prompt_tokens={tokens} latency_ms={latency}"
    )
    return {"collection": collection, "count": len(rows), "latency_ms": latency}


def run_retrieve(inputs: dict) -> dict:
    started = time.perf_counter()
    model = resolve_model(inputs, "RELAY_EMBEDDING_MODEL")
    collection = inputs.get("collection", "default")
    top_k = int(inputs.get("top_k", 3))
    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    where = "WHERE collection = ? AND model = ?"
    with closing(_connect()) as conn:
        count = conn.execute(
            f"SELECT count(*) FROM chunks {where}", [collection, model]
        ).fetchone()[0]
    if not count:
        raise ValueError(
            f"collection {collection!r} has nothing embedded with model {model!r}"
        )

    vectors, tokens = _embed([inputs["query"]], model, inputs.get("timeout", 120))
    with closing(_connect()) as conn:
        rows = conn.execute(
            f"""SELECT text, source,
                       list_cosine_similarity(embedding, ?::DOUBLE[]) AS score
                FROM chunks {where} ORDER BY score DESC LIMIT ?""",
            [vectors[0], collection, model, top_k],
        ).fetchall()

    matches = [{"text": t, "source": s, "score": score} for t, s, score in rows]
    latency = round((time.perf_counter() - started) * 1000)
    print(
        f"[retrieve] model={model} matches={len(matches)} "
        f"prompt_tokens={tokens} latency_ms={latency}"
    )
    return {
        "context": "\n\n".join(m["text"] for m in matches),
        "matches": matches,
        "latency_ms": latency,
    }
