# LLM and RAG

## Setup

The nodes call an OpenAI-compatible API.

| Variable | Used for | Default |
| --- | --- | --- |
| `RELAY_MODEL` | `llm` | none |
| `RELAY_EMBEDDING_MODEL` | `embed`, `retrieve` | none |
| `RELAY_API_BASE` | Server address | `http://localhost:11434/v1` (Ollama) |
| `RELAY_API_KEY` | Bearer token | none |

A node's `model` input overrides the variable.

## llm

Sends `system` (optional) and `prompt`. With a `schema`, the reply must be JSON
that matches it, and is returned in `data`.

    set answer schema {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}

Connection errors, 429 and 5xx are retried after 1, 2, 4... seconds. Invalid
output is sent back to the model with the reason and retried at once.
`max_retries` (default 2) covers both. Other errors fail immediately.

Each call prints model, status, attempts, tokens and latency. Token counts
include every attempt that got a reply.

## embed

Give exactly one of `text` (string or list) or `path` (file or URL).

1. Docling reads the input. `.txt` files and `text` are read as Markdown.
2. `HybridChunker` splits it, keeping headings with each chunk. `max_tokens`
   (default 256) is measured with an approximate built-in counter.
3. Chunks are embedded in batches of 64, with up to 3 attempts each.
4. Vectors are stored in DuckDB under `collection`.

Embedding the same `source` (by default the `path`) replaces its chunks.
Without a source, identical chunks are stored once. PDFs and images make
Docling download its own models on first use.

## retrieve

Embeds `query` and returns the `top_k` most similar chunks by cosine similarity:
`context` (joined text) and `matches` (`text`, `source`, `score`). Only chunks
embedded with the same model are searched.

## Example

Workflow `ingest`:

    add docs embed
    set docs path ~/notes.txt

Workflow `ask`:

    set start params ["question"]
    add find retrieve
    add prompt concat
    set prompt separator "\n\nQuestion: "
    add answer llm
    set answer system Answer using only the context given.
    connect start.question find.query
    connect find.context prompt.a
    connect start.question prompt.b
    connect prompt.result answer.prompt

Run:

    uv run relay workflow run ingest
    uv run relay workflow run ask -p question="What do my notes say?"
