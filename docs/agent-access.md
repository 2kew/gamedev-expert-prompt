# Connect an agent

Agents can call the vocabulary as MCP tools instead of running `gamedev.py`. This is optional. The ordinary commands still need nothing but Python.

## Set up

The tested Windows setup used Python 3.12 and 3.14, MCP 1.30.0 and FastEmbed 0.10.0. The model cache used `Qdrant/all-MiniLM-L6-v2-onnx` revision `d13954661f83248295ba75c1ed411eef3b7b936e`. The optional installer allows compatible package releases, and a fresh model download may retrieve a newer revision.

From the project folder, with Python 3.10 or newer:

```sh
python -m venv .venv-agent
.venv-agent/Scripts/python -m pip install -r requirements-agent.txt
.venv-agent/Scripts/python semantic.py prepare
```

On macOS and Linux the folder is `.venv-agent/bin`. The last command downloads the `sentence-transformers/all-MiniLM-L6-v2` model, about 90 MB, into `.local/models`. Skip it if you don't want search by meaning. The other tools work without it.

Then add the server to your MCP client, using absolute paths:

```json
{
  "mcpServers": {
    "gamedev-translator": {
      "command": "C:/path/to/repo/.venv-agent/Scripts/python.exe",
      "args": ["C:/path/to/repo/translator_mcp.py"]
    }
  }
}
```

## Tools

| Tool | Use it for | Arguments |
| --- | --- | --- |
| `search` | Shared words, a term name or an exact game title | `query`, `limit` 1 to 20 |
| `semantic_search` | Wording that shares few words with any term | `query`, `limit` 1 to 20 |
| `graph` | Prerequisites, exceptions, alternatives, engine advice and tests | `query`, `depth` 1 to 3, `engine`, `to` |
| `plan` | A worked build plan | `query` |

`graph` and `plan` return the same JSON as the commands with `--json`. Both search tools replace the long plan with `has_plan`. Queries are limited to 500 characters, and unknown or mistyped arguments are refused.

You can also search by meaning from a terminal:

```sh
.venv-agent/Scripts/python semantic.py search "villagers remember gifts I gave them" --limit 3
```

Each result shows `matched`, the text that fitted best, and `score`, its similarity from 0.3 to 1. Anything lower is left out. A high score is not proof: “slow down when I land a hit” sits close to “slow down when I land.” Negation is ignored, as in ordinary search. Matching games are listed separately, with every term linked to them.

## Staying current

Every call reads the published files again: `data/games.json`, `data/terms/*.json` and, for `graph`, `data/graph.json`. After a `git pull` or an edit, the next call uses the new records, and search by meaning processes only the text that changed. No restart is needed. Restart only after updating the Python files or installing the packages. A request during a multi-file edit can see a mixture of older and newer records or encounter a validation error. Retry after the update finishes.

Drafts, proposals and other files are never read. The tools cannot write anything.

## Privacy and hosting

Only `semantic.py prepare` uses the network. Queries are processed on the computer running the server. Your agent still sends its conversation, including tool results, to its own model provider.

The default connection is stdio, with no open port. To share one running server between clients on the same computer:

```sh
.venv-agent/Scripts/python translator_mcp.py --transport streamable-http --port 8000
```

Connect to `http://127.0.0.1:8000/mcp`. It accepts connections from this computer only and has **no login**, so any program on it can read the vocabulary. To reach it from elsewhere, use an SSH tunnel with the same port number, or an authenticating proxy that sets the `Host` header to `127.0.0.1:8000`. Don't publish the port directly.

## Test

```sh
.venv-agent/Scripts/python -m unittest discover -s tests
```

Without the optional packages the MCP tests are skipped. No test downloads anything.
