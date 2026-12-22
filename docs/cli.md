# Command line

    relay workflow create <name> [--description TEXT]
    relay workflow build <name>
    relay workflow run <name> [--input JSON] [-p key=value ...]
    relay workflow list
    relay workflow delete <name>

Prefix each with `uv run`.

## Builder commands

Each successful change is saved at once.

| Command | Does |
| --- | --- |
| `types [type]` | List node types, or one type's ports |
| `add <id> <type> [name]` | Add a node |
| `remove <id>` | Remove a node and its edges |
| `set <id> <port> <value>` | Set an input |
| `unset <id> <port>` | Reset an input to its default |
| `connect <id.port> <id.port>` | Connect output to input |
| `disconnect <id.port> <id.port>` | Remove a connection |
| `show`, `graph` | Print or draw the workflow |
| `validate` | List problems |
| `run [json]` | Run with a JSON object as input |
| `help`, `exit` | Help, leave |

## Writing values

Text is read according to the port type. Everything after the port name is the
value.

| Port type | Example |
| --- | --- |
| `string` | `set t template Hello {name}` |
| string with outer spaces | `set c separator ", "` |
| `number` | `set m b 2.5` |
| `boolean` | `set br condition yes` |
| `object` | `set t variables {"name": "Ann"}` |
| `list` | `set start params ["x", "name"]` |
| `any` | JSON if valid, otherwise text. `"5"` stores text |

`-p key=value` values follow the `any` rule. `-p` overrides the same key in
`--input`.
