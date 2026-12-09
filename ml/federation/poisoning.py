"""Malicious-bank poisoning simulator.

Supported attacks (one compromised bank, e.g. Bank B):
    signflip          — multiply the model update by -intensity (direction reversal)
    label_flip        — flip local training labels with probability `intensity`
    scaled_replacement— replace the update with an inflated opposite-direction
                        delta of magnitude `intensity * ||delta||`

The attacks operate purely on a compromised client's *update* and *labels* —
they never touch raw data of other banks, mirroring a real insider threat.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class PoisonConfig:
    attack: str  # signflip | label_flip | scaled_replacement
    compromised_bank: str
    intensity: float = 0.8  # 0 disables

    def __post_init__(self) -> None:
        if self.attack not in ("signflip", "label_flip", "scaled_replacement"):
            raise ValueError(f"unknown attack: {self.attack}")
        if not 0.0 <= self.intensity <= 1.0:
            raise ValueError("intensity must be within [0, 1]")


def apply_label_flip(y: np.ndarray, intensity: float, rng: np.random.Generator) -> np.ndarray:
    """Flip binary labels with probability `intensity` (label_flip attack)."""
    if intensity <= 0:
        return y
    flipped = y.copy()
    mask = rng.random(len(y)) < intensity
    flipped[mask] = 1 - flipped[mask]
    return flipped


def apply_update_attack(
    update: list[np.ndarray],
    attack: str,
    intensity: float,
    rng: np.random.Generator | None = None,
) -> list[np.ndarray]:
    """Transform a client's model update (delta) according to the attack.

    ``update`` is a list of per-tensor deltas (new - global). Returns the
    poisoned delta list. Intensity 0 returns the update unchanged.
    """
    if intensity <= 0 or attack == "label_flip":
        return [u.copy() for u in update]
    rng = rng or np.random.default_rng(0)

    if attack == "signflip":
        return [(-intensity) * u + (1 - intensity) * u for u in update]

    if attack == "scaled_replacement":
        poisoned = []
        for u in update:
            norm = float(np.linalg.norm(u))
            direction = rng.standard_normal(u.shape)
            direction = direction / max(1e-8, float(np.linalg.norm(direction)))
            poisoned.append(u * (1 - intensity) + intensity * norm * direction * 2.0)
        return poisoned

    raise ValueError(f"unknown attack: {attack}")


def apply_attack_to_weights(
    global_weights: list[np.ndarray],
    local_weights: list[np.ndarray],
    config: PoisonConfig,
    rng: np.random.Generator | None = None,
) -> list[np.ndarray]:
    """Return poisoned *weights* (not deltas) for a compromised client."""
    update = [lw - gw for lw, gw in zip(local_weights, global_weights)]
    poisoned_update = apply_update_attack(update, config.attack, config.intensity, rng)
    return [gw + du for gw, du in zip(global_weights, poisoned_update)]


def attack_success_rate(
    clean_scores: dict[str, float],
    poisoned_scores: dict[str, float],
    threshold: float = 0.45,
) -> float:
    """Fraction of previously-flagged accounts that the attack suppressed."""
    flagged = [t for t, s in clean_scores.items() if s >= threshold]
    if not flagged:
        return 0.0
    suppressed = sum(1 for t in flagged if poisoned_scores.get(t, 0.0) < threshold)
    return suppressed / len(flagged)
