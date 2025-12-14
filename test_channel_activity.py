import httpx
import json
import asyncio

async def test_activity():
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

    print("=== Initializing Session ===")
    async with httpx.AsyncClient() as client:
        response = await client.post("http://localhost:8080/mcp", json=init_request, headers=headers)
        print(f"Status: {response.status_code}")
        
        session_id = response.headers.get("Mcp-Session-Id")
        print(f"Session ID: {session_id}")

        if session_id:
            headers["Mcp-Session-Id"] = session_id
            
            # Notify initialized
            notify_request = {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {}
            }
            await client.post("http://localhost:8080/mcp", json=notify_request, headers=headers)
            
            # List tools to verify get_channel_activity exists
            tools_request = {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list",
                "params": {}
            }
            print("\n=== Listing Tools ===")
            response = await client.post("http://localhost:8080/mcp", json=tools_request, headers=headers)
            print(f"Status: {response.status_code}")
            
            response_text = response.text
            tools_response = None
            
            # Parse SSE response
            for line in response_text.splitlines():
                if line.startswith("data: "):
                    try:
                        tools_response = json.loads(line[6:])
                        break
                    except json.JSONDecodeError:
                        pass
            
            if not tools_response:
                try:
                    tools_response = response.json()
                except:
                    print(f"Failed to parse response: {response_text[:100]}...")
                    return
            
            tools = tools_response.get("result", {}).get("tools", [])
            activity_tool = next((t for t in tools if t["name"] == "discord_get_channel_activity"), None)
            
            if activity_tool:
                print("✅ Tool 'discord_get_channel_activity' found!")
                print(json.dumps(activity_tool, indent=2))
            else:
                print("❌ Tool 'discord_get_channel_activity' NOT found!")
                return

            # Call the tool with a dummy server ID
            call_request = {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "discord_get_channel_activity",
                    "arguments": {
                        "server_id": "123456789",
                        "include_threads": True
                    }
                }
            }
            print("\n=== Calling discord_get_channel_activity (Dummy ID) ===")
            response = await client.post("http://localhost:8080/mcp", json=call_request, headers=headers)
            print(f"Status: {response.status_code}")
            
            # Parse SSE response for tool call
            call_response = None
            for line in response.text.splitlines():
                if line.startswith("data: "):
                    try:
                        call_response = json.loads(line[6:])
                        break
                    except:
                        pass
            
            if call_response:
                print("\nParsed Response:")
                print(json.dumps(call_response, indent=2))

if __name__ == "__main__":
    asyncio.run(test_activity())
