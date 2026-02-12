"""Shared test fixtures for PocketFlow tests."""
import pytest


@pytest.fixture
def shared_state():
    """Provides a fresh shared state dictionary for each test."""
    return {"execution_log": [], "data": {}}


@pytest.fixture
def execution_tracker():
    """Provides a list to track execution order across nodes."""
    return []
