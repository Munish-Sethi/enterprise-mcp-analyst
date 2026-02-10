# GDEP MCP Analyst Server

A production-ready Model Context Protocol (MCP) server that enables Large Language Models to query enterprise data through natural language, combining files (CSV/Parquet) and SQL Server databases with enterprise-grade security via Azure OAuth 2.0.

## Overview

The GDEP MCP Analyst democratizes data access for business leaders by eliminating the need for SQL knowledge, report building, or waiting for IT. Users simply ask questions in natural language through Claude Desktop, and the MCP server translates those questions into appropriate queries against the organization's data sources—all while maintaining proper authentication, authorization, and business function isolation.

**Key Innovation:** This solution bridges the gap between AI agents and enterprise data by acting as a secure, intelligent data gateway that understands both business context and technical constraints.

---

## Table of Contents

- [Key Features](#key-features)
- [Architecture Evolution](#architecture-evolution)
- [How It Works](#how-it-works)
- [Technology Stack](#technology-stack)
- [Business Function Isolation](#business-function-isolation)
- [Data Catalog System](#data-catalog-system)
- [MCP Tools Exposed](#mcp-tools-exposed)
- [Security Features](#security-features)
- [Performance Characteristics](#performance-characteristics)
- [Deployment Options](#deployment-options)
- [Getting Started](#getting-started)
- [Azure Setup Requirements](#azure-setup-requirements)
- [Development Setup](#development-setup)
- [Contribution Policy](#contribution-policy)
- [References](#references)

---

## Key Features

### 🔐 Enterprise Security
- **Azure OAuth 2.0 Authentication**: Seamless integration with Azure Entra ID (formerly Azure AD) for enterprise SSO
- **Business Function Isolation**: Automatic data segregation for IT, HR, and Finance functions
- **JWT Token Validation**: Signed tokens with Azure Key Vault integration
- **Audit Logging**: Complete activity tracking with user identity

### 📊 Hybrid Data Access
- **File-Based Data**: Query CSV, Parquet, and tab-delimited TXT files with high performance via Polars
- **Database Integration**: Direct SQL Server connectivity with connection pooling
- **Unified Interface**: Single MCP server exposes 9 tools for comprehensive data operations
- **SAP Support**: Automatic delimiter detection for SAP exports (semicolon vs comma)

### 🏢 Multi-Tenant Architecture
- **Three Business Functions**: IT, HR, and Finance with isolated data catalogs
- **Function-Specific Routing**: URL-based function selection (`?function=it|hr|fin`)
- **Scalable Design**: Single server supports multiple concurrent users across all functions
- **Containerized Deployment**: Docker-based for Azure Container Instances or Kubernetes

### 📚 Rich Metadata System
- **Comprehensive Data Catalogs**: JSON-based catalogs with business descriptions, column definitions, and query examples
- **Auto-Discovery**: Dynamically detects available files and database tables
- **Semantic Context**: Provides business rules, relationships, and best practices to the LLM
- **Tool Routing**: Tells the LLM exactly which execution tool to use for each dataset

### ⚡ High Performance
- **Polars Processing**: 10-50x faster than Pandas on large datasets
- **Connection Pooling**: Persistent database connections with health checks
- **Concurrent Queries**: Supports 20-50+ simultaneous users
- **Efficient Schema Inference**: Smart type detection for large files

---

## Architecture Evolution

This project has evolved through three major phases, each building on the previous:

### Phase 1: Local CSV/Parquet Analytics (stdio-based)
```
[Claude Desktop] ←→ [stdio] ←→ [analyst.exe] ←→ [Local CSV Files]
```
- **Focus**: Enable business users to query CSV/Parquet files with natural language
- **Deployment**: PyInstaller executable on user PCs
- **Authentication**: None (local file access only)
- **Key Innovation**: Introduction of `get_data_catalog()` tool for business context

### Phase 2: Hybrid File + Database Access (stdio-based)
```
[Claude Desktop] ←→ [stdio] ←→ [analyst.exe] ←→ [Files + SQL Server]
```
- **Focus**: Extend to SQL Server database tables alongside files
- **Deployment**: Still local executables with database credentials
- **Authentication**: Windows or SQL Server authentication
- **Key Innovation**: Catalog-driven tool selection (file vs database queries)

### Phase 3: Enterprise HTTPS Server (Current)
```
[Claude Desktop (Paid)] ←→ [HTTPS/OAuth] ←→ [Azure Container Instance]
                                                    ↓
                                              [FortiGate TLS]
                                                    ↓
                                            [MCP Server + Auth]
                                                    ↓
                               [Business Function Router (IT/HR/FIN)]
                                    ↓              ↓            ↓
                          [IT Data Catalog] [HR Catalog] [FIN Catalog]
                                    ↓              ↓            ↓
                            [Files + Database per Function]
```
- **Focus**: Production-ready, multi-tenant, centrally managed service
- **Deployment**: Containerized in Azure with TLS offloading
- **Authentication**: Azure OAuth 2.0 (Entra ID) with JWT tokens
- **Key Innovations**:
  - Multi-tenant business function isolation
  - Enterprise SSO and audit trails
  - Centralized deployment (zero per-user setup)
  - Claude Desktop HTTPS connector compatibility

---

## How It Works

### High-Level Flow

```
1. User asks question in Claude Desktop
   ↓
2. Claude calls get_data_catalog() via MCP
   ↓
3. MCP server authenticates user (Azure OAuth)
   ↓
4. Middleware extracts business function from URL (?function=it)
   ↓
5. Server returns function-specific data catalog with metadata
   ↓
6. Claude analyzes catalog to understand:
   - Available datasets
   - Source types (file vs database)
   - Columns and business rules
   - Which tool to use
   ↓
7. Claude calls appropriate schema tool:
   - get_schema() for files
   - get_schema_db() for database tables
   ↓
8. Claude generates SQL query based on:
   - User's question
   - Catalog metadata
   - Schema information
   ↓
9. Claude calls appropriate execution tool:
   - execute_polars_sql() for files (uses 'self' syntax)
   - execute_database_query() for database (uses schema.table syntax)
   ↓
10. MCP server validates and executes query
   ↓
11. Results returned to Claude
   ↓
12. Claude formats answer for user
```

### Example Query Workflow

**User Question:** "How many active IT employees do we have?"

1. **Claude calls `get_data_catalog()`**
   - Retrieves metadata for IT business function
   - Identifies `mcp_hr_adp_employee_daily_snapshot` database table
   - Sees `source_type: database` → knows to use database query tool

2. **Claude calls `get_schema_db()`**
   - Gets detailed schema: `Position_Status` column (varchar), `Associate_ID` (int)
   - Understands data types for query construction

3. **Claude calls `execute_database_query()`**
   ```sql
   SELECT COUNT(DISTINCT Associate_ID)
   FROM mcp.hr_adp_employee_daily_snapshot
   WHERE Position_Status = 'Active'
   ```

4. **MCP server validates and executes**
   - Validates business function match in table name
   - Adds TOP clause if needed
   - Returns: `{"count": 2547}`

5. **Claude responds to user**
   - "You currently have 2,547 active IT employees in the system."

---

## Technology Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **MCP Framework** | FastMCP | HTTP server framework with OAuth support |
| **Data Processing** | Polars | High-performance DataFrames (10-50x faster than Pandas) |
| **Database Driver** | pyodbc | SQL Server ODBC connectivity |
| **HTTP Server** | Starlette/Uvicorn | Async HTTP server with middleware support |
| **Authentication** | Azure Entra ID OAuth2 | Enterprise SSO and user identity |
| **Secrets Management** | Azure Key Vault | Secure credential storage and retrieval |
| **Container Runtime** | Docker | Containerized deployment |
| **Cloud Platform** | Azure Container Instances | Scalable container hosting |
| **TLS Termination** | FortiGate/FortiWeb | SSL/TLS offloading and WAF protection |
| **Logging** | Python logging + RotatingFileHandler | Structured logs with rotation |
| **Language** | Python 3.x | Core implementation |

---

## Business Function Isolation

### Architecture

The MCP server supports three business functions, each with completely isolated data access:

| Function | Code | Data Path | Database Tables | Typical Users |
|----------|------|-----------|----------------|---------------|
| **IT** | `it` | `/mnt/azure/mcp/it/` | `mcp.it_*` | CIO, IT Directors, System Admins |
| **HR** | `hr` | `/mnt/azure/mcp/hr/` | `mcp.hr_*` | CHRO, HR Managers, Recruiters |
| **Finance** | `fin` | `/mnt/azure/mcp/fin/` | `mcp.fin_*` | CFO, Finance Directors, Accountants |

### How Isolation Works

1. **URL-Based Routing**: Users connect to different URLs
   ```
   IT:      https://mcp.gdenergyproducts.com/mcp?function=it
   HR:      https://mcp.gdenergyproducts.com/mcp?function=hr
   Finance: https://mcp.gdenergyproducts.com/mcp?function=fin
   ```

2. **Middleware Enforcement**: `BusinessFunctionExtractionMiddleware` intercepts all requests
   - Extracts `function` query parameter
   - Validates against allowed values (`it`, `hr`, `fin`)
   - Stores in async context (thread-safe)
   - All subsequent tool calls inherit this context

3. **Data Segregation**:
   - **File Access**: `get_schema()` and `execute_polars_sql()` validate file paths start with `/mnt/azure/mcp/{function}/`
   - **Database Access**: `get_schema_db()` and `execute_database_query()` validate table names start with `{function}_`
   - **Catalog Loading**: Each function gets its own `data_catalog_{function}.json`

4. **Security Benefits**:
   - IT users cannot see HR employee salaries
   - HR users cannot see Finance budget data
   - Finance users cannot see IT infrastructure details
   - All access attempts logged with user identity

### Data Structure Example

```
/mnt/azure/mcp/
├── it/
│   ├── data_catalog.json          # IT datasets metadata
│   ├── device_inventory.csv       # IT asset data
│   ├── accounts_to_be_deleted.csv # AD cleanup candidates
│   └── licenses.csv               # Office 365 licenses
├── hr/
│   ├── data_catalog.json          # HR datasets metadata
│   ├── idp_hr.csv                 # Master identity data
│   └── terminations.csv           # Employee terminations
└── fin/
    ├── data_catalog.json          # Finance datasets metadata
    ├── sap_gl_snapshot.csv        # SAP General Ledger
    └── budget_allocations.csv     # Budget planning
```

---

## Data Catalog System

### Why Catalogs Are Critical

Schema alone (column names and types) is insufficient for LLMs to generate correct queries. The data catalog provides:

- **Business Context**: What does each dataset represent? Why does it exist?
- **Column Semantics**: What do column names actually mean in business terms?
- **Business Rules**: Constraints like "only include terminated employees older than 90 days"
- **Relationships**: How datasets relate (join keys, dependencies)
- **Query Examples**: Sample queries demonstrating best practices
- **Tool Routing**: Which execution tool to use (`execute_polars_sql` vs `execute_database_query`)
- **Table References**: Syntax to use (`self` for files, `schema.table` for database)

### Catalog Structure

```json
{
  "version": "2.0",
  "last_updated": "2025-02-08",
  "categories": {
    "IT_Operations": {
      "description": "Infrastructure, devices, and IT service management"
    }
  },
  "datasets": {
    "accounts_to_be_deleted": {
      "source_type": "file",
      "query_tool": "execute_polars_sql",
      "table_reference": "self",
      "filename": "accounts_to_be_deleted.csv",
      "category": "IT_Operations",
      "description": "Active Directory accounts eligible for deletion. Contains employees terminated more than 90 days ago.",
      "delimiter": ",",
      "columns": {
        "_note": "Most columns are self-descriptive. Critical columns documented below.",
        "hr_TerminationDate": {
          "description": "Date employee was terminated (from HR system)",
          "data_type": "date",
          "importance": "CRITICAL - Primary filter for deletion eligibility"
        },
        "adds_SamAccountName": {
          "description": "Active Directory username",
          "data_type": "string",
          "importance": "CRITICAL - Primary key"
        }
      },
      "business_rules": [
        "Only includes accounts where termination date > 90 days ago",
        "Excludes service accounts and system accounts",
        "One row per Active Directory account"
      ],
      "common_queries": [
        "How many accounts are pending deletion?",
        "Accounts terminated between two dates",
        "Accounts for specific department or location"
      ],
      "related_datasets": ["idp_hr"],
      "usage_tip": "Use get_schema(file_location='/mnt/azure/mcp/it/accounts_to_be_deleted.csv') to see all available columns.",
      "example_query": "SELECT COUNT(*) FROM self WHERE hr_TerminationDate < '2025-07-01'"
    },
    "mcp_hr_adp_employee_daily_snapshot": {
      "source_type": "database",
      "query_tool": "execute_database_query",
      "table_reference": "mcp.hr_adp_employee_daily_snapshot",
      "database_schema": "mcp",
      "database_table": "hr_adp_employee_daily_snapshot",
      "category": "HR_Analytics",
      "description": "Daily snapshot of all employee data from ADP HR system. Denormalized for analytics performance.",
      "source_system": "ADP Workforce Now",
      "update_frequency": "Daily at 6 AM UTC",
      "columns": {
        "_note": "Comprehensive employee attributes. Document only critical/non-obvious columns.",
        "Associate_ID": {
          "description": "Unique ADP employee identifier",
          "data_type": "integer",
          "importance": "CRITICAL - Primary key"
        },
        "Position_Status": {
          "description": "Employment status",
          "data_type": "varchar(50)",
          "possible_values": ["Active", "Terminated", "Leave of Absence"],
          "importance": "CRITICAL - Primary filter for active employees"
        }
      },
      "business_rules": [
        "Includes ALL employees (active and terminated)",
        "Snapshot taken daily, reflects previous day's data",
        "One row per employee (not historical - current snapshot only)"
      ],
      "common_queries": [
        "Count of active employees",
        "Employee tenure calculations using Hire_Date",
        "Department headcount summaries"
      ],
      "related_datasets": ["idp_hr"],
      "usage_tip": "Use get_schema_db(schema_name='mcp', table_name='hr_adp_employee_daily_snapshot') for complete column list.",
      "example_query": "SELECT COUNT(*) FROM mcp.hr_adp_employee_daily_snapshot WHERE Position_Status = 'Active'"
    }
  }
}
```

### Auto-Discovery Feature

The `get_data_catalog()` tool implements **hybrid catalog generation**:

1. **Load JSON metadata** from `data_catalog_{function}.json` if exists
2. **Auto-discover files** via glob patterns (`*.csv`, `*.parquet`)
3. **Auto-discover database tables** via SQL Server `INFORMATION_SCHEMA`
4. **Merge metadata + discovery**:
   - Files/tables in JSON get full metadata
   - Files/tables on disk but not in JSON get minimal auto-discovered metadata
   - Files/tables in JSON but not on disk are excluded
5. **Return unified catalog** to LLM

**Benefits:**
- Works even without catalog JSON (graceful degradation)
- New files automatically detected
- Catalog JSON focuses on important metadata, not exhaustive documentation

---

## MCP Tools Exposed

The server exposes 9 MCP tools for comprehensive data operations:

### 1. `get_connection_info()`
**Purpose**: Verify data source availability and connection health

**Returns**:
```json
{
  "business_function": "it",
  "file_sources": {
    "enabled": true,
    "pattern": "/mnt/azure/mcp/it/*.csv",
    "available_files": ["device_inventory.csv", "licenses.csv"]
  },
  "database_sources": {
    "enabled": true,
    "server": "10.27.18.5,61002",
    "database": "ADP_AD_AAD",
    "status": "connected",
    "available_objects": [
      {"schema": "mcp", "table": "it_employees"}
    ]
  }
}
```

**Use Case**: Troubleshooting connectivity issues, onboarding new users

---

### 2. `get_data_catalog()`
**Purpose**: Return complete metadata about all available datasets

**Returns**: Full JSON catalog with:
- `source_type`: `file` or `database`
- `query_tool`: Which execution tool to use
- `table_reference`: Syntax to use in queries
- Business descriptions, column definitions, rules, examples

**Use Case**: **ALWAYS CALL FIRST** before answering any data question

---

### 3. `get_files_list()` (Legacy)
**Purpose**: List available CSV/Parquet files

**Returns**: Newline-separated file paths

**Note**: Superseded by `get_data_catalog()`, kept for backwards compatibility

---

### 4. `get_database_tables()` (Legacy)
**Purpose**: List available SQL Server tables

**Returns**: Newline-separated `schema.table` names

**Note**: Superseded by `get_data_catalog()`, kept for backwards compatibility

---

### 5. `get_schema(file_location, file_type)`
**Purpose**: Get technical schema (column names and types) for a CSV/Parquet file

**Parameters**:
- `file_location`: Absolute file path
- `file_type`: `csv` or `parquet`

**Returns**:
```json
[{
  "Associate_ID": "Int64",
  "Position_Status": "Utf8",
  "Hire_Date": "Date"
}]
```

**Security**: Validates file path is within business function folder

---

### 6. `get_schema_db(schema_name, table_name)`
**Purpose**: Get detailed schema for a SQL Server table

**Parameters**:
- `schema_name`: Database schema (e.g., `mcp`)
- `table_name`: Table name (must start with business function prefix)

**Returns**:
```json
[{
  "Associate_ID": {
    "data_type": "int",
    "nullable": false,
    "is_primary_key": true,
    "default": null
  },
  "Position_Status": {
    "data_type": "varchar(50)",
    "nullable": true,
    "is_primary_key": false,
    "default": null
  }
}]
```

**Security**: Validates table name matches business function

---

### 7. `execute_polars_sql(file_locations, query, file_type)`
**Purpose**: Execute Polars SQL queries on CSV/Parquet files

**Parameters**:
- `file_locations`: List of file paths
- `query`: Polars SQL query (MUST use `self` as table name)
- `file_type`: `csv` or `parquet`

**Example**:
```python
execute_polars_sql(
    file_locations=["/mnt/azure/mcp/it/devices.csv"],
    query="SELECT COUNT(*) FROM self WHERE OS = 'Windows 11'"
)
```

**Returns**: List of dictionaries (query results)

**Validation**:
- Rejects queries with `schema.table` syntax (wrong tool)
- Requires `self` as table name
- Validates file paths within business function

---

### 8. `execute_database_query(query, max_rows)`
**Purpose**: Execute T-SQL queries on SQL Server database

**Parameters**:
- `query`: T-SQL query (MUST use `schema.table` format)
- `max_rows`: Limit result size (default: 1000, 0 = unlimited)

**Example**:
```python
execute_database_query(
    query="SELECT COUNT(*) FROM mcp.hr_adp_employee_daily_snapshot WHERE Position_Status = 'Active'",
    max_rows=1000
)
```

**Returns**: List of dictionaries (query results)

**Validation**:
- Rejects queries with `self` syntax (wrong tool)
- Requires `schema.table` format
- Validates table name matches business function
- Automatically adds `TOP` clause if not present

---

### 9. `get_user_info()`
**Purpose**: Return authenticated user's Azure identity information

**Returns**:
```json
{
  "email": "john.doe@company.com",
  "name": "John Doe",
  "oid": "12345678-90ab-cdef-1234-567890abcdef"
}
```

**Use Case**: Audit logging, per-user authorization, personalized responses

---

## Security Features

### Authentication & Authorization
- ✅ **Azure OAuth 2.0 (Entra ID)**: Enterprise SSO with JWT tokens
- ✅ **Token Validation**: Cryptographic signature verification
- ✅ **User Context**: Email, name, and object ID extracted from tokens
- ✅ **Audit Logging**: All tool calls logged with user identity
- ✅ **Business Function Isolation**: URL-based routing enforced by middleware

### Data Protection
- ✅ **TLS in Transit**: All external traffic encrypted (HTTPS)
- ✅ **Path Validation**: Prevents directory traversal attacks
- ✅ **Query Validation**: Detects and blocks wrong tool usage
- ✅ **Result Limiting**: Default max_rows prevents excessive data exfiltration
- ✅ **No Data Persistence**: Query results not stored by MCP server

### Secrets Management
- ✅ **Azure Key Vault**: All credentials stored securely
- ✅ **No Hardcoded Secrets**: Injected at runtime via environment variables
- ✅ **Least Privilege**: Service principals with minimal required permissions
- ✅ **Secret Rotation**: Automated via Key Vault policies

### Network Security
- ✅ **TLS Offloading**: FortiGate terminates SSL/TLS
- ✅ **Web Application Firewall**: FortiWeb blocks common attacks
- ✅ **Internal Database**: SQL Server not exposed to public internet
- ✅ **VNet Integration**: Container runs in private Azure virtual network

### Logging & Monitoring
- ✅ **Structured Logging**: JSON-formatted logs with context
- ✅ **Log Rotation**: 10MB per file, 5 backup files
- ✅ **Audit Trail**: User, timestamp, tool, query, result count
- ✅ **Error Tracking**: Full stack traces for debugging

---

## Performance Characteristics

### File Queries (Polars)
- **1 million rows**: ~1-2 seconds
- **10 million rows**: ~5-10 seconds
- **Memory usage**: ~50-500MB per query (depends on dataset size)
- **Concurrent users**: 20-50 simultaneous queries

### Database Queries (SQL Server)
- **Simple SELECT**: <100ms
- **Complex joins**: 1-5 seconds
- **Performance**: Limited by database, not MCP server
- **Connection pooling**: Reuses connections across requests

### Scaling Recommendations
- **Small deployment (1-10 users)**: 2 CPU, 4GB RAM
- **Medium deployment (10-50 users)**: 4 CPU, 8GB RAM
- **Large deployment (50+ users)**: Horizontal scaling with load balancer

---

## Deployment Options

### Option 1: Azure Container Instances (Current)
- **Best for**: Production deployments, 10-50 users
- **Benefits**: Simple, managed, auto-scaling
- **Configuration**: See [Dockerfile](./Dockerfile)

### Option 2: Azure Kubernetes Service (AKS)
- **Best for**: Large scale (50+ users), high availability
- **Benefits**: Auto-scaling, rolling updates, load balancing
- **Configuration**: Requires Kubernetes manifests

### Option 3: Windows Executable (Legacy)
- **Best for**: Single-user, local development
- **Benefits**: No cloud costs, simple deployment
- **Configuration**: PyInstaller packaging
- **Limitations**: No multi-user, no OAuth, manual updates

---

## Getting Started

### Prerequisites
1. **Azure Subscription** with:
   - Azure Container Instances or AKS
   - Azure Key Vault
   - Azure Entra ID (for OAuth)
2. **SQL Server** (on-premises or Azure SQL)
3. **Claude Desktop** (paid tier for HTTPS connectors)
4. **Data Sources**: CSV/Parquet files and/or SQL Server database

### Quick Start (User)
1. Open Claude Desktop
2. Go to **File → Settings → Connector → Add Connector**
3. Enter URL: `https://mcp.gdenergyproducts.com/mcp?function=it`
4. Click **Connect** and authenticate via Azure
5. Start asking questions!

### Example Questions
- "How many Windows devices do we have in inventory?"
- "Show me employees terminated in the last 90 days"
- "What's our Office 365 license utilization by SKU?"
- "Calculate average employee tenure by department"

---

## Azure Setup Requirements

### 1. Azure Entra App Registration
1. Create new app registration in Azure Portal
2. Set OAuth version to **2.0** in manifest: `"accessTokenAcceptedVersion": 2`
3. Configure redirect URIs:
   ```
   https://mcp.gdenergyproducts.com/oauth/callback
   https://claude.ai/api/mcp/auth_callback
   ```
4. Add API permissions: `User.Read`, `email`, `profile`, `openid`
5. Create client secret
6. Expose API with scope: `access_as_user`

### 2. Azure Key Vault Setup
Store these secrets:
- `mcp-authentication-clientid`: OAuth client ID
- `mcp-authentication-clientsecret`: OAuth client secret
- `mcp-sql-conn-string`: SQL Server connection string

### 3. Container Environment Variables
```bash
application_interface_clientid=<service-principal-id>
application_interface_clientsecret=<service-principal-secret>
application_interface_tenantid=<tenant-id>
```

### 4. Data Preparation
- Place CSV/Parquet files in `/mnt/azure/mcp/{function}/`
- Create `data_catalog_{function}.json` for each business function
- Configure SQL Server views with naming: `{function}_tablename`

---

## Development Setup: Debugging & Cloudflare Tunnel

This guide explains how to set up a temporary public endpoint for the MCP Analyst server using Cloudflare Tunnel, update all required configuration locations, and debug the server in VS Code. Each step includes the reasoning behind it to ensure clarity and reproducibility.

### Step 1: Install Cloudflare Tunnel (cloudflared)

**Why:** Cloudflare Tunnel allows you to expose your local MCP server to the internet with a temporary, secure public URL. This is essential for testing integrations (e.g., Azure, Entra ID) that require a public callback/redirect URL.

**Command:**

```bash
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared
```

> This single command downloads and makes the binary executable. Run it in your devcontainer terminal if cloudflared is not already installed.

### Step 2: Start a Temporary Tunnel

**Why:** This exposes your local server (usually running on http://localhost:8000) to the internet, providing a temporary public URL for external services to reach your dev environment.

**Command:**

```bash
cloudflared tunnel --url http://localhost:8000
```

**Result:**
You will receive a temporary public URL (e.g., `https://random-string.trycloudflare.com`).

### Step 3: Update All References to the Tunnel URL

**Why:** The MCP server, local config, and Azure/Entra application must all reference the same public URL for authentication and API callbacks to work.

Update the new tunnel URL in these three places:

#### 1. In `src/analyst.py` (AzureProvider base_url)

Replace the value of `base_url` in the `AzureProvider` section:

```python
azure_auth = AzureProvider(
    client_id=AZURE_CONFIDENTIAL_APP_ID,
    client_secret=AZURE_CONFIDENTIAL_SECRET,
    tenant_id="00b1a755-0b06-4d05-9a59-259ebf7f9e00",
    base_url="<NEW_TUNNEL_URL>",  # <-- Replace this
    required_scopes=["access_as_user"]
)
```

#### 2. In your local `mcp.json` file

Update the `url` for `gdep-mcp-analyst-server`:

```json
"gdep-mcp-analyst-server": {
    "url": "<NEW_TUNNEL_URL>/mcp?function=it",
    "type": "http"
}
```

#### 3. In the Entra (Azure AD) Application Redirect URIs

Update the Redirect URI in the Azure portal for your Entra application:

```
<NEW_TUNNEL_URL>/auth/callback
```

> Only the base URL changes; keep `/auth/callback` as the path.

### Step 4: Run and Debug the MCP Server in VS Code

**Why:** Running from VS Code (instead of the terminal) enables breakpoints and interactive debugging, which is essential for development and troubleshooting.

**How:**
1. Open `src/analyst.py` in VS Code.
2. Set breakpoints as needed.
3. Use the VS Code Run/Debug feature to start the server.

> You can also run `python src/analyst.py` from the terminal, but this will not allow debugging in VS Code.

### Step 5: Start the MCP Server via VS Code MCP Extension (if available)

**Why:** This provides a convenient UI to manage and monitor MCP servers.

**How:**
1. Open the `mcp.json` file.
2. Use the MCP extension UI (e.g., `>MCP: List Servers`) to select and start the appropriate server.

### Step 6: Use GitHub Copilot Chat in Agent Mode

**Why:** Agent mode allows you to interact with the MCP server using natural language, leveraging breakpoints for live debugging.

**How:**
1. Open GitHub Copilot Chat in VS Code.
2. Ensure it is in Agent mode.
3. Ask your questions or test queries.

> With breakpoints set in `analyst.py`, you can now debug requests as they are processed by the MCP server.

---

**Summary:**
This workflow enables secure, public access to your local MCP server for integration testing, while providing a robust debugging environment in VS Code. Always update all references to the tunnel URL after starting a new Cloudflare tunnel.

---

## ⚠️ Contribution Policy

**This repository is not accepting contributions.** This project is shared publicly for reference and educational purposes only. Please see [CONTRIBUTING.md](CONTRIBUTING.md) for more details.

If you find this code useful, you're welcome to:
- Fork the repository for your own use (subject to license terms)
- Use the code in your own projects (subject to license terms)
- Learn from the implementation

---

## References

### Inspiration & Credits
- [mcp-analyst](https://github.com/unravel-team/mcp-analyst) – Original codebase and inspiration
- [FastMCP](https://github.com/jlowin/fastmcp) – MCP server framework with OAuth support
- [Polars](https://pola.rs/) – High-performance DataFrame library
- [Claude Desktop](https://claude.ai/) – LLM client with MCP connector support
- [PyInstaller](https://pyinstaller.org/) – Python to executable packaging
- [pyodbc](https://github.com/mkleehammer/pyodbc) – SQL Server connectivity

---

## License

See [LICENSE](LICENSE) for details. This project uses the MIT License.

---

**Built with ❤️ for empowering business leaders with self-service data analytics**
