# MirrOS Local MCP Server

MirrOS includes an optional, zero-dependency **Model Context Protocol (MCP)** JSON-RPC 2.0 server over `stdio`. It bridges local AI clients (Claude Desktop, Cursor, Codex CLI, or any MCP-compatible host) to a running MirrOS HTTP server on `127.0.0.1`.

- Protocol version: `2024-11-05`
- Server name: `mirros`
- Transport: `stdio` (JSON-RPC 2.0, newline-delimited)
- Target server: `http://127.0.0.1:<port>` (default port: `8080`)

## Quick Start

1. Start MirrOS so the local HTTP server is running:

```bash
mirros
# or specify a fixed port
mirros --port 8080
```

2. In a separate terminal (or via your MCP client config), start the MCP stdio bridge:

```bash
mirros --mcp
# or match a custom MirrOS port
mirros --mcp --port 8080
```

3. If your MirrOS session requires the `HttpOnly` session cookie, pass it via `MIRROS_SESSION_COOKIE`:

```bash
MIRROS_SESSION_COOKIE="<session-token>" mirros --mcp --port 8080
```

> `MIRROS_SESSION_COOKIE` accepts either the raw token value (automatically sent as `mirros_session=<token>`) or a full cookie pair (`mirros_session=<token>`).

## Available Tools (13 Total)

There are **13** MCP tools: **3** read-only/diagnostic tools and **10** lock-gated interactive/mutating tools. All schemas set `additionalProperties: false`.

| Tool | Parameters (JSON Schema) | Lock-Gated | Description |
| --- | --- | :---: | --- |
| `mirros_status` | *(none)* | No | Returns session health (`/health`), lock state (`/lock-state`), and device info (`/info` when available). |
| `mirros_doctor` | *(none)* | No | Runs local environment readiness checks (`pymobiledevice3`, Python, `usbmuxd`, optional tools). |
| `mirros_list_apps` | *(none)* | No | Lists installed iPhone applications from the running session (`/apps`). |
| `mirros_launch_app` | `bundle_id`: `string` *(required, non-empty, no whitespace, max 255)* | Yes | Launches an iPhone app by bundle identifier (e.g. `com.apple.Preferences`). |
| `mirros_send_button` | `name`: `string` enum `["home", "lock", "volume_up", "volume_down"]` *(required)* | Yes | Presses a hardware button on the iPhone. |
| `mirros_set_location` | `latitude`: `number` (`-90..90`, *required*)<br>`longitude`: `number` (`-180..180`, *required*) | Yes | Sets simulated GPS coordinates on the iPhone. |
| `mirros_clear_location` | *(none)* | Yes | Clears simulated GPS coordinates on the iPhone. |
| `mirros_tap` | `x`: `number` (`0..1`, *required*)<br>`y`: `number` (`0..1`, *required*) | Yes | Taps a normalized screen coordinate (`0.0..1.0`), mapped to HID `0..65535`. |
| `mirros_swipe` | `x1`, `y1`, `x2`, `y2`: `number` (`0..1`, *required*)<br>`steps`: `integer` (`2..20`, default `6`, *optional*) | Yes | Swipes smoothly between two normalized screen coordinates. |
| `mirros_pinch` | `x`: `number` (`0..1`, *required*)<br>`y`: `number` (`0..1`, *required*)<br>`scale`: `number` (`0.25..4.0`, *required*; `<1` zooms out, `>1` zooms in) | Yes | Performs a two-finger pinch/zoom gesture centered at `(x, y)`. |
| `mirros_set_clipboard` | `text`: `string` (`minLength: 1`, `maxLength: 4000`, *required*) | Yes | Copies text onto the iPhone clipboard. |
| `mirros_screenshot` | *(none)* | Yes | Captures a PNG screenshot (`/screenshot`) and returns it as a base64 `image/png` block. |
| `mirros_type_text` | `text`: `string` (`minLength: 1`, `maxLength: 500`, *required*; printable ASCII + `\n` + `\t`) | Yes | Types printable ASCII text via USB HID keyboard events. |

## Security Model

### 1. Fail-Closed Lock-State Safety Gate

Before executing any of the **10** lock-gated tools, the MCP server queries `GET /lock-state` on the local MirrOS server and requires **explicit** confirmation that `lockScreenVisible === false`:

- If `lockScreenVisible === true`, the tool fails closed with:
  ```text
  Action cancelled: iPhone is locked. Unlock the iPhone to allow local automation.
  ```
- If `GET /lock-state` fails (non-`200`, non-object payload, missing/non-boolean `lockScreenVisible`), the tool fails closed with:
  ```text
  Action cancelled: could not verify iPhone lock state.
  ```

Read-only tools (`mirros_status`, `mirros_doctor`, `mirros_list_apps`) remain available while locked so agents can inspect health and readiness.

### 2. Localhost Session Cookie Authentication (`BootstrapTokenGate`)

MirrOS protects its localhost HTTP API using `BootstrapTokenGate` (`src/mirros/security.py`):

- On startup, MirrOS generates a single-use bootstrap token (default TTL: 600s) and an `HttpOnly` session token (`mirros_session`).
- The bootstrap token is exchanged once for the `mirros_session` cookie using constant-time HMAC comparison (`hmac.compare_digest`).
- When calling authenticated endpoints, the MCP server attaches the `Cookie` header built from the `MIRROS_SESSION_COOKIE` environment variable. If the variable is unset or empty, no `Cookie` header is sent.

## Client Configuration Examples

### Claude Desktop

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "mirros": {
      "command": "mirros",
      "args": ["--mcp", "--port", "8080"],
      "env": {
        "MIRROS_SESSION_COOKIE": "replace-with-session-token"
      }
    }
  }
}
```

### Cursor

Add to `.cursor/mcp.json` (project) or `~/.cursor/mcp.json` (global):

```json
{
  "mcpServers": {
    "mirros": {
      "command": "mirros",
      "args": ["--mcp", "--port", "8080"],
      "env": {
        "MIRROS_SESSION_COOKIE": "replace-with-session-token"
      }
    }
  }
}
```

### Codex CLI

Add to your Codex MCP configuration (`mcp_servers`):

```json
{
  "mcpServers": {
    "mirros": {
      "command": "mirros",
      "args": ["--mcp", "--port", "8080"],
      "env": {
        "MIRROS_SESSION_COOKIE": "replace-with-session-token"
      }
    }
  }
}
```

*(If your local MirrOS setup does not enforce a session cookie, you may omit the `env` block. If `mirros` is not on your `PATH`, replace `"mirros"` with the full path to the executable or Python venv binary, or run `"python"` with `["-m", "mirros", "--mcp", "--port", "8080"]`.)*

## Related Documentation

- [Agent Setup & Troubleshooting Guide](AGENT_SETUP.md)
- [Usage Guide](USAGE.md)
- [Architecture](ARCHITECTURE.md)
