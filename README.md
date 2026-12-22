# relay

A node-based workflow engine with a command line builder, including LLM and RAG
nodes.

You connect nodes into a graph. Relay validates it, runs the nodes in
dependency order and reports each node's status, outputs and errors.

## Features

- Typed ports, branching with `merge`, and failure propagation
- `llm` node with JSON schema output, retries, and token and latency logging
- RAG with `embed` and `retrieve`: Docling for documents, DuckDB for vectors
- Works with Ollama or any OpenAI-compatible API
- Workflows saved in a local DuckDB database

## Install

Needs Python 3.13+ and [uv](https://docs.astral.sh/uv/).

    uv sync
    uv run relay --help

The download is large because Docling depends on PyTorch.

## Quick start

    uv run relay workflow create greet
    uv run relay workflow build greet

Inside the builder:

    set start params ["name"]
    add shout text_transform
    set shout mode upper
    connect start.name shout.text
    add out log
    connect shout.result out.value
    exit

Then run it:

    uv run relay workflow run greet -p name=ann

## Models

For the `llm`, `embed` and `retrieve` nodes, with local Ollama:

    ollama pull llama3.2
    ollama pull nomic-embed-text
    export RELAY_MODEL=llama3.2
    export RELAY_EMBEDDING_MODEL=nomic-embed-text

For another provider, also set `RELAY_API_BASE` and `RELAY_API_KEY`. See
[LLM and RAG](docs/llm-and-rag.md) for a full example.

## Commands

    relay workflow create <name> [--description TEXT]
    relay workflow build <name>
    relay workflow run <name> [--input JSON] [-p key=value ...]
    relay workflow list
    relay workflow delete <name>

Prefix each with `uv run`. Type `help` in the builder for its commands.

## Node types

`start`, `constant`, `branch`, `merge`, `compare`, `math`, `concat`,
`template`, `text_transform`, `json_parse`, `json_stringify`, `get_value`,
`length`, `http_request`, `log`, `llm`, `embed`, `retrieve`.

## Documentation

| Page | Covers |
| --- | --- |
| [Getting started](docs/getting-started.md) | Install and first workflow |
| [Concepts](docs/concepts.md) | Workflows, nodes, edges, definitions |
| [Engine](docs/engine.md) | Execution, branching, failures, type conversion |
| [Nodes](docs/nodes.md) | Every node and its ports |
| [CLI](docs/cli.md) | Commands and typed values |
| [LLM and RAG](docs/llm-and-rag.md) | Models, `llm`, `embed`, `retrieve` |
| [Architecture](docs/architecture.md) | Modules and storage |
| [Development](docs/development.md) | Adding nodes, tests, limits, security |

## Tests

    uv run python -m unittest discover -s tests -v

## Security

Only run workflows you trust. `http_request` can call any http/https address,
including local ones, and `embed` can read your files and send their contents
to the model API.
