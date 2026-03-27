"""
CSV storage handler.

Accepts a list of product dicts, converts to a Pandas DataFrame,
applies light cleaning, and writes to a CSV file.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from config.settings import OUTPUT_DIR, CSV_OUTPUT_FILENAME, PRODUCT_FIELDS
from utils.logger import get_logger

logger = get_logger("csv_handler")


def _clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Light data-cleaning pipeline:
    - Strip whitespace from all string columns
    - Normalise price column (remove currency symbols, keep numeric string)
    - De-duplicate rows by (retailer, product_url)
    - Drop rows where product_name is empty
    - Reset index
    """
    # Ensure all canonical columns exist
    for col in PRODUCT_FIELDS:
        if col not in df.columns:
            df[col] = ""

    # Reorder to canonical order
    df = df[PRODUCT_FIELDS]

    # Strip whitespace
    str_cols = df.select_dtypes(include="object").columns
    df[str_cols] = df[str_cols].apply(lambda c: c.str.strip())

    # Drop rows with no product name
    df = df[df["product_name"].notna() & (df["product_name"] != "")]

    # De-duplicate: keep first occurrence for each (retailer, product_url)
    df = df.drop_duplicates(subset=["retailer", "product_url"], keep="first")

    df = df.reset_index(drop=True)
    return df


def _write_csv_with_fallback(
    df: pd.DataFrame,
    out_path: Path,
    *,
    mode: str = "w",
    header: bool = True,
) -> Path:
    """Write CSV and fall back to a timestamped filename if the target is locked."""
    try:
        df.to_csv(out_path, mode=mode, header=header, index=False, encoding="utf-8-sig")
        return out_path
    except PermissionError:
        fallback = out_path.with_name(
            f"{out_path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{out_path.suffix}"
        )
        logger.warning("File is locked (%s). Writing to %s instead.", out_path, fallback)
        df.to_csv(fallback, mode="w", header=True, index=False, encoding="utf-8-sig")
        return fallback


def save_to_csv(
    products: list[dict[str, Any]],
    filename: str | None = None,
    append: bool = False,
) -> Path:
    """
    Save *products* to a CSV file under OUTPUT_DIR.

    Parameters
    ----------
    products : list[dict]
        Flat list of product dicts.
    filename : str, optional
        Output file name (defaults to CSV_OUTPUT_FILENAME from settings).
    append : bool
        If True and the file already exists, append rows without writing the
        header again.

    Returns
    -------
    Path
        Absolute path to the written CSV file.
    """
    out_path = Path(OUTPUT_DIR) / (filename or CSV_OUTPUT_FILENAME)

    if not products:
        logger.warning("save_to_csv called with empty product list – writing header-only CSV.")
        empty_df = pd.DataFrame(columns=PRODUCT_FIELDS)
        return _write_csv_with_fallback(empty_df, out_path)

    df = pd.DataFrame(products)
    df = _clean_dataframe(df)

    if append and out_path.exists():
        written_path = _write_csv_with_fallback(df, out_path, mode="a", header=False)
        logger.info("Appended %d rows to %s", len(df), written_path)
    else:
        written_path = _write_csv_with_fallback(df, out_path)
        logger.info("Wrote %d rows to %s", len(df), written_path)

    return written_path


def load_from_csv(filename: str | None = None) -> pd.DataFrame:
    """Load a previously saved CSV and return as a DataFrame."""
    path = Path(OUTPUT_DIR) / (filename or CSV_OUTPUT_FILENAME)
    if not path.exists():
        logger.warning("CSV file not found: %s", path)
        return pd.DataFrame(columns=PRODUCT_FIELDS)
    return pd.read_csv(path, encoding="utf-8-sig")
