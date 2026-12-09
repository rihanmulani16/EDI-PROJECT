"""Shared fixtures for ml tests (tiny deterministic datasets)."""

from __future__ import annotations

import pytest

from ml.data_prep.hybrid_pipeline import load_dataset
from ml.data_prep.graph_builder import build_bank_graphs


@pytest.fixture(scope="session")
def tiny_dataset():
    ds, prov = load_dataset(num_accounts=800, num_transactions=4000, num_planted_rings=6, num_banks=4, seed=7)
    return ds, prov


@pytest.fixture(scope="session")
def tiny_graphs(tiny_dataset):
    ds, _ = tiny_dataset
    return build_bank_graphs(ds.accounts, ds.transactions)
