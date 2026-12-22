# Development

## Adding a node

1. In `nodes.py`, write a function that takes a dict and returns a dict:

       def _reverse(inputs: dict) -> dict:
           return {"result": inputs["text"][::-1]}

2. Add its definition to `BUILTIN_NODES`:

       NodeDefinition(
           type="reverse",
           input_ports=[Port(name="text", type="string", required=True)],
           output_ports=[Port(name="result", type="string")],
           fn=_reverse,
       ),

The builder, validation and engine pick it up automatically. Add a test and a
row in [nodes.md](nodes.md).

## Tests

    uv run python -m unittest discover -s tests -v

Model calls are tested against a small local fake server, so no model is needed.

## Known limits

- Nodes run one at a time.
- Run history is not saved.
- Retrieval compares the query with every chunk in the collection.
- No test covers PDF input.

## Security

Only run workflows you trust. `http_request` can call any http/https address,
including local ones. `embed` can read any file or URL you can reach, and its
contents are sent to the model API. The API address and key come only from the
environment, never from a workflow.
