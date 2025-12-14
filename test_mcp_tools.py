import httpx
import json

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
response = httpx.post("http://localhost:8080/mcp", json=init_request, headers=headers)
print(f"Status: {response.status_code}")
print(f"Response: {response.text}")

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
    print("\n=== Sending Initialized Notification ===")
    response = httpx.post("http://localhost:8080/mcp", json=notify_request, headers=headers)
    print(f"Status: {response.status_code}")
    
    # List tools
    tools_request = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/list",
        "params": {}
    }
    print("\n=== Listing Tools ===")
    response = httpx.post("http://localhost:8080/mcp", json=tools_request, headers=headers)
    print(f"Status: {response.status_code}")
    response_text = response.text
    print(f"Raw Response:\n{response_text[:500]}")
    
    # Parse SSE format
    if response_text.startswith("event: message"):
        lines = response_text.split("\n")
        for line in lines:
            if line.startswith("data: "):
                tools_data = json.loads(line[6:])
                break
    else:
        tools_data = response.json()
    
    print(f"\nTools Response: {json.dumps(tools_data, indent=2)}")
    
    # Check if tools have disabled property
    if "result" in tools_data and "tools" in tools_data["result"]:
        print(f"\n=== Tool Details ===")
        for tool in tools_data["result"]["tools"]:
            print(f"Tool: {tool.get('name')}")
            print(f"  Has 'disabled' field: {'disabled' in tool}")
            print(f"  Keys: {list(tool.keys())}")
            if len(tools_data["result"]["tools"]) > 3:
                print("  ... (showing first tool only)")
                break
    
    # Call list_servers tool
    print("\n=== Calling list_servers Tool ===")
    call_request = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {
            "name": "list_servers",
            "arguments": {}
        }
    }
    response = httpx.post("http://localhost:8080/mcp", json=call_request, headers=headers)
    print(f"Status: {response.status_code}")
    response_text = response.text
    
    # Parse SSE format
    if response_text.startswith("event: message"):
        lines = response_text.split("\n")
        for line in lines:
            if line.startswith("data: "):
                call_data = json.loads(line[6:])
                break
    else:
        call_data = response.json()
    
    print(f"\nlist_servers Result:")
    if "result" in call_data:
        print(json.dumps(call_data["result"], indent=2))
    elif "error" in call_data:
        print(f"ERROR: {json.dumps(call_data['error'], indent=2)}")
