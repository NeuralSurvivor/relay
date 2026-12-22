# relay

A small node-based workflow engine with a command line builder.

A `Workflow` is a set of `Node`s connected by `Edge`s. Running it validates the
graph, runs nodes in dependency order and reports each node's status, error (if
any) and output values. Workflows are saved in a local DuckDB database.

## Install

Needs Python 3.13+ and [uv](https://docs.astral.sh/uv/).

    uv sync
    uv run relay --help

## Commands

    relay workflow create <name> [--description TEXT]
    relay workflow build <name>
    relay workflow run <name> [--input JSON] [-p key=value ...]
    relay workflow list
    relay workflow delete <name>

Prefix each with `uv run`. `run` exits with status 1 if a node fails or the
workflow is not ready.

## Building

`create` makes a workflow containing one node, `start`. `build` opens a loop
where each successful change is saved immediately.

| Command | Does |
| --- | --- |
| `types [type]` | List node types, or one type's ports |
| `add <id> <type> [name]` | Add a node |
| `remove <id>` | Remove a node and its edges |
| `set <id> <port> <value>` | Set a param |
| `unset <id> <port>` | Reset a param |
| `connect <id.port> <id.port>` | Connect an output to an input |
| `disconnect <id.port> <id.port>` | Remove a connection |
| `show` | Print nodes and edges |
| `graph` | Draw the workflow with its ports |
| `validate` | List problems |
| `run [json]` | Try the workflow |
| `help`, `exit` | Help, leave |

### Writing values

Everything you type is text, converted according to the port's type. Do not
escape JSON: everything after the port name is the value.

| Port type | Example | Stored as |
| --- | --- | --- |
| string | `set t template Hello {name}` | text as typed |
| string with outer spaces | `set c separator ", "` | `, ` |
| number | `set m b 2.5` | number |
| boolean | `set br condition yes` | `true` (also `false`, `no`, `1`, `0`) |
| object | `set t variables {"name": "Ann"}` | dict |
| list | `set start params ["x", "name"]` | list |
| any | `set k value [1, 2]` | JSON if valid, otherwise text |

On an `any` port, use `"5"` to store the text 5 instead of the number.

## Example

    $ uv run relay workflow create greet
    $ uv run relay workflow build greet
    greet> set start params ["name"]
    greet> add shout text_transform
    greet> set shout mode upper
    greet> connect start.name shout.text
    greet> add out log
    greet> connect shout.result out.value
    greet> exit
    $ uv run relay workflow run greet -p name=ann

`run` input values follow the `any` rule, so `-p n=5` is a number.

## Node types

`start`, `constant`, `branch`, `merge`, `compare`, `math`, `concat`, `template`,
`text_transform`, `json_parse`, `json_stringify`, `get_value`, `length`,
`http_request`, `log`, `llm`, `embed`, `retrieve`. Use `types <type>` for ports and defaults.

## LLM and RAG nodes

These call an OpenAI-compatible API. The default is a local
[Ollama](https://ollama.com) at `http://localhost:11434/v1`. For another
provider set `RELAY_API_BASE` and `RELAY_API_KEY`.

    ollama pull llama3.2
    ollama pull nomic-embed-text
    export RELAY_MODEL=llama3.2
    export RELAY_EMBEDDING_MODEL=nomic-embed-text

`llm` uses `RELAY_MODEL`; `embed` and `retrieve` use
`RELAY_EMBEDDING_MODEL`. To override one node, `set <id> model <name>`.

Index some text (`ingest`):

    add docs embed
    set docs source notes
    set docs text Relay stores its workflows in DuckDB.

Ask about it (`ask`):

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

    uv run relay workflow run ask -p question="Where are workflows stored?"

For structured output, set a JSON schema and read `answer.data`:

    set answer schema {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}

- `llm` retries connection errors, 429, 5xx and output that does not match the
  schema, up to `max_retries` times. Token counts include every attempt that
  got a reply. Each call prints tokens and latency.
- `embed` takes either `text` or `path` (a file or URL). Docling reads it and
  splits it along headings and paragraphs, up to about `max_tokens` per chunk.
  Token counts are approximate, so lower `max_tokens` if your embedding model
  rejects long input. PDFs and images make Docling download its own models the
  first time.
- Embedding again with the same `source` (by default the `path`) replaces that
  source's chunks.
- A workflow with a `path` can read any file you can, so only run workflows you
  trust.

To index a file: `set docs path ~/papers/attention.pdf`.

- Use the same `model` for `embed` and `retrieve`. To embed and retrieve in one
  workflow, connect `embed.collection` to `retrieve.collection` so they run in
  order.

## Rules

- Exactly one `start` node. Its `params` become output ports and its `data` port
  carries the whole input.
- A connected value overrides a value set with `set`.
- A failing node is `failed` and everything downstream is `skipped`, including
  joins.
- A `branch` node runs only the side that matched. To rejoin the two sides,
  connect them to the `a` and `b` ports of a `merge` node.
- A node is `skipped` if no path reaches it, or if a required input comes from
  the side not taken and has no `set` value.
- `http_request` calls whatever http/https URL it is given, including local
  ones, so only run workflows you trust.

## Layout

    src/relay/
      cli.py       argument parsing
      repl.py      the build loop
      runner.py    validate, run and print
      graph.py     terminal drawing
      store.py     save and load workflows
      db.py        DuckDB connection and schema
      builder.py   graph editing
      managers.py  execution engine
      validation.py  workflow structure checks
      nodes.py     built-in node types
      api.py       model API client
      llm.py       llm node
      documents.py document reading and chunking
      rag.py       embed and retrieve nodes
      utils.py     value parsing

The database is `db.duck` in your user data directory for `Relay` (on Linux,
`~/.local/share/Relay`).

## Tests

    uv run python -m unittest discover -s tests -v
