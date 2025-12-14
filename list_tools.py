import httpx
import json
import asyncio

async def list_tools():
    # Initialize session
    init_request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1.0"}
        }
    }

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18"
    }

    async with httpx.AsyncClient() as client:
        response = await client.post("http://localhost:8080/mcp", json=init_request, headers=headers)
        session_id = response.headers.get("Mcp-Session-Id")
        
        if session_id:
            headers["Mcp-Session-Id"] = session_id
            
            # Notify initialized
            notify_request = {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {}
            }
            await client.post("http://localhost:8080/mcp", json=notify_request, headers=headers)
            
            # List tools
            tools_request = {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list",
                "params": {}
            }
            response = await client.post("http://localhost:8080/mcp", json=tools_request, headers=headers)
            
            # Parse SSE
            tools_response = None
            for line in response.text.splitlines():
                if line.startswith("data: "):
                    try:
                        tools_response = json.loads(line[6:])
                        break
                    except:
                        pass
            
            if tools_response:
                tools = tools_response.get("result", {}).get("tools", [])
                print("Available Tools:")
                for tool in tools:
                    print(f"- {tool['name']}")
                    if tool['name'] == 'discord_send_message':
                        print(json.dumps(tool, indent=2))

if __name__ == "__main__":
    asyncio.run(list_tools())
