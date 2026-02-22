"""
client.py — Minimal MCP Client (Phase 2 learning exercise)

This script plays the role of the "customer" in our restaurant analogy.
It spawns the server as a child process, opens a pipe to talk to it,
and calls the hello tool — exactly what Claude Desktop does automatically.

Flow:
  1. Tell the client HOW to launch the server (command + args)
  2. Spawn it → get back two streams (read from server, write to server)
  3. Wrap streams in a ClientSession → does the MCP handshake automatically
  4. Ask "what tools do you have?" → server replies with its menu
  5. Call a tool → server runs it, sends back the result
"""

import asyncio
from contextlib import AsyncExitStack

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    # AsyncExitStack is a context manager that cleans up all open connections
    # when we're done — like closing all the kitchen windows at end of shift
    stack = AsyncExitStack()

    # StdioServerParameters tells the client how to *spawn* the server.
    # The client will run: `uv run server.py` as a subprocess.
    # The server's stdin/stdout become the communication pipe (the "waiter").
    server_params = StdioServerParameters(
        command="uv",
        args=["run", "server.py"],
    )

    # Spawn the server subprocess and get two async streams:
    #   read  = we read responses FROM the server
    #   write = we send requests TO the server
    read, write = await stack.enter_async_context(stdio_client(server_params))

    # ClientSession wraps the raw streams in the MCP protocol.
    # session.initialize() does the handshake: "hi, I'm a client" / "hi, I'm a server"
    session = await stack.enter_async_context(ClientSession(read, write))
    await session.initialize()

    # --- Step 1: Read the menu ---
    # list_tools() sends a JSON-RPC request; server replies with tool definitions
    tools = await session.list_tools()
    print("Tools available:", [t.name for t in tools.tools])

    # --- Step 2: Place an order ---
    # call_tool() sends the tool name + inputs; server runs the function, returns result
    result = await session.call_tool("hello", {"name": "Nish"})
    print("Result:", result.content[0].text)

    # Close all connections cleanly
    await stack.aclose()


if __name__ == "__main__":
    asyncio.run(main())
