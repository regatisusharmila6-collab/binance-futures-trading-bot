"""
Central logging configuration for the trading bot.

Design goals:
- One log file (default: trading_bot.log) that captures every API request,
  every API response, and every error, so a run can be fully reconstructed
  after the fact.
- A concise console stream (INFO and above) so interactive use is not noisy,
  while the file captures DEBUG-level detail (full request/response bodies).
- A single call, `setup_logging()`, wires everything up. Every other module
  just does `logging.getLogger(__name__)`.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

DEFAULT_LOG_FILE = "trading_bot.log"


def setup_logging(log_file: str = DEFAULT_LOG_FILE, verbose: bool = False) -> logging.Logger:
    """
    Configure root logging for the application.

    Args:
        log_file: path to the log file. Created if it does not exist.
        verbose: if True, also print DEBUG-level messages to the console.

    Returns:
        The configured root logger for the "trading_bot" namespace.
    """
    logger = logging.getLogger("trading_bot")
    logger.setLevel(logging.DEBUG)

    # Avoid duplicate handlers if setup_logging() is called more than once
    # (e.g. in tests).
    if logger.handlers:
        return logger

    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    file_format = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_format = logging.Formatter(fmt="%(levelname)-8s | %(message)s")

    # Rotating file handler: keeps logs from growing unbounded, but retains
    # history across runs (5 MB x 3 backups is plenty for this use case).
    file_handler = RotatingFileHandler(
        log_path, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(file_format)

    console_handler = logging.StreamHandler(stream=sys.stdout)
    console_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    console_handler.setFormatter(console_format)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger
