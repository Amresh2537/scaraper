"""
Google Sheets storage handler.

Authenticates with a service-account credentials JSON file and writes
product data to a specified spreadsheet.

Prerequisites
-------------
1. Create a Google Cloud project and enable the Sheets API.
2. Create a Service Account and download its JSON key as credentials.json.
3. Share your target spreadsheet with the service account email.
4. Set GOOGLE_SHEETS_CREDENTIALS_FILE and GOOGLE_SHEETS_SPREADSHEET_ID in .env.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config.settings import (
    GOOGLE_SHEETS_CREDENTIALS_FILE,
    GOOGLE_SHEETS_SPREADSHEET_ID,
    GOOGLE_SHEETS_WORKSHEET_NAME,
    PRODUCT_FIELDS,
)
from utils.logger import get_logger

logger = get_logger("gsheets_handler")

_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


def _build_service():
    """Build and return an authenticated Google Sheets API service object."""
    creds_path = Path(GOOGLE_SHEETS_CREDENTIALS_FILE)
    if not creds_path.exists():
        raise FileNotFoundError(
            f"Google credentials file not found: {creds_path}. "
            "Set GOOGLE_SHEETS_CREDENTIALS_FILE in your .env file."
        )
    creds = Credentials.from_service_account_file(str(creds_path), scopes=_SCOPES)
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def _ensure_worksheet(service, spreadsheet_id: str, sheet_name: str) -> None:
    """Create the worksheet tab if it doesn't already exist."""
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    existing = [s["properties"]["title"] for s in meta.get("sheets", [])]
    if sheet_name not in existing:
        body = {
            "requests": [{
                "addSheet": {
                    "properties": {"title": sheet_name}
                }
            }]
        }
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id, body=body
        ).execute()
        logger.info("Created worksheet: %s", sheet_name)


def save_to_google_sheets(
    products: list[dict[str, Any]],
    spreadsheet_id: str | None = None,
    worksheet_name: str | None = None,
    append: bool = False,
) -> None:
    """
    Upload *products* to a Google Sheet.

    Parameters
    ----------
    products : list[dict]
        Flat list of product dicts.
    spreadsheet_id : str, optional
        Overrides GOOGLE_SHEETS_SPREADSHEET_ID.
    worksheet_name : str, optional
        Overrides GOOGLE_SHEETS_WORKSHEET_NAME.
    append : bool
        If True, append rows below existing data; otherwise clear the sheet first.
    """
    if not products:
        logger.warning("save_to_google_sheets called with empty list – skipping.")
        return

    sid = spreadsheet_id or GOOGLE_SHEETS_SPREADSHEET_ID
    wsname = worksheet_name or GOOGLE_SHEETS_WORKSHEET_NAME

    if not sid:
        logger.error(
            "GOOGLE_SHEETS_SPREADSHEET_ID not configured. "
            "Set it in .env to enable Google Sheets export."
        )
        return

    df = pd.DataFrame(products)
    # Ensure all canonical columns exist
    for col in PRODUCT_FIELDS:
        if col not in df.columns:
            df[col] = ""
    df = df[PRODUCT_FIELDS]
    df = df.fillna("")

    try:
        service = _build_service()
        _ensure_worksheet(service, sid, wsname)
        sheet_range = f"{wsname}!A1"

        if not append:
            # Clear existing content
            service.spreadsheets().values().clear(
                spreadsheetId=sid,
                range=f"{wsname}!A:Z",
            ).execute()
            header = [list(df.columns)]
            rows = df.astype(str).values.tolist()
            values = header + rows
            value_input = "RAW"
            service.spreadsheets().values().update(
                spreadsheetId=sid,
                range=sheet_range,
                valueInputOption=value_input,
                body={"values": values},
            ).execute()
            logger.info("Wrote %d rows (+header) to Sheet '%s'", len(df), wsname)
        else:
            rows = df.astype(str).values.tolist()
            service.spreadsheets().values().append(
                spreadsheetId=sid,
                range=sheet_range,
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": rows},
            ).execute()
            logger.info("Appended %d rows to Sheet '%s'", len(df), wsname)

    except HttpError as exc:
        logger.error("Google Sheets API error: %s", exc)
    except Exception as exc:  # noqa: BLE001
        logger.error("Unexpected error writing to Google Sheets: %s", exc)
