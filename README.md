# relay

A small node-based workflow engine.

A `Workflow` is a set of `Node`s connected by `Edge`s. `WorkflowManager.run(start_config)`
validates the graph, runs nodes in dependency order and returns a `WorkflowState`
with each node's status, error (if any) and port values.

- Exactly one `start` node is required; its `params` become output ports and its
  `data` port carries the whole input payload.
- A failing node is marked `FAILED` and everything downstream is `SKIPPED`.
- A `branch` node only runs the side whose condition matched; the other side is `SKIPPED`.

Run the tests:

    PYTHONPATH=src python -m unittest discover -s tests -v
