"""
GDEP MCP Server - Help Desk Agent Instance (No Authentication)
Port: 8001
Purpose: For Help Desk agent running in same VNET - no authentication required

This creates a separate MCP server instance without authentication but shares
all the same tools and logic from analyst.py
"""

import os
import logging
from logging.handlers import RotatingFileHandler

LOG_SEPARATOR = "=" * 80

def setup_logger(name, log_file, level=logging.DEBUG):
    logger = logging.getLogger(name)
    logger.setLevel(level)
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(funcName)s:%(lineno)d - %(message)s")
    if not logger.handlers:
        handler = RotatingFileHandler(log_file, maxBytes=10*1024*1024, backupCount=5)
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
    return logger

logger = setup_logger("gdepmcp-helpdesk", "/mnt/azure/logs/gdephelpdesk.log")
logger.info(LOG_SEPARATOR)
logger.info("GDEP MCP Server (Help Desk - No Auth) Starting")
logger.info(LOG_SEPARATOR)

import uvicorn
from fastmcp import FastMCP

# Import analyst module to reuse business function middleware
import analyst

# Create a NEW FastMCP instance WITHOUT authentication
logger.info("Creating FastMCP instance WITHOUT authentication")
mcp_helpdesk = FastMCP("gdep-analyst-helpdesk")
logger.info("FastMCP instance created (no auth)")

# Copy all tools from analyst.mcp to this instance
# We access the internal _tools dict directly (synchronous access)
logger.info("Registering tools from main analyst module...")
try:
    # Get tools dictionary from analyst's tool manager (direct access to _tools)
    analyst_tools_dict = analyst.mcp._tool_manager._tools
    logger.info(f"Found {len(analyst_tools_dict)} tools to register")

    # Copy each tool to our helpdesk mcp instance
    for tool_name, tool_obj in analyst_tools_dict.items():
        # Add the tool to our helpdesk mcp instance's internal tools dict
        mcp_helpdesk._tool_manager._tools[tool_name] = tool_obj
        logger.debug(f"Registered tool: {tool_name}")

    logger.info(f"Successfully registered {len(mcp_helpdesk._tool_manager._tools)} tools")
except Exception as e:
    logger.error(f"Failed to register tools: {e}", exc_info=True)
    raise

# ===================================================================
# Main entry point
# ===================================================================
def main():
    logger.info("=" * 80)
    logger.info("MAIN: Starting Help Desk MCP Server on port 8001 (NO AUTH)")
    logger.info("=" * 80)

    try:
        # Create the FastMCP HTTP app
        app = mcp_helpdesk.http_app()
        logger.info("FastMCP HTTP app created successfully")

        # Add the business_function extraction middleware from analyst module
        logger.info("Adding BusinessFunctionExtractionMiddleware to app")
        app.add_middleware(analyst.BusinessFunctionExtractionMiddleware)
        logger.info("Middleware added successfully")

        logger.info("Server configuration:")
        logger.info("  - Host: 0.0.0.0")
        logger.info("  - Port: 8001")
        logger.info("  - Authentication: DISABLED (internal VNET access only)")
        logger.info("  - Functions supported: IT, HR, FIN")
        logger.info("  - Functions extraction: Via Query String (mcp?function=XXX)")
        logger.info("=" * 80)
        logger.warning("⚠️  NO AUTHENTICATION - This server should ONLY be accessible from within the VNET!")
        logger.info("=" * 80)

        # Run the server - this blocks indefinitely
        logger.info("Starting Uvicorn server...")
        config = uvicorn.Config(
            app,
            host="0.0.0.0",
            port=8001,
            log_level="info",
            access_log=True,
            # Keep server alive and handle signals properly
            loop="asyncio",
            timeout_keep_alive=75
        )
        server = uvicorn.Server(config)
        server.run()

    except Exception as e:
        logger.critical(f"Failed to start server: {str(e)}", exc_info=True)
        # Re-raise to ensure container exits with error code
        raise
    finally:
        logger.info("=" * 80)
        logger.info("MAIN: Help Desk MCP Server shutdown complete")
        logger.info("=" * 80)

if __name__ == "__main__":
    main()
