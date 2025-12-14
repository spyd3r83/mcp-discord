# Discord MCP Server

[![smithery badge](https://smithery.ai/badge/@hanweg/mcp-discord)](https://smithery.ai/server/@hanweg/mcp-discord)
A Model Context Protocol (MCP) server that provides Discord integration capabilities to MCP clients like Claude Desktop.

<a href="https://glama.ai/mcp/servers/wvwjgcnppa"><img width="380" height="200" src="https://glama.ai/mcp/servers/wvwjgcnppa/badge" alt="mcp-discord MCP server" /></a>

## Available Tools

### Server Information
- `list_servers`: List available servers
- `get_server_info`: Get detailed server information
- `get_channels`: List channels in a server
- `list_members`: List server members and their roles
- `get_user_info`: Get detailed information about a user

### Message Management
- `send_message`: Send a message to a channel
- `read_messages`: Read recent message history
- `add_reaction`: Add a reaction to a message
- `add_multiple_reactions`: Add multiple reactions to a message
- `remove_reaction`: Remove a reaction from a message
- `moderate_message`: Delete messages and timeout users

### Channel Management
- `create_text_channel`: Create a new text channel
- `delete_channel`: Delete an existing channel

### Role Management
- `add_role`: Add a role to a user
- `remove_role`: Remove a role from a user

## Quick Start with Docker Compose

The fastest way to get started is using Docker Compose:

1. **Set up your Discord bot:**
   - Create a new application at [Discord Developer Portal](https://discord.com/developers/applications)
   - Create a bot and copy the token
   - Enable required privileged intents:
     - MESSAGE CONTENT INTENT
     - PRESENCE INTENT
     - SERVER MEMBERS INTENT
   - Invite the bot to your server using OAuth2 URL Generator

2. **Configure environment:**
```bash
# Copy the example environment file
cp .env.example .env

# Edit .env and add your Discord bot token
# DISCORD_TOKEN=your_actual_bot_token_here
```

3. **Start the server:**
```bash
# Start the MCP server with Streamable HTTP transport
docker-compose up discord-mcp-server
```

The HTTP server will be available at `http://localhost:8080` with endpoints:
- `/mcp` - Main MCP endpoint (POST for requests, GET for SSE streams, DELETE for session termination)
- `/health` - Health check and bot status
- `/tools` - List available tools
- `/events` - Pending Discord events (mentions/DMs)
- `/guilds` - List Discord servers
- `/channels` - List channels in a server

## MCP Protocol Implementation

This server implements the **MCP Streamable HTTP transport** (protocol version 2025-06-18) with full support for:

### Features
- ✅ **Session Management**: Sessions with `Mcp-Session-Id` header tracking
- ✅ **Protocol Versioning**: `MCP-Protocol-Version` header support
- ✅ **Bidirectional Communication**: POST for client→server, GET for server→client SSE streams
- ✅ **JSON-RPC 2.0**: Full compliance with requests, responses, notifications
- ✅ **SSE Streaming**: Server-Sent Events for real-time updates
- ✅ **n8n Compatible**: Works with n8n workflows and webhooks
- ✅ **Resumable Streams**: Event IDs for stream resumption support

### Usage Example

```bash
# 1. Initialize session
curl -X POST http://localhost:8080/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -H "MCP-Protocol-Version: 2025-06-18" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'

# Response includes Mcp-Session-Id header

# 2. List available tools
curl -X POST http://localhost:8080/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -H "MCP-Protocol-Version: 2025-06-18" \
  -H "Mcp-Session-Id: <session-id>" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'

# 3. Call a tool
curl -X POST http://localhost:8080/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -H "MCP-Protocol-Version: 2025-06-18" \
  -H "Mcp-Session-Id: <session-id>" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"send_message","arguments":{"channel_id":"123","content":"Hello!"}}}'

# 4. Open SSE stream for server messages (in separate terminal)
curl -X GET http://localhost:8080/mcp \
  -H "Accept: text/event-stream" \
  -H "MCP-Protocol-Version: 2025-06-18" \
  -H "Mcp-Session-Id: <session-id>"
```

## Installation

### Option 1: Docker Compose (Recommended)

See [Quick Start](#quick-start-with-docker-compose) above.

### Option 2: Local Python Installation

1. Set up your Discord bot (see step 1 in Quick Start above)

2. Clone and install the package:
```bash
# Clone the repository
git clone https://github.com/hanweg/mcp-discord.git
cd mcp-discord

# Create and activate virtual environment
uv venv
.venv\Scripts\activate # On macOS/Linux, use: source .venv/bin/activate

### If using Python 3.13+ - install audioop library: `uv pip install audioop-lts`

# Install the package
uv pip install -e .
```

3. Configure Claude Desktop (`%APPDATA%\Claude\claude_desktop_config.json` on Windows, `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):
```json
    "discord": {
      "command": "uv",
      "args": [
        "--directory",
        "C:\\PATH\\TO\\mcp-discord",
        "run",
        "mcp-discord"
      ],
      "env": {
        "DISCORD_TOKEN": "your_bot_token"
      }
    }
```

### Option 3: Installing via Smithery

To install Discord Server for Claude Desktop automatically via [Smithery](https://smithery.ai/server/@hanweg/mcp-discord):

```bash
npx -y @smithery/cli install @hanweg/mcp-discord --client claude
```

## Testing

### Running Unit Tests
```bash
# Install test dependencies
uv pip install -e ".[test]"

# Run unit tests
DISCORD_TOKEN=test_token pytest tests/test_tools.py -v
```

### Running End-to-End Tests
```bash
# Ensure .env file is configured with valid DISCORD_TOKEN
cp .env.example .env
# Edit .env with your token

# Run E2E tests (Windows)
.\scripts\test_e2e.ps1

# Run E2E tests (Unix/Linux/macOS)
chmod +x scripts/test_e2e.sh
./scripts/test_e2e.sh
```

The E2E test script will:
1. Build Docker containers
2. Start services via docker-compose
3. Wait for health checks to pass
4. Run pytest E2E test suite
5. Capture logs to `logs/` directory
6. Clean up containers

## Troubleshooting

### Bot not connecting to Discord
- **Check token**: Ensure `DISCORD_TOKEN` in `.env` is correct and not expired
- **Verify intents**: Enable MESSAGE CONTENT INTENT, PRESENCE INTENT, and SERVER MEMBERS INTENT in Discord Developer Portal
- **Check bot permissions**: Bot must be invited to at least one server
- **Review logs**: Check container logs with `docker-compose logs discord-mcp-http`

### Health check failing
- **Wait for bot ready**: Bot needs 10-30 seconds to connect to Discord gateway
- **Check network**: Ensure Discord API (discord.com) is accessible
- **Verify token format**: Token should be a long string without quotes or extra spaces

### Container won't start
- **Check .env file**: Must exist with valid `DISCORD_TOKEN`
- **Port conflict**: Ensure port 8080 is not in use by another service
- **Docker issues**: Try `docker-compose down -v` then rebuild

### Tests failing
- **Invalid token**: Some tests require real Discord connection
- **Rate limiting**: Discord may throttle API calls during rapid testing
- **Missing test server**: Set `TEST_GUILD_ID` and `TEST_CHANNEL_ID` environment variables for full E2E tests

## Operating Modes

### HTTP Mode (Port 8080)
Best for webhooks, external integrations, and testing:
```bash
docker-compose up discord-mcp-http
```

### stdio Mode
Best for Claude Desktop integration:
```bash
docker-compose up discord-mcp-stdio
```

## License

MIT License - see LICENSE file for details.
