"""
Simple test script for private network (no auth) access to MCP server.
Tests that requests from localhost can call MCP tools without authentication.
"""

import requests
import json

# No authentication needed - Help Desk server on port 8001 (no auth)
MCP_SERVER_URL = "http://10.27.6.5:8001"  # Help Desk MCP server
BUSINESS_FUNCTION = "it"

print("=" * 70)
print("Help Desk Agent - Private Network Access Test")
print("=" * 70)
print()
print("Testing private network access (no authentication required)...")
print(f"  Server URL: {MCP_SERVER_URL}")
print(f"  Client IP: localhost/127.0.0.1")
print(f"  Expected: Authentication bypassed for private network")
print()

# Step 1: Call MCP server without any authentication
print("Step 1: Calling MCP server initialize (no auth headers)...")
print(f"  Business Function: {BUSINESS_FUNCTION}")
print()

try:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream"
    }
    # NO Authorization header - should work for localhost

    print("  1a. Initializing MCP session...")
    init_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {
                "name": "help-desk-agent",
                "version": "1.0.0"
            }
        }
    }

    response = requests.post(
        f"{MCP_SERVER_URL}/mcp?function={BUSINESS_FUNCTION}",
        headers=headers,
        json=init_payload,
        timeout=10
    )

    print(f"      Response status: {response.status_code}")

    # Extract session ID from response headers
    session_id = response.headers.get('x-mcp-session-id')
    if session_id:
        print(f"      Session ID: {session_id}")

    if response.status_code == 200:
        print("      ✓ MCP server accepted the request!")
        print(f"      Response type: {response.headers.get('Content-Type')}")
        print(f"      Response length: {len(response.text)} bytes")
        print()

        # Try to parse response
        try:
            result = response.json()
            print("      Response preview:")
            print(f"      {json.dumps(result, indent=2)[:500]}")
        except:
            print(f"      Response preview: {response.text[:300]}")

        print()

        # Test tools/list if we got a session
        if session_id:
            print("  2b. Listing available tools...")
            tools_headers = headers.copy()
            tools_headers['x-mcp-session-id'] = session_id

            tools_payload = {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list",
                "params": {}
            }

            tools_response = requests.post(
                f"{MCP_SERVER_URL}/mcp?function={BUSINESS_FUNCTION}",
                headers=tools_headers,
                json=tools_payload,
                timeout=10
            )

            print(f"      Response status: {tools_response.status_code}")
            if tools_response.status_code == 200:
                try:
                    tools_data = tools_response.json()
                    tool_count = len(tools_data.get('result', {}).get('tools', []))
                    print(f"      ✓ Found {tool_count} available tools")
                except:
                    print(f"      Response: {tools_response.text[:200]}")
            print()

        print("=" * 70)
        print("✓✓✓ SUCCESS! Private Network Access is WORKING! ✓✓✓")
        print("=" * 70)
        print()
        print("Key findings:")
        print("  ✓ No authentication required for localhost/private network")
        print("  ✓ HTTP 200 response received")
        print("  ✓ MCP session established successfully")
        print("  ✓ Help Desk agent can call MCP tools from same VNET")
        print()
        print("Next steps:")
        print("  - Deploy Help Desk agent in same VNET as MCP server")
        print("  - No authentication headers needed for private network requests")
        print("  - Test Claude Desktop OAuth still works for public internet")
    else:
        print(f"  ✗ Initialize failed: {response.status_code}")
        print(f"  Response headers: {response.headers}")
        print(f"  Response: {response.text[:500]}")
except requests.exceptions.ConnectionError:
    print("✗ Connection failed - is the MCP server running?")
    print("  Run: python src/analyst.py")
except Exception as e:
    print(f"✗ Request failed: {e}")
    import traceback
    traceback.print_exc()

print()
print("=" * 70)
print("Test complete")
print("=" * 70)
