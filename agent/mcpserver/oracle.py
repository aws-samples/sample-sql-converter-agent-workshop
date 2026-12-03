import json
import boto3
import oracledb
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.logger import get_logger

logger = get_logger("oracle")
secret_manager = boto3.client("secretsmanager")


def get_db_credentials():
    """
    Get Oracle database credentials from AWS Secrets Manager and IP address from CDK output.

    Returns:
        dict: Database connection credentials including user, password, and IP address

    Raises:
        Exception: If credentials retrieval fails
    """
    secret_response = json.loads(
        secret_manager.get_secret_value(SecretId="oracle-credentials")["SecretString"]
    )
    user = secret_response["username"]
    password = secret_response["password"]

    dsn = oracledb.makedsn(host="localhost", port=1521, service_name="XEPDB1")

    return {
        "user": user,
        "password": password,
        "dsn": dsn,
    }


def _read_dbms_output(cursor):
    """
    Read the lines that DBMS_OUTPUT.PUT_LINE wrote in this session.

    Args:
        cursor: Cursor of the connection where DBMS_OUTPUT was enabled

    Returns:
        list: Output lines (empty if nothing was written or reading fails)
    """
    lines = []
    try:
        line_var = cursor.var(str)
        status_var = cursor.var(int)
        while True:
            cursor.callproc("dbms_output.get_line", (line_var, status_var))
            if status_var.getvalue() != 0:
                break
            lines.append(line_var.getvalue() or "")
    except Exception as e:
        logger.warning(f"Could not read DBMS_OUTPUT: {e}")
    return lines


def execute_query(sql):
    """
    Execute SQL query on Oracle database.

    DBMS_OUTPUT is enabled for the session, so lines written with
    DBMS_OUTPUT.PUT_LINE are returned with the result.

    Args:
        sql (str): SQL query to execute

    Returns:
        list | dict: Query execution results. If DBMS_OUTPUT lines were
        written, {"rows": [...], "dbms_output": [...]}.

    Raises:
        Exception: If query execution fails. DBMS_OUTPUT lines written before
        the error are appended to the message.
    """
    credentials = get_db_credentials()
    connection = None
    cursor = None
    try:
        connection = oracledb.connect(
            user=credentials["user"],
            password=credentials["password"],
            dsn=credentials["dsn"],
        )
        cursor = connection.cursor()
        cursor.callproc("dbms_output.enable", [None])
        cursor.execute(sql)

        # 結果セット取得を安全に試行
        query_result = []
        try:
            response = cursor.fetchall()

            # LOBオブジェクトの処理
            processed_response = []
            for row in response:
                processed_row = []
                for item in row:
                    if hasattr(item, "read"):
                        try:
                            lob_data = item.read()
                            if isinstance(lob_data, bytes):
                                lob_data = lob_data.decode("utf-8", errors="ignore")
                            processed_row.append(lob_data)
                        except Exception as e:
                            logger.error(f"Error reading LOB: {e}")
                            processed_row.append(str(item))
                    else:
                        processed_row.append(item)
                processed_response.append(tuple(processed_row))

            query_result = processed_response

        except Exception:
            # INSERT/UPDATE/DELETE/CREATE/DROP文など結果セットがない場合
            logger.info("Statement executed (no result set to fetch)")
            query_result = []

        output_lines = _read_dbms_output(cursor)

        connection.commit()
        logger.info("Transaction committed")

        if output_lines:
            return {"rows": query_result, "dbms_output": output_lines}
        return query_result

    except Exception as e:
        logger.error(f"Error executing query: {e}")
        output_lines = _read_dbms_output(cursor) if cursor else []
        if connection:
            connection.rollback()
        if output_lines:
            raise Exception(f"{e} | dbms_output before the error: {output_lines}") from e
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def oracle_execute(sql):
    """
    Execute SQL query on Oracle database.

    Args:
        sql (str): SQL query to execute on the Oracle database.

    Returns:
        list: Query execution results from the Oracle database.
    """
    logger.info(f"Executing: {sql}")
    response = execute_query(sql)
    logger.info("Query completed")
    return response
