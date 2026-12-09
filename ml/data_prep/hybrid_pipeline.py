"""Honest hybrid 3-dataset pipeline with deterministic synthetic fallback.

Priority order (per the master spec):
    1. IBM Transactions for AML (HI-Small_Trans.csv) when present in data/raw/
    2. PaySim (paysim.csv) when present in data/raw/
    3. IEEE-CIS calibration (train_transaction.csv + train_identity.csv) when
       present — used only for device/velocity calibration, never for edges
    4. Deterministic zero-credential synthetic fallback (always available)

All three datasets normalise into the unified :class:`TwinDataset` schema with
integer paise amounts, ISO-8601-expressible epoch seconds, ``acc_<hex>`` tokens
and ground-truth ring labels.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ml.data_prep import ieee_cis_loader, paysim_loader
from ml.data_prep.ibm_aml_loader import load_ibm_aml
from ml.data_prep.synthetic_upi_twin import TwinDataset, generate_synthetic_twin

DEFAULT_RAW_DIR = Path("data/raw")


def load_dataset(
    raw_dir: Path | str = DEFAULT_RAW_DIR,
    num_banks: int = 4,
    num_accounts: int = 50_000,
    num_transactions: int = 350_000,
    num_planted_rings: int = 60,
    dirichlet_alpha: float = 0.5,
    seed: int = 42,
) -> tuple[TwinDataset, dict[str, Any]]:
    """Load the best available dataset and return (dataset, provenance)."""
    raw = Path(raw_dir)
    t0 = time.time()
    provenance: dict[str, Any] = {
        "raw_dir": str(raw),
        "datasets_attempted": [],
        "calibration": None,
    }

    # 1. IBM AML
    ibm_path = raw / "HI-Small_Trans.csv"
    provenance["datasets_attempted"].append({"name": "ibm_aml", "path": str(ibm_path), "present": ibm_path.exists()})
    dataset = load_ibm_aml(ibm_path, num_banks=num_banks)

    # 2. PaySim
    paysim_path = raw / "paysim.csv"
    provenance["datasets_attempted"].append({"name": "paysim", "path": str(paysim_path), "present": paysim_path.exists()})
    if dataset is None:
        dataset = paysim_loader.load_paysim(
            paysim_path,
            num_banks=num_banks,
            dirichlet_alpha=dirichlet_alpha,
            num_planted_rings=num_planted_rings,
            seed=seed,
        )

    # 3. IEEE-CIS calibration (device/velocity priors only, never edges)
    ieee_tx = raw / "train_transaction.csv"
    ieee_id = raw / "train_identity.csv"
    ieee_present = ieee_tx.exists() and ieee_id.exists()
    provenance["datasets_attempted"].append(
        {"name": "ieee_cis", "path": str(ieee_tx), "present": ieee_present}
    )
    calibration = ieee_cis_loader.calibrate_from_ieee_cis(ieee_tx, ieee_id)
    if calibration is None:
        calibration = ieee_cis_loader.default_calibration()
    provenance["calibration"] = calibration.to_dict()

    # 4. Deterministic synthetic fallback
    if dataset is None:
        dataset = generate_synthetic_twin(
            seed=seed,
            num_accounts=num_accounts,
            num_transactions=num_transactions,
            num_banks=num_banks,
            num_planted_rings=num_planted_rings,
            dirichlet_alpha=dirichlet_alpha,
        )
        dataset.config["source"] = "synthetic_fallback"
        dataset.config["fallback_reason"] = "no_legitimate_dataset_present"

    # Calibrate cross-bank shared-device fingerprints on the twin
    dataset.accounts, dataset.transactions = ieee_cis_loader.stamp_cross_bank_device_fingerprints(
        dataset.accounts, dataset.transactions, calibration, seed=seed
    )

    provenance["source"] = dataset.config.get("source", "unknown")
    provenance["config"] = dataset.config
    provenance["load_seconds"] = round(time.time() - t0, 3)
    return dataset, provenance
