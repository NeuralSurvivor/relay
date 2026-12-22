# Getting started

You need Python 3.13+ and [uv](https://docs.astral.sh/uv/).

    uv sync
    uv run relay --help

## First workflow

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

Run it:

    uv run relay workflow run greet -p name=ann

The `log` node prints `[log] ANN`, followed by the status and outputs of each
node.
