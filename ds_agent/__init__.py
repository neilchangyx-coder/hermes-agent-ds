"""Standalone DS Agent prototype for Hermes design validation.

This package contains the local DS agent domain layer and copies of the prompt
assets used by the Hermes-facing wrappers.
"""

from ds_agent.ds_agent import DSAgentPrototype
from ds_agent.memory_factory import DSMemoryFactory

__all__ = ["DSAgentPrototype", "DSMemoryFactory"]
