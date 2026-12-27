"""SkillBench: check agent skills, and measure whether they help."""
from .check import Finding, check_collection, check_skill
from .skill import Skill, find_skills, load_skill

__version__ = "0.1.1"
__all__ = ["Finding", "Skill", "check_collection", "check_skill", "find_skills", "load_skill"]
