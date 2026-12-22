# Architecture

    cli.py ─┬─ repl.py ── builder.py
            └─ runner.py ── managers.py ── nodes.py ── llm.py, rag.py
    store.py ── db.py ── DuckDB

| Module | Role |
| --- | --- |
| `cli.py` | Argument parsing |
| `repl.py` | The build loop |
| `builder.py` | Edits a workflow |
| `validation.py` | All structure checks |
| `runner.py` | Validates, runs and prints |
| `managers.py` | `NodeManager` runs one node; `WorkflowManager` runs the graph |
| `nodes.py` | Node definitions and functions |
| `api.py`, `llm.py` | Model API client and `llm` node |
| `documents.py`, `rag.py` | Docling chunking, `embed` and `retrieve` |
| `store.py`, `db.py` | Saving workflows |
| `graph.py` | Terminal drawing |
| `utils.py` | Value parsing and conversion |
| `constant.py`, `models/` | Statuses and data models |

## Storage

One DuckDB file, `db.duck`, in your user data directory for `Relay`
(`~/.local/share/Relay` on Linux).

| Table | Columns |
| --- | --- |
| `workflows` | `workflow_id`, `workflow_name`, `definition` (JSON) |
| `chunks` | `collection`, `model`, `source`, `text`, `digest`, `embedding` |

Collections are shared by all workflows. Deleting a workflow does not delete
its chunks.
