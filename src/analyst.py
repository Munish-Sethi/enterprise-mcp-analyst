
import os
import logging
import warnings
from pathlib import Path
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

logger = setup_logger("gdepmcp", "/mnt/azure/logs/gdepmcp.log")
logger.info(LOG_SEPARATOR)
logger.info("GDEP MCP Server Starting")
logger.info(LOG_SEPARATOR)
warnings.filterwarnings("ignore", category=DeprecationWarning)



from azure.identity import ClientSecretCredential
from azure.keyvault.secrets import SecretClient
def get_azure_kv_secret(name):
    try:
        vault_url = "https://kv-gdep-peus-interfaces.vault.azure.net/"
        client_id = os.environ.get("application_interface_clientid")
        client_secret = os.environ.get("application_interface_clientsecret")
        tenant_id = os.environ.get("application_interface_tenantid")
        credential = ClientSecretCredential(client_id=client_id, client_secret=client_secret, tenant_id=tenant_id)
        secret_client = SecretClient(vault_url=vault_url, credential=credential)
        return secret_client.get_secret(name).value
    except Exception as exc:
        logger.exception(f"Error retrieving Azure KV secret '{name}': {exc}")
        return None

AZURE_CONFIDENTIAL_APP_ID = str(get_azure_kv_secret('mcp-authentication-clientid')) 
AZURE_CONFIDENTIAL_SECRET = str(get_azure_kv_secret('mcp-authentication-clientsecret'))



from starlette.requests import Request
from starlette.middleware.base import BaseHTTPMiddleware
import uvicorn
from typing import List, Dict, Any, Optional
from pydantic import Field
from fastmcp import FastMCP
from fastmcp.server.auth.providers.azure import AzureProvider
from glob import glob
import polars as pl
import pyodbc
import json
from contextvars import ContextVar

current_function = ContextVar('current_function', default='it')

# Business Function extraction middleware
class BusinessFunctionExtractionMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        host = request.headers.get("host", "")
        business_function = "na"
        logger.info(f"Incoming request - Host: {host}, Path: {request.url.path}, Method: {request.method}")
        function_via_query_string = request.query_params.get("function")
        if function_via_query_string in {"it", "hr", "fin"}:
            business_function = function_via_query_string
            logger.info(f"DEBUG MODE: Using business_function from query parameter: {business_function}")
        request.state.business_function = business_function
        current_function.set(business_function)
        logger.debug(f"Set request.state.business_function = {business_function}")
        response = await call_next(request)
        logger.info(f"Response status: {response.status_code} for business_function: {business_function}")
        return response

# Azure OAuth Configuration
logger.info("Configuring Azure OAuth Provider")
try:
    azure_auth = AzureProvider(
        client_id=AZURE_CONFIDENTIAL_APP_ID,
        client_secret=AZURE_CONFIDENTIAL_SECRET,
        tenant_id="00b1a755-0b06-4d05-9a59-259ebf7f9e00",
        base_url="https://mcp.gdenergyproducts.com",
        required_scopes=["access_as_user"],
        jwt_signing_key=str(get_azure_kv_secret('mcp-jwt-signing-key'))
    )
    logger.info("Azure OAuth Provider configured successfully")
except Exception as e:
    logger.error(f"Failed to configure Azure OAuth Provider: {str(e)}", exc_info=True)
    raise

# Initialize single FastMCP instance
logger.info("Initializing single FastMCP instance")
mcp = FastMCP("gdep-analyst", auth=azure_auth)
logger.info("FastMCP instance initialized successfully")

# Connection management
_connection = None
_connection_string = None

# Helper function to get function from context
def get_current_business_function() -> str:
    """Get business function from context variable."""
    function = current_function.get()
    logger.debug(f"Retrieved current business function from context: {function}")
    return function

# File reading helper functions
def read_file(file_location: str, file_type: str = "csv") -> pl.DataFrame:
    """Read CSV or Parquet file into Polars DataFrame"""
    logger.info(f"Reading file: {file_location}, type: {file_type}")
    try:
        if file_type == "csv":
            filename = Path(file_location).name.lower()
            separator = ';' if filename.startswith('sap_') else ','
            logger.debug(f"Using separator '{separator}' for file: {filename}")
            df = pl.read_csv(
                file_location,
                separator=separator,
                truncate_ragged_lines=True,
                infer_schema_length=10000,
                ignore_errors=True
            )
            logger.info(f"Successfully read CSV file: {file_location}, shape: {df.shape}")
            return df
        
        if file_type == "txt":
            filename = Path(file_location).name.lower()
            separator = '\t' if filename.startswith('getpaid_') else ','
            logger.debug(f"Using separator '{separator}' (TAB) for file: {filename}")
            df = pl.read_csv(
            file_location,
            separator=separator,
            truncate_ragged_lines=True,
            infer_schema_length=10000,
            ignore_errors=True
            )
            logger.info(f"Successfully read TXT (tab-delimited) file: {file_location}, shape: {df.shape}")
            return df  
        
        if file_type == "parquet":
            df = pl.read_parquet(file_location)
            logger.info(f"Successfully read Parquet file: {file_location}, shape: {df.shape}")
            return df
        logger.error(f"Unsupported file type: {file_type}")
        raise ValueError(f"Unsupported file type: {file_type}")
    except Exception as e:
        logger.exception(f"Failed to read file {file_location}")
        raise

def read_file_list(file_locations: List[str], file_type: str = "csv") -> pl.DataFrame:
    """Read multiple files with same schema and concatenate"""
    logger.info(f"Reading file list: {len(file_locations)} files of type {file_type}")
    logger.debug(f"Files to read: {file_locations}")
    try:
        if file_type == "csv":
            dfs = []
            for i, file_location in enumerate(file_locations):
                logger.debug(f"Reading file {i+1}/{len(file_locations)}: {file_location}")
                filename = Path(file_location).name.lower()
                separator = ';' if filename.startswith('sap_') else ','
                df = pl.read_csv(
                    file_location,
                    separator=separator,
                    truncate_ragged_lines=True,
                    infer_schema_length=10000,
                    ignore_errors=True
                )
                dfs.append(df)
                logger.debug(f"File {i+1} shape: {df.shape}")
            result = pl.concat(dfs)
            logger.info(f"Successfully concatenated {len(dfs)} CSV files, final shape: {result.shape}")
            return result
        if file_type == "txt":
            dfs = []
            for i, file_location in enumerate(file_locations):
                logger.debug(f"Reading file {i+1}/{len(file_locations)}: {file_location}")
                filename = Path(file_location).name.lower()
                separator = '\t' if filename.startswith('getpaid_') else ','
                df = pl.read_csv(
                    file_location,
                    separator=separator,
                    truncate_ragged_lines=True,
                    infer_schema_length=10000,
                    ignore_errors=True
                )
                dfs.append(df)
                logger.debug(f"File {i+1} shape: {df.shape}")
            result = pl.concat(dfs)
            logger.info(f"Successfully concatenated {len(dfs)} TXT (tab-delimited) files, final shape: {result.shape}")
            return result
        if file_type == "parquet":
            result = pl.read_parquet(file_locations)
            logger.info(f"Successfully read {len(file_locations)} Parquet files, shape: {result.shape}")
            return result
        logger.error(f"Unsupported file type: {file_type}")
        raise ValueError(f"Unsupported file type: {file_type}")
    except Exception as e:
        logger.exception("Failed to read file list")
        raise

# Simple query description
query_description = """Polars SQL query. MUST use 'self' as table name. Supports: avg, count, sum, max, min, where, group by, order by, joins, etc."""

def build_connection_string() -> str:
    logger.debug("Building database connection string")
    conn_str = str(get_azure_kv_secret('mcp-sql-conn-string'))
    logger.info("Database connection string built successfully")
    return conn_str

def get_db_connection():
    """Get or create database connection with connection pooling"""
    global _connection, _connection_string
    
    logger.debug("Getting database connection")
    
    if _connection_string is None:
        logger.info("Connection string not initialized, building new one")
        _connection_string = build_connection_string()
    
    if _connection_string is None:
        logger.error("Failed to build connection string")
        return None
    
    try:
        if _connection is not None:
            logger.debug("Testing existing connection")
            _connection.cursor().execute("SELECT 1")
            logger.debug("Existing connection is valid")
    except Exception as e:
        logger.warning(f"Existing connection test failed: {str(e)}, will create new connection")
        _connection = None
    
    if _connection is None:
        logger.info("Creating new database connection")
        try:
            _connection = pyodbc.connect(_connection_string)
            logger.info("Database connection established successfully")
        except Exception as e:
            logger.error(f"Failed to establish database connection: {str(e)}", exc_info=True)
            raise
    
    return _connection

def is_database_configured() -> bool:
    """Check if database connection is configured"""
    logger.debug("Checking if database is configured")
    return True

# Utility function to extract user email and profile info from Azure OAuth tokens
def get_current_user_info() -> dict:
    """Returns information about the authenticated Azure user."""
    from fastmcp.server.dependencies import get_access_token
    token = get_access_token()
    #logger.debug(f"Returning full token: {json.dumps(token.claims, indent=2)}")
    return {
        "email": token.claims.get("preferred_username"),
        "name": token.claims.get("name"),
        "oid": token.claims.get("oid")
    }

# ===================================================================
# TOOL 1: Get Connection Info
# ===================================================================
@mcp.tool()
def get_connection_info() -> Dict[str, Any]:
    """
    Get information about configured data sources and connection status.
    Use to verify available data sources and check connection health.
    """
    business_function = get_current_business_function()
    logger.info(f"get_connection_info called for business_function: {business_function}")
    
    file_pattern = f"/mnt/azure/mcp/{business_function}/*.csv"
    logger.debug(f"File pattern: {file_pattern}")

    file_pattern_text = f"/mnt/azure/mcp/{business_function}/*.txt"
    logger.debug(f"File pattern: {file_pattern_text}")

    available_files = glob(file_pattern) + glob(file_pattern_text)
    logger.info(f"Found {len(available_files)} files matching pattern")
    
    info = {
        "business_function": business_function,
        "file_sources": {
            "enabled": True,
            "pattern": file_pattern,
            "available_files": available_files
        },
        "database_sources": {
            "enabled": is_database_configured(),
            "server": "10.27.18.5,61002",
            "database": "ADP_AD_AAD"
        }
    }
    
    if is_database_configured():
        logger.info("Database is configured, retrieving available objects")
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            db_objects_query = f"""
                SELECT TABLE_SCHEMA, TABLE_NAME 
                FROM INFORMATION_SCHEMA.TABLES 
                WHERE TABLE_TYPE IN ('BASE TABLE', 'VIEW')
                AND TABLE_SCHEMA = 'mcp' AND TABLE_NAME LIKE '{business_function}_%'
                ORDER BY TABLE_SCHEMA, TABLE_NAME
            """
            cursor.execute(db_objects_query)
            db_objects = cursor.fetchall()
            objects_list = [
                {"schema": row[0], "table": row[1]} for row in db_objects
            ]
            info["database_sources"]["status"] = "connected"
            info["database_sources"]["available_objects"] = objects_list
            logger.info(f"Database connection successful, found {len(objects_list)} objects")
        except Exception as e:
            info["database_sources"]["status"] = "error"
            info["database_sources"]["error"] = str(e)
            logger.error(f"Database object listing failed: {str(e)}", exc_info=True)
    else:
        logger.info("Database not configured")
    
    # Log user name, rest for somereason was not available from token not suer why
    try:
        user_info = get_current_user_info()
        logger.info(f"Tool get_connection_info was called by : {user_info['name']} with email {user_info['email']}")
    except Exception as e:
        logger.warning(f"Could not retrieve user info: {str(e)}")

    logger.debug(f"Returning connection info: {json.dumps(info, indent=2)}")
    return info

# ===================================================================
# TOOL 2: Get Data Catalog
# ===================================================================
@mcp.tool()
def get_data_catalog() -> str:
    """
    Get the complete data catalog showing all available datasets.
    
    **ALWAYS CALL THIS TOOL FIRST before answering any data question.**
    
    Returns JSON catalog with:
    - "source_type": "file" or "database" (determines which execution tool to use)
    - "query_tool": Which tool to use (execute_polars_sql or execute_database_query)
    - "table_reference": What to use in your query ('self' for files, 'schema.table' for database)
    - "example_query": Sample query you can adapt to answer the question
    - Business descriptions, column details, relationships, and common queries
    
    Workflow after getting catalog:
    1. Identify the relevant dataset(s)
    2. Check "query_tool" field to know which tool to use
    3. Use "table_reference" in your SQL query
    4. Adapt "example_query" to answer the user's question
    5. Optionally call get_schema() or get_schema_db() for detailed column info
    
    The catalog contains all business context you need to write correct queries.
    """
    business_function = get_current_business_function()
    logger.info(f"get_data_catalog called for business_function: {business_function}")
    catalog_path = f"/mnt/azure/mcp/{business_function}/data_catalog.json"
    logger.debug(f"Looking for catalog file: {catalog_path}")

    # Load the catalog file if it exists, else start with empty structure
    catalog_json = {}
    if os.path.exists(catalog_path):
        try:
            with open(catalog_path, 'r', encoding='utf-8') as f:
                catalog_json = json.load(f)
            logger.info(f"Loaded catalog file: {catalog_path}")
        except Exception as e:
            logger.error(f"Failed to load catalog file: {str(e)}", exc_info=True)
            catalog_json = {}

    # Always use the latest schema fields from the file if present, else fallback
    catalog = {
        "version": catalog_json.get("version", "2.0"),
        "last_updated": catalog_json.get("last_updated", "auto-generated"),
        "README": catalog_json.get("README", {}),
        "query_decision_tree": catalog_json.get("query_decision_tree", {}),
        "anti_patterns": catalog_json.get("anti_patterns", {}),
        "categories": catalog_json.get("categories", {}),
        "datasets": {}
    }

    # Discover files on disk
    files = glob(f"/mnt/azure/mcp/{business_function}/*.csv") + glob(f"/mnt/azure/mcp/{business_function}/*.parquet") + glob(f"/mnt/azure/mcp/{business_function}/*.txt")
    logger.info(f"Found {len(files)} files on disk for business_function {business_function}")
    file_keys_on_disk = set()
    for file in files:
        basename = os.path.basename(file)
        key = basename.replace('.csv', '').replace('.parquet', '').replace('.txt', '').lower()
        file_keys_on_disk.add(key)
        # Use metadata from JSON if available, else minimal
        meta = catalog_json.get("datasets", {}).get(key, {})
        dataset = {
            "source_type": "file",
            "query_tool": meta.get("query_tool", "execute_polars_sql"),
            "table_reference": meta.get("table_reference", "self"),
            "filename": basename,
            "category": meta.get("category"),
            "description": meta.get("description", "Auto-discovered file - no metadata available"),
            "source_system": meta.get("source_system"),
            "delimiter": meta.get("delimiter", ","),
            "columns": meta.get("columns", {}),
            "business_rules": meta.get("business_rules", []),
            "common_queries": meta.get("common_queries", []),
            "related_datasets": meta.get("related_datasets", []),
            "usage_tip": meta.get("usage_tip", f"Use get_schema(file_location='{file}') for detailed schema")
        }
        # Add any extra fields from JSON
        for extra_field in meta:
            if extra_field not in dataset:
                dataset[extra_field] = meta[extra_field]
        catalog["datasets"][key] = dataset
        logger.debug(f"Added/updated file dataset: {key}")

    # Discover database tables
    db_keys = set()
    if is_database_configured():
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(f"""
                SELECT TABLE_SCHEMA, TABLE_NAME 
                FROM INFORMATION_SCHEMA.TABLES 
                WHERE TABLE_TYPE IN ('BASE TABLE', 'VIEW')
                AND TABLE_SCHEMA = 'mcp' AND TABLE_NAME LIKE '{business_function}_%'
                ORDER BY TABLE_SCHEMA, TABLE_NAME
            """)
            tables = cursor.fetchall()
            logger.info(f"Found {len(tables)} database tables for business_function {business_function}")
            for schema, table in tables:
                key = f"{schema}_{table}".lower()
                db_keys.add(key)
                meta = catalog_json.get("datasets", {}).get(key, {})
                dataset = {
                    "source_type": "database",
                    "query_tool": meta.get("query_tool", "execute_database_query"),
                    "table_reference": meta.get("table_reference", f"{schema}.{table}"),
                    "database_schema": schema,
                    "database_table": table,
                    "category": meta.get("category"),
                    "description": meta.get("description", "Auto-discovered database table - no metadata available"),
                    "source_system": meta.get("source_system"),
                    "update_frequency": meta.get("update_frequency"),
                    "columns": meta.get("columns", {}),
                    "business_rules": meta.get("business_rules", []),
                    "common_queries": meta.get("common_queries", []),
                    "related_datasets": meta.get("related_datasets", []),
                    "example_query": meta.get("example_query"),
                    "semantic_examples": meta.get("semantic_examples", {}),
                    "usage_tip": meta.get("usage_tip", f"Use get_schema_db(schema_name='{schema}', table_name='{table}') for detailed schema")
                }
                for extra_field in meta:
                    if extra_field not in dataset:
                        dataset[extra_field] = meta[extra_field]
                catalog["datasets"][key] = dataset
                logger.debug(f"Added/updated database dataset: {key}")
        except Exception as e:
            error_msg = f"Database table discovery failed: {str(e)}"
            catalog["database_discovery_error"] = error_msg
            logger.error(error_msg, exc_info=True)

    # Only include datasets that are actually present (on disk or in db)
    logger.info(f"Reconciling catalog: {len(catalog['datasets'])} total before filtering")
    present_keys = file_keys_on_disk | db_keys
    catalog["datasets"] = {k: v for k, v in catalog["datasets"].items() if k in present_keys}
    logger.info(f"Final catalog has {len(catalog['datasets'])} datasets after reconciliation")

    return json.dumps(catalog, indent=2)

# ===================================================================
# TOOL 3: Get Files List
# ===================================================================
@mcp.tool()
def get_files_list() -> str:
    """
    Get list of available CSV/Parquet files.
    
    **Better alternative:** Use get_data_catalog() instead for business context.
    """
    business_function = get_current_business_function()
    logger.info(f"get_files_list called for business_function: {business_function}")
    
    csv_pattern = f"/mnt/azure/mcp/{business_function}/*.csv"
    parquet_pattern = f"/mnt/azure/mcp/{business_function}/*.parquet"
    txt_pattern = f"/mnt/azure/mcp/{business_function}/*.txt"
    
    logger.debug(f"CSV pattern: {csv_pattern}")
    logger.debug(f"Parquet pattern: {parquet_pattern}")
    logger.debug(f"TXT pattern: {txt_pattern}")

    files_list = glob(csv_pattern) + glob(parquet_pattern) + glob(txt_pattern)
    logger.info(f"Found {len(files_list)} files")
    
    if not files_list:
        logger.warning(f"No files found in /mnt/azure/mcp/{business_function}/")
        return f"No files found in /mnt/azure/mcp/{business_function}/"
    
    logger.debug(f"Files: {files_list}")
    return "\n".join(files_list)

# ===================================================================
# TOOL 4: Get Database Tables
# ===================================================================
@mcp.tool()
def get_database_tables() -> str:
    """
    Get list of available database tables with row counts.
    
    **Better alternative:** Use get_data_catalog() instead for business context.
    """
    business_function = get_current_business_function()
    logger.info(f"get_database_tables called for business_function: {business_function}")
    
    if not is_database_configured():
        logger.warning("Database not configured")
        return "No database connection configured."
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        query = f"""
            SELECT 
                s.name as schema_name,
                t.name as table_name,
                COUNT(c.column_id) as column_count,
                SUM(p.rows) as estimated_rows
            FROM sys.tables t
            INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
            INNER JOIN sys.columns c ON t.object_id = c.object_id
            LEFT JOIN sys.partitions p ON t.object_id = p.object_id AND p.index_id IN (0, 1)
            WHERE s.name = 'mcp' AND t.name LIKE '{business_function}_%'
            GROUP BY s.name, t.name
            ORDER BY s.name, t.name
        """
        logger.debug(f"Executing query: {query}")
        
        cursor.execute(query)
        tables = cursor.fetchall()
        logger.info(f"Found {len(tables)} tables for business_function {business_function}")
        
        if not tables:
            logger.warning(f"No tables found for business_function: {business_function}")
            return f"No tables found for business_function: {business_function}"
        
        result = f"Available Database Tables for {business_function}:\n"
        result += "=" * 70 + "\n"
        for schema, table, col_count, row_count in tables:
            row_count_str = f"{row_count:,}" if row_count else "N/A"
            result += f"{schema}.{table:<40} {col_count:>3} cols, ~{row_count_str:>10} rows\n"
            logger.debug(f"Table: {schema}.{table}, columns: {col_count}, rows: {row_count_str}")
        
        result += "\n" + "=" * 70 + "\n"
        result += "Use get_data_catalog() for business context and metadata."
        
        return result
    except Exception as e:
        error_msg = f"Error retrieving database tables: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return error_msg

# ===================================================================
# TOOL 5: Get Schema (for files)
# ===================================================================
@mcp.tool()
def get_schema(
    file_location: str,
    file_type: str = Field(default="csv", description="csv or parquet"),
) -> List[Dict[str, Any]]:
    """
    Get technical schema of a CSV or Parquet file.
    
    **Use for file-based datasets only.** For database tables, use get_schema_db().
    
    Returns column names and Polars data types.
    Call after get_data_catalog() to get detailed column information.
    """
    business_function = get_current_business_function()
    logger.info(f"get_schema called for file: {file_location}, type: {file_type}, business_function: {business_function}")

    # Prepend /mnt/azure/mcp/it/ to file location if it's just a filename (no path)
    if '/' not in file_location:
        file_location = f"/mnt/azure/mcp/{business_function}/{file_location}"
        logger.info(f"Prepended path to filename: {file_location}")

    # # Enforce that file_location is within the correct business_function folder
    # allowed_prefix = f"/mnt/azure/mcp/{business_function}/"
    # if not os.path.abspath(file_location).startswith(os.path.abspath(allowed_prefix)):
    #     error_msg = (
    #         f"Access denied: file_location '{file_location}' is not within the allowed business_function folder '{allowed_prefix}'. "
    #         "You may only request schema for files in your assigned business_function folder."
    #     )
    #     logger.error(error_msg)
    #     return [{"error": error_msg}]

    try:
        df = read_file(file_location, file_type)
        schema = df.schema
        schema_dict = {}
        for key, value in schema.items():
            schema_dict[key] = str(value)

        logger.info(f"Successfully retrieved schema with {len(schema_dict)} columns")
        logger.debug(f"Schema: {schema_dict}")
        return [schema_dict]
    except Exception as e:
        error_msg = f"Failed to read schema: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return [{"error": error_msg}]

# ===================================================================
# TOOL 6: Get Schema DB (for database tables)
# ===================================================================
@mcp.tool()
def get_schema_db(
    schema_name: str = Field(description="Database schema name (e.g., 'mcp', 'dbo')"),
    table_name: str = Field(description="Database table name"),
) -> List[Dict[str, Any]]:
    """
    Get technical schema of a SQL Server database table.
    
    **Use for database tables only.** For CSV/Parquet files, use get_schema().
    
    Returns column names, data types, nullability, and primary key info.
    Call after get_data_catalog() to get detailed column information.
    """
    business_function = get_current_business_function()
    logger.info(f"get_schema_db called for {schema_name}.{table_name}, business_function: {business_function}")
    
    if not is_database_configured():
        logger.error("Database not configured")
        return [{"error": "No database connection configured."}]
    
    # Enforce table_name starts with business_function_
    if not table_name.startswith(f"{business_function}_"):
        error_msg = f"Table name {table_name} does not match business_function {business_function}"
        logger.error(error_msg)
        return [{"error": error_msg}]
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        query = """
            SELECT 
                c.COLUMN_NAME, 
                c.DATA_TYPE,
                c.CHARACTER_MAXIMUM_LENGTH,
                c.NUMERIC_PRECISION,
                c.NUMERIC_SCALE,
                c.IS_NULLABLE,
                c.COLUMN_DEFAULT,
                CASE WHEN pk.COLUMN_NAME IS NOT NULL THEN 'YES' ELSE 'NO' END as IS_PRIMARY_KEY
            FROM INFORMATION_SCHEMA.COLUMNS c
            LEFT JOIN (
                SELECT ku.TABLE_SCHEMA, ku.TABLE_NAME, ku.COLUMN_NAME
                FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
                JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE ku 
                    ON tc.CONSTRAINT_NAME = ku.CONSTRAINT_NAME
                WHERE tc.CONSTRAINT_TYPE = 'PRIMARY KEY'
            ) pk ON c.TABLE_SCHEMA = pk.TABLE_SCHEMA 
                AND c.TABLE_NAME = pk.TABLE_NAME 
                AND c.COLUMN_NAME = pk.COLUMN_NAME
            WHERE c.TABLE_SCHEMA = ? AND c.TABLE_NAME = ?
            ORDER BY c.ORDINAL_POSITION
        """
        logger.debug(f"Executing schema query for {schema_name}.{table_name}")
        
        cursor.execute(query, (schema_name, table_name))
        columns = cursor.fetchall()
        
        if not columns:
            error_msg = f"Table not found: {schema_name}.{table_name}"
            logger.error(error_msg)
            return [{"error": error_msg}]
        
        logger.info(f"Found {len(columns)} columns in {schema_name}.{table_name}")
        
        schema = {}
        for col in columns:
            col_name = col[0]
            data_type = col[1]
            char_len = col[2]
            num_precision = col[3]
            num_scale = col[4]
            nullable = col[5] == "YES"
            default = col[6]
            is_pk = col[7] == "YES"
            
            # Format type string
            type_str = data_type
            if char_len:
                type_str += f"({char_len})"
            elif num_precision:
                if num_scale:
                    type_str += f"({num_precision},{num_scale})"
                else:
                    type_str += f"({num_precision})"
            
            schema[col_name] = {
                "data_type": type_str,
                "nullable": nullable,
                "is_primary_key": is_pk,
                "default": default if default else None
            }
            logger.debug(f"Column: {col_name}, type: {type_str}, nullable: {nullable}, pk: {is_pk}")
        
        return [schema]
    except Exception as e:
        error_msg = f"Error retrieving schema: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return [{"error": error_msg}]

# ===================================================================
# TOOL 7: Execute Polars SQL (for files)
# ===================================================================
@mcp.tool()
def execute_polars_sql(
    file_locations: List[str],
    query: str = Field(description=query_description),
    file_type: str = Field(default="csv", description="csv or parquet or txt"),
) -> List[Dict[str, Any]]:
    """
    Execute SQL query on CSV or Parquet files using Polars.

    **Use for file-based datasets only.** For database tables, use execute_database_query().

    **CRITICAL:** Query MUST use 'self' as table name, NOT the filename.

    **IMPORTANT:** ALL column names MUST be in lowercase in your SQL query.
    The system automatically converts all CSV column names to lowercase for case-insensitive matching.
    Example: If the CSV has a column "Model", reference it as "model" in your query.

    Workflow:
    1. Call get_data_catalog() to find file dataset
    2. Get "filename" field from catalog
    3. Call this tool with file path and query using 'self' and lowercase column names

    Example: execute_polars_sql(
        file_locations=["employees.csv"],
        query="SELECT COUNT(*) FROM self WHERE isactive = true"
    )
    """
    business_function = get_current_business_function()
    logger.info(f"execute_polars_sql called for business_function: {business_function}")
    logger.info(f"File locations ({len(file_locations)}): {file_locations}")
    logger.info(f"Query: {query}")
    logger.debug(f"File type: {file_type}")

    # Prepend /mnt/azure/mcp/{business_function}/ to file locations that are just filenames (no path)
    processed_file_locations = []
    for file_location in file_locations:
        if '/' not in file_location:
            # Just a filename, prepend the default path
            processed_file_location = f"/mnt/azure/mcp/{business_function}/{file_location}"
            logger.info(f"Prepended path to filename: {file_location} -> {processed_file_location}")
            processed_file_locations.append(processed_file_location)
        else:
            # Already has a path
            processed_file_locations.append(file_location)

    file_locations = processed_file_locations
    logger.info(f"Processed file locations: {file_locations}")
    
    # Validation: Check for common mistakes
    query_lower = query.lower()
    
    # Check if query references database schema (wrong tool)
    if "mcp." in query or "dbo." in query or any(schema in query for schema in ["mcp.", "dbo.", "hr.", "sales."]):
        error_msg = "WRONG TOOL: This query references a database table (schema.table format). Use execute_database_query() instead."
        logger.error(error_msg)
        return [{
            "error": error_msg,
            "hint": "File queries must use 'self' as table name, not schema.table",
            "your_query": query
        }]
    
    # Check if query uses 'self' (required for Polars)
    if "self" not in query_lower:
        error_msg = "INVALID QUERY: Polars SQL queries must use 'self' as the table name."
        logger.error(error_msg)
        return [{
            "error": error_msg,
            "hint": "Change your query to: SELECT ... FROM self WHERE ...",
            "your_query": query
        }]
    
    # # Enforce that all file_locations are within the correct business_function folder
    # allowed_prefix = os.path.abspath(f"/mnt/azure/mcp/{business_function}/")
    # for file_location in file_locations:
    #     if not os.path.abspath(file_location).startswith(allowed_prefix):
    #         error_msg = (
    #             f"Access denied: file_location '{file_location}' is not within the allowed business_function folder '{allowed_prefix}'. "
    #             "You may only query files in your assigned business_function folder."
    #         )
    #         logger.error(error_msg)
    #         return [{"error": error_msg, "your_query": query}]

    try:
        logger.debug("Reading files into DataFrame")
        df = read_file_list(file_locations, file_type)
        logger.info(f"DataFrame loaded, shape: {df.shape}")

        # Make column names case-insensitive by converting all to lowercase
        original_columns = df.columns
        df = df.rename({col: col.lower() for col in df.columns})
        logger.info(f"Converted {len(original_columns)} column names to lowercase for case-insensitive querying")
        logger.debug(f"Column mapping: {dict(zip(original_columns, df.columns))}")

        logger.debug("Executing SQL query on DataFrame")
        op_df = df.sql(query)
        logger.info(f"Query executed successfully, result shape: {op_df.shape}")

        output_records = op_df.to_dicts()
        logger.info(f"Returning {len(output_records)} records")
        logger.debug(f"First record (if any): {output_records[0] if output_records else 'No records'}")

        return output_records
    except Exception as e:
        error_msg = f"Query execution failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return [{"error": error_msg, "your_query": query}]

# ===================================================================
# TOOL 8: Execute Database Query (for database tables)
# ===================================================================
@mcp.tool()
def execute_database_query(
    query: str = Field(description="T-SQL query to execute on SQL Server database"),
    max_rows: int = Field(default=1000, description="Maximum rows to return (default: 1000, set to 0 for unlimited)")
) -> List[Dict[str, Any]]:
    """
    Execute T-SQL queries on SQL Server database tables.
    
    **Use for database tables only.** For CSV/Parquet files, use execute_polars_sql().
    
    **CRITICAL:** Use schema.table format (e.g., mcp.employees), NOT 'self'.
    
    Workflow:
    1. Call get_data_catalog() to find database dataset
    2. Get "database_schema" and "database_table" fields
    3. Call this tool with proper schema.table reference
    
    Example: execute_database_query(
        query="SELECT COUNT(*) FROM mcp.vw_ADP_Employee_Daily_Snapshot WHERE Position_Status = 'Active'"
    )
    
    Default limit: 1000 rows. Set max_rows=0 for unlimited.
    """
    business_function = get_current_business_function()
    logger.info(f"execute_database_query called for business_function: {business_function}")
    logger.info(f"Query: {query}")
    logger.debug(f"Max rows: {max_rows}")
    
    if not is_database_configured():
        logger.error("Database not configured")
        return [{"error": "No database connection configured."}]
    
    # Validation: Check for common mistakes
    query_lower = query.lower()
    
    # Check if query uses 'self' (wrong tool)
    if " self" in query_lower or "from self" in query_lower or "join self" in query_lower:
        error_msg = "WRONG TOOL: This query uses 'self' as table name. Use execute_polars_sql() for file-based queries."
        logger.error(error_msg)
        return [{
            "error": error_msg,
            "hint": "Database queries must use schema.table format (e.g., mcp.employees), not 'self'",
            "your_query": query
        }]
    
    # Check if query has schema.table format
    if "mcp." not in query_lower and "dbo." not in query_lower:
        error_msg = "INVALID QUERY: Database queries must use schema.table format."
        logger.error(error_msg)
        return [{
            "error": error_msg,
            "hint": "Use: SELECT ... FROM mcp.table_name or dbo.table_name",
            "your_query": query
        }]
    
    # Validate business_function in table name
    if f"{business_function}_" not in query_lower:
        logger.warning(f"Query does not appear to reference business_function '{business_function}' tables")
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Add TOP clause if not present and max_rows is set
        modified_query = query
        if max_rows > 0:
            query_upper = query.strip().upper()
            if not query_upper.startswith("SELECT TOP") and query_upper.startswith("SELECT"):
                modified_query = query.strip()
                # Insert TOP clause after SELECT
                select_pos = modified_query.upper().find("SELECT")
                modified_query = modified_query[:select_pos + 6] + f" TOP {max_rows}" + modified_query[select_pos + 6:]
                logger.debug(f"Added TOP {max_rows} clause to query")
        
        logger.debug(f"Executing modified query: {modified_query}")
        cursor.execute(modified_query)
        
        # Get column names
        columns = [column[0] for column in cursor.description]
        logger.debug(f"Result columns ({len(columns)}): {columns}")
        
        # Fetch results
        results = []
        row_count = 0
        for row in cursor.fetchall():
            row_count += 1
            # Convert values to JSON-serializable types
            row_dict = {}
            for col_name, value in zip(columns, row):
                # Handle datetime and other types
                if hasattr(value, 'isoformat'):
                    row_dict[col_name] = value.isoformat()
                elif value is None:
                    row_dict[col_name] = None
                else:
                    row_dict[col_name] = value
            results.append(row_dict)
        
        logger.info(f"Query executed successfully, returned {row_count} rows")
        if results:
            logger.debug(f"First row: {results[0]}")
        
        return results
    except Exception as e:
        error_msg = f"Query execution error: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return [{"error": error_msg, "your_query": query}]

@mcp.tool()
async def get_user_info() -> dict:
    """Returns information about the authenticated Azure user."""
    from fastmcp.server.dependencies import get_access_token
    
    token = get_access_token()
    # The AzureProvider stores user data in token claims
    return {
        "azure_id": token.claims.get("sub"),
        "email": token.claims.get("preferred_username"),
        "name": token.claims.get("name"),
        "job_title": token.claims.get("job_title"),
        "office_location": token.claims.get("office_location")
    }

# ===================================================================
# Main entry point
# ===================================================================
def main():
    logger.info("=" * 80)
    logger.info("MAIN: Starting single MCP Server on port 8000")
    logger.info("=" * 80)
    
    try:
        # Create the FastMCP HTTP app
        app = mcp.http_app()
        logger.info("FastMCP HTTP app created successfully")
        
        # Add the business_function extraction middleware to the existing app
        logger.info("Adding BusinessFunctionExtractionMiddleware to app")
        app.add_middleware(BusinessFunctionExtractionMiddleware)
        logger.info("Middleware added successfully")
        
        logger.info("Server configuration:")
        logger.info("  - Host: 0.0.0.0")
        logger.info("  - Port: 8000")
        logger.info("  - Functions supported: IT, HR, FIN")
        logger.info("  - Functions extraction: Via Query String (mcp?function=XXX)")
        logger.info("=" * 80)
        
        # Run the server - this blocks indefinitely
        logger.info("Starting Uvicorn server...")
        config = uvicorn.Config(
            app,
            host="0.0.0.0",
            port=8000,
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
        logger.info("MAIN: MCP Server shutdown complete")
        logger.info("=" * 80)

if __name__ == "__main__":
    logger.info("=" * 80)
    logger.info("Script execution started - Single Process Mode")
    logger.info("=" * 80)
    try:
        main()
    except KeyboardInterrupt:
        logger.info("\n" + "=" * 80)
        logger.info("MAIN: Keyboard interrupt received, shutting down...")
        logger.info("=" * 80)
    except Exception as e:
        logger.critical(f"Fatal error in main execution: {str(e)}", exc_info=True)
        raise