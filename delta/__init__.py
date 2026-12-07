"""Pooled network search for a group of friends."""

from pathlib import Path

from dotenv import load_dotenv

# Local settings such as ANTHROPIC_API_KEY. Real environment variables win.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
