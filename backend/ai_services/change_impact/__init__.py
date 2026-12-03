"""Change-impact engine shared by Code Review and Test Generation."""

from ai_services.change_impact.engine import analyze_change, parse_hunks
from ai_services.change_impact.models import FileChange, ImpactReport

__all__ = ["analyze_change", "parse_hunks", "FileChange", "ImpactReport"]
