"""Data preparation for the FraudMesh digital twin.

Modules
-------
synthetic_upi_twin : deterministic zero-credential UPI digital twin (offline fallback)
ibm_aml_loader     : IBM Transactions for AML (HI-Small_Trans.csv) multi-bank benchmark
paysim_loader      : PaySim survey-continuity benchmark with Dirichlet non-IID partition
ieee_cis_loader    : IEEE-CIS behavioural/device calibration (no fabricated A2A edges)
hybrid_pipeline    : honest 3-dataset orchestration with synthetic fallback
graph_builder      : isolated per-bank PyG graphs, 12 node / 6 edge features
"""
