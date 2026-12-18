
"""
Interfaces for the AMYPO Question Generator module.

Defines contracts for:
- Question parsing
- Learning objective extraction
- Variation generation
- Answer key generation

Supports RAG-grounded question generation using planned
VariationBlueprint objects and retrieved RAGKnowledgeContext.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any

from pydantic import BaseModel, Field

from packages.schemas.models import (
    SeedQuestion,
    QuestionVariation,
    AnswerKey,
    VariationBlueprint,
    RAGKnowledgeContext,
)


# ---------------------------------------------------------------------
# Parsed question schema
# ---------------------------------------------------------------------

class ParsedQuestion(BaseModel):
    """Structured output from parsing a seed question."""

    raw_text: str
    domain: str
    concept: str

    variables: Dict[str, Any] = Field(default_factory=dict)
    problem_type: str = Field(default="analytical")
    constraints: List[str] = Field(default_factory=list)

    blooms_level: str = Field(default="Apply")


# ---------------------------------------------------------------------
# Learning objective schema
# ---------------------------------------------------------------------

class LearningObjective(BaseModel):
    """Extracted pedagogical learning objective."""

    objective: str
    target_skill: str
    blooms_level: str

    core_concepts: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------
# Question parser interface
# ---------------------------------------------------------------------

class QuestionParser(ABC):
    """Abstract interface for parsing seed questions."""

    @abstractmethod
    def parse(self, seed: SeedQuestion) -> ParsedQuestion:
        """
        Parse raw seed question text into structured components.
        """
        raise NotImplementedError


# ---------------------------------------------------------------------
# Learning objective analyzer interface
# ---------------------------------------------------------------------

class LearningObjectiveAnalyzer(ABC):
    """Abstract interface for extracting learning objectives."""

    @abstractmethod
    def extract_objective(
        self,
        parsed: ParsedQuestion,
    ) -> LearningObjective:
        """
        Extract the core learning objective from a parsed question.
        """
        raise NotImplementedError


# ---------------------------------------------------------------------
# Variation generator interface
# ---------------------------------------------------------------------

class VariationGenerator(ABC):
    """
    Abstract interface for generating question variations.

    Supports:
    - Planned variation blueprints from the orchestrator
    - Retrieved RAG knowledge context
    - Bloom's Taxonomy constraints
    - Backward-compatible generation when optional context is absent
    """

    @abstractmethod
    def generate_variations(
        self,
        seed: SeedQuestion,
        parsed: Optional[ParsedQuestion],
        objective: Optional[LearningObjective],
        count: int,
        target_domain: Optional[str] = None,
        start_index: int = 0,
        blueprints: Optional[List[VariationBlueprint]] = None,
        rag_context: Optional[RAGKnowledgeContext] = None,
    ) -> List[QuestionVariation]:
        """
        Generate question variations.

        Args:
            seed:
                Original seed question.

            parsed:
                Structured seed-question analysis. May be None
                when parsing or extraction is unavailable.

            objective:
                Extracted learning objective. May be None.

            count:
                Number of variations requested.

            target_domain:
                Optional target academic domain.

            start_index:
                Starting index for variation and scenario generation.

            blueprints:
                Blueprints created by the orchestrator's planner.
                When supplied, the generator should use these rather
                than generating a second independent set.

            rag_context:
                Knowledge retrieved from the RAG system, including
                topic information, Bloom definitions, generation
                patterns, and relevant knowledge passages.

        Returns:
            A list of generated QuestionVariation objects.
        """
        raise NotImplementedError


# ---------------------------------------------------------------------
# Answer key generator interface
# ---------------------------------------------------------------------

class AnswerKeyGenerator(ABC):
    """Abstract interface for generating answer keys."""

    @abstractmethod
    def generate_answer_key(
        self,
        variation_text: str,
        domain: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> AnswerKey:
        """
        Generate a structured answer key and explanation
        for a generated question variation.
        """
        raise NotImplementedError
