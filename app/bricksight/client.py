"""Workspace clients: the app service principal and the logged-in user."""

from __future__ import annotations

from functools import lru_cache

from databricks.sdk import WorkspaceClient

from . import __version__

# Product name in the user agent, so the audit log (system.access.audit) shows Bricksight calls.
PRODUCT = "bricksight"


@lru_cache(maxsize=1)
def get_client() -> WorkspaceClient:
    """App service principal in Databricks Apps. On a laptop: the DATABRICKS_CONFIG_PROFILE profile."""
    return WorkspaceClient(product=PRODUCT, product_version=__version__)


def user_client(token: str) -> WorkspaceClient:
    """Client for the logged-in user. Unity Catalog answers each call for the caller only."""
    return WorkspaceClient(
        host=get_client().config.host, token=token, auth_type="pat", product=PRODUCT, product_version=__version__
    )
