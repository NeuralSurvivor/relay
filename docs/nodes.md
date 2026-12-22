# Node reference

`types <type>` in the builder shows the same ports.

## start

Entry point. Exactly one per workflow. Each name in `params` also becomes an output.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `data` | dict |  |  |
| `params` | list | yes | `[]` |

Outputs: `data` (any)

## constant

Outputs a fixed value.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `value` | any | yes |  |

Outputs: `value` (any)

## branch

Sends `value` to `true` or `false` depending on `condition`.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `condition` | boolean | yes |  |
| `value` | any |  |  |

Outputs: `true` (any), `false` (any)

## merge

Rejoins branches. Outputs `a` if present, else `b`.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `a` | any |  |  |
| `b` | any |  |  |

Outputs: `value` (any)

## compare

Compares `a` and `b`. `operator`: `==`, `!=`, `>`, `>=`, `<`, `<=`. Values are not converted.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `a` | any | yes |  |
| `b` | any | yes |  |
| `operator` | string |  | `"=="` |

Outputs: `result` (boolean)

## math

`operation`: `add`, `subtract`, `multiply`, `divide`, `modulo`, `power`.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `a` | number | yes |  |
| `b` | number | yes |  |
| `operation` | string |  | `"add"` |

Outputs: `result` (number)

## concat

Joins `a` and `b` with `separator`.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `a` | string | yes |  |
| `b` | string | yes |  |
| `separator` | string |  | `""` |

Outputs: `result` (string)

## template

Fills `{name}` placeholders from `variables`. Attribute and index access is blocked.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `template` | string | yes |  |
| `variables` | object |  | `{}` |

Outputs: `result` (string)

## text_transform

`mode`: `lower`, `upper`, `title`, `strip`.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `text` | string | yes |  |
| `mode` | string |  | `"lower"` |

Outputs: `result` (string)

## json_parse

Text to data.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `text` | string | yes |  |

Outputs: `data` (any)

## json_stringify

Data to JSON text.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `data` | any | yes |  |
| `indent` | number |  |  |

Outputs: `text` (string)

## get_value

Reads a dotted `path` such as `items.0.name`. Returns `fallback` if missing.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `data` | any | yes |  |
| `path` | string | yes |  |
| `fallback` | any |  |  |

Outputs: `value` (any)

## length

Length of text, a list or an object.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `value` | any | yes |  |

Outputs: `length` (number)

## http_request

Calls an http/https URL. `body` is sent as JSON. A non-2xx reply is still `done`, so check `status`.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `url` | string | yes |  |
| `method` | string |  | `"GET"` |
| `headers` | object |  | `{}` |
| `body` | any |  |  |
| `timeout` | number |  | `30` |

Outputs: `status` (number), `body` (any)

## log

Prints a value and passes it on.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `value` | any |  |  |
| `label` | string |  | `"log"` |

Outputs: `value` (any)

## llm

Calls a language model. See [LLM and RAG](llm-and-rag.md).

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `prompt` | string | yes |  |
| `model` | string |  |  |
| `system` | string |  |  |
| `schema` | object |  |  |
| `temperature` | number |  | `0` |
| `max_retries` | number |  | `2` |
| `timeout` | number |  | `120` |

Outputs: `text` (string), `data` (any), `prompt_tokens` (number), `completion_tokens` (number), `latency_ms` (number), `attempts` (number)

## embed

Indexes text or a file. Set exactly one of `text` or `path`.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `text` | any |  |  |
| `path` | string |  |  |
| `model` | string |  |  |
| `collection` | string |  | `"default"` |
| `source` | string |  |  |
| `max_tokens` | number |  | `256` |
| `timeout` | number |  | `120` |

Outputs: `collection` (string), `count` (number), `latency_ms` (number)

## retrieve

Finds the chunks closest to `query`.

| Input | Type | Required | Default |
| --- | --- | --- | --- |
| `query` | string | yes |  |
| `model` | string |  |  |
| `collection` | string |  | `"default"` |
| `top_k` | number |  | `3` |
| `timeout` | number |  | `120` |

Outputs: `context` (string), `matches` (list), `latency_ms` (number)
