# How the engine works

The engine is `WorkflowManager` in `managers.py`.

## 1. Validation

`validation.verify` returns every problem it finds, and the run does not start
if there are any:

- not exactly one `start` node
- a node key that differs from its id, or an unknown node type
- a required input that is neither set nor connected
- an edge to a missing node or port, or into `start`
- two edges into one input
- a cycle

The builder uses the same checks when you `connect`.

## 2. Order

Nodes run one at a time in topological order (`graphlib.TopologicalSorter`), so
a node is considered only after everything it reads from.

## 3. For each node

1. If anything upstream failed, skip it.
2. Find the **live** edges: the source is `done` and, for a `branch`, the edge
   leaves the side that was taken.
3. Skip it if it has incoming edges but none are live, or a required input is
   connected only by dead edges and has no set value.
4. Build the inputs: set values, then port defaults, then live edge values.
   A later source overrides an earlier one.
5. Check required inputs and convert each value to its port type.
6. Call the node function, which must return a dict.

## Type conversion

| Port type | Conversion |
| --- | --- |
| `string` | `str(value)` |
| `number` | int or float; numeric strings are parsed |
| `boolean` | `true/1/yes/y` and `false/0/no/n/""` for text, otherwise truthiness |
| `object` | `dict(value)` |
| `list` | `list(value)`, so a string becomes a list of characters |
| `any` | unchanged |

`None` is never converted. Outputs are not converted.

## Branching and joining

    br.true  -> up.text        up.result  -> join.a
    br.false -> low.text       low.result -> join.b

With `join` as a `merge` node, the taken side reaches it and it runs. With
`concat`, which needs both values, it is skipped.

`merge` picks `a` if it has a value, else `b`. A value **set** on `merge.a`
therefore wins over a live `b`. Leave `a` unset and use `b` for any fallback.

## Failures

An exception marks the node `failed` with the error message. Everything that
depends on it is `skipped`, including joins that have another good input.
Unrelated nodes still run. `relay workflow run` exits with status 1 if any node
failed. A branch skip is not a failure.

## The start node

The run input is given to `start`. Each name in `params` becomes an output
port, and `data` carries the whole input. A missing param is `null` and prints a
warning.
