"""Entry point for Databricks Apps: uvicorn main:app."""

from bricksight.api import create_app

app = create_app()
