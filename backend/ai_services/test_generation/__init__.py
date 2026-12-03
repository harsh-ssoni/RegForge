"""Differential, contract-based test generation on top of the change-impact engine."""

from ai_services.test_generation.context import TargetContext, build_contexts
from ai_services.test_generation.pipeline import TestGenerationPipeline
from ai_services.test_generation.runner import SandboxRunner
from ai_services.test_generation.sandbox import PodmanClient, SandboxUnavailable
from ai_services.test_generation.targets import candidate_targets, select_targets

__all__ = [
    "PodmanClient",
    "SandboxRunner",
    "SandboxUnavailable",
    "TargetContext",
    "TestGenerationPipeline",
    "build_contexts",
    "candidate_targets",
    "select_targets",
]
