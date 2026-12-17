"""Constraint-based seating optimization engine powered by Google OR-Tools CP-SAT."""

from app.optimizer.engine import SeatingOptimizer
from app.optimizer.types import OptimizationInput, OptimizationOutput, SolverConfig

__all__ = [
    "OptimizationInput",
    "OptimizationOutput",
    "SeatingOptimizer",
    "SolverConfig",
]
