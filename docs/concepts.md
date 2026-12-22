# Concepts

## Workflow

A named graph, defined in `models/workflow.py`.

| Field | Meaning |
| --- | --- |
| `id` | Unique hex id |
| `name` | Name used on the command line, unique in the database |
| `description` | Free text |
| `nodes` | Dictionary of node id to `Node` |
| `edges` | List of `Edge` |

## Node

One step in a workflow.

| Field | Meaning |
| --- | --- |
| `id` | Unique within the workflow (letters, digits, `_`, `-` in the builder) |
| `name` | Label, defaults to the id |
| `type` | Which node definition it uses |
| `config` | Values set on input ports |

## Edge

Carries one output port to one input port.

| Field | Meaning |
| --- | --- |
| `id` | Unique hex id |
| `source_node`, `source_port` | Where the value comes from |
| `target_node`, `target_port` | Where it goes |

An output can feed many inputs. An input accepts only one edge. Cycles are not
allowed, and nothing can connect into `start`.

## Port and NodeDefinition

A `NodeDefinition` (`models/node_definition.py`) describes a node type:

| Field | Meaning |
| --- | --- |
| `type` | Type name, such as `math` |
| `input_ports` | List of `Port` |
| `output_ports` | List of `Port` |
| `fn` | Function taking a dict of inputs and returning a dict of outputs |

A `Port` has a `name`, a `type`, a `required` flag and a `default_value`.
Port types are `string`, `number`, `boolean`, `object`, `list` and `any` (the
`start` node's `data` input uses `dict`, the same as `object`).

## Run state

Each run creates a `WorkflowState` with its own `runid`. It holds a `NodeState`
per node: `status`, `error`, `skip_reason` and the input and output port values.
Run state is kept in memory only.

| Status | Meaning |
| --- | --- |
| `pending` | Not reached yet |
| `running` | Function is executing |
| `done` | Finished |
| `failed` | Raised an error |
| `skipped` | Not run, see `skip_reason` |

## Saved form

    {
      "id": "3f2a...",
      "name": "greet",
      "description": "",
      "nodes": {
        "start": {"id": "start", "name": "start", "type": "start",
                  "config": {"params": ["name"]}},
        "shout": {"id": "shout", "name": "shout", "type": "text_transform",
                  "config": {"mode": "upper"}}
      },
      "edges": [
        {"id": "9c1b...", "source_node": "start", "source_port": "name",
         "target_node": "shout", "target_port": "text"}
      ]
    }
