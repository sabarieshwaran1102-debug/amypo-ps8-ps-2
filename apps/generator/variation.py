
"""
Default Variation Generator implementation.

Generates distinct question variations using:
- Planned VariationBlueprint objects
- Retrieved RAG knowledge context
- Bloom's Taxonomy cognitive-level guidance
- Constrained LLM prompts
- Deterministic answer generation

The generator uses blueprints supplied by the orchestrator whenever
available, ensuring that planning and generation use the same
authoritative variation specifications.
"""

from copy import deepcopy
import json
import re
from typing import List, Optional
from uuid import uuid4

from packages.schemas.models import (
    SeedQuestion,
    QuestionVariation,
    VariationBlueprint,
    RAGKnowledgeContext,
)

from packages.common.providers.interfaces import LLMProvider

from apps.generator.interfaces import (
    VariationGenerator,
    ParsedQuestion,
    LearningObjective,
    AnswerKeyGenerator,
)

from apps.generator.blueprint import (
    BlueprintGenerator,
    DefaultBlueprintGenerator,
)


# ---------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------

_ERROR_TOKENS = [
    "1/2",
    "v0 +",
    "117,999",
    "step 1",
    "step 2",
    "step 3",
    "explanation:",
    "rubric",
    "answer:",
    "solution:",
]


def _format_number(value: float, max_decimals: int = 8) -> str:
    """Format a numeric blueprint value without scientific notation."""
    rendered = f"{float(value):.{max_decimals}f}"
    if max_decimals > 0:
        rendered = rendered.rstrip("0").rstrip(".")
    return rendered if rendered not in {"", "-0"} else "0"



BLOOM_TASK_GUIDANCE = {
    "Remember": (
        "Assess recall of facts, definitions, terminology, "
        "formulas, or basic concepts."
    ),
    "Understand": (
        "Require the learner to explain, interpret, summarize, "
        "or describe a concept in their own words."
    ),
    "Apply": (
        "Require the learner to apply a known formula, procedure, "
        "or principle to solve a problem."
    ),
    "Analyze": (
        "Require the learner to examine information, identify "
        "relationships, compare situations, or break a problem "
        "into meaningful components."
    ),
    "Evaluate": (
        "Require the learner to make a justified judgment, "
        "assess an approach, or defend a conclusion using "
        "appropriate criteria."
    ),
    "Create": (
        "Require the learner to design, construct, formulate, "
        "or produce an original solution, model, or scenario."
    ),
}


# ---------------------------------------------------------------------
# Canonical question construction
# ---------------------------------------------------------------------

def _build_canonical_question(bp: VariationBlueprint) -> str:
    """
    Build a clean, self-contained fallback question using
    the exact values and scenario in the blueprint.

    This fallback is primarily intended for quantitative
    blueprints. It does not independently guarantee that a
    generated question satisfies every Bloom cognitive level.
    """

    kv = bp.known_variables
    units = bp.units
    scenario = bp.scenario

    # Physics — velocity
    if (
        "distance" in kv
        and "time" in kv
        and "velocity" in bp.target_variable.lower()
    ):
        d = kv["distance"]
        t = kv["time"]

        ud = units.get("distance", "m")
        ut = units.get("time", "s")

        return (
            f"A {scenario} covers a distance of "
            f"{d:.0f} {ud} in {t:.0f} {ut}. "
            f"Calculate the velocity of the {scenario}."
        )

    # Physics — reverse variable (solve for time using distance and velocity)
    if (
        "distance" in kv
        and "velocity" in kv
        and "time" in bp.target_variable.lower()
    ):
        distance = kv["distance"]
        velocity = kv["velocity"]
        ud = units.get("distance", "m")
        uv = units.get("velocity", "m/s")
        return (
            f"A {scenario} covers { _format_number(distance) } {ud} "
            f"at a constant velocity of {_format_number(velocity)} {uv}. "
            f"Determine the time taken."
        )

    # Physics — distance
    if "velocity" in kv and "time" in kv:
        v = kv["velocity"]
        t = kv["time"]

        uv = units.get("velocity", "m/s")
        ut = units.get("time", "s")

        return (
            f"A {scenario} travels at {v:.1f} {uv} "
            f"for {t:.0f} {ut}. "
            f"Calculate the distance covered by the {scenario}."
        )

    # Electrical Engineering — Ohm's law
    if "current" in kv and "resistance" in kv:
        current = kv["current"]
        resistance = kv["resistance"]

        ui = units.get("current", "A")
        ur = units.get("resistance", "Ω")

        return (
            f"In a {scenario}, a current of {_format_number(current)} {ui} "
            f"flows through a resistance of "
            f"{_format_number(resistance)} {ur}. "
            f"Calculate the voltage across the resistor."
        )

    # Chemistry — percentage yield
    if "actual" in kv and "theoretical" in kv:
        actual = kv["actual"]
        theoretical = kv["theoretical"]

        ua = units.get("actual", "g")

        return (
            f"In a {scenario}, the actual yield is "
            f"{actual:.1f} {ua} and the theoretical yield is "
            f"{theoretical:.1f} {ua}. "
            f"Calculate the percent yield for this reaction."
        )

    # Computer Science — only algorithm scenarios compatible with n log n.
    if "size" in kv and "constant" in kv:
        size = kv["size"]
        constant = kv["constant"]
        unit = units.get("size", "elements")
        algorithm = scenario.replace("_", " ").replace(":", " — ").strip()
        return (
            f"For {algorithm}, assume the operation-count model "
            f"T(n) = c × n × log₂(n). With n = {_format_number(size, 0)} {unit} "
            f"and c = {_format_number(constant)}, estimate the total operation count."
        )

    # Mathematics — context-aware ratio and unit-rate scenarios.
    if "parameter_a" in kv and "parameter_b" in kv:
        a = _format_number(kv["parameter_a"])
        b = _format_number(kv["parameter_b"])
        scenario_key = _scenario_key(scenario)
        template = _MATH_CANONICAL_TEMPLATES.get(scenario_key)
        if template:
            return template(a, b)
        raise ValueError(f"No canonical Mathematics template for scenario {scenario!r}")

    # Generic fallback
    values = list(kv.items())

    p1_name, p1_value = (
        values[0] if values else ("value", 100.0)
    )

    p2_name, p2_value = (
        values[1] if len(values) > 1 else ("factor", 5.0)
    )

    return (
        f"Given a {scenario} in {bp.domain} where "
        f"{p1_name} = {_format_number(p1_value)} and "
        f"{p2_name} = {_format_number(p2_value)}, "
        f"calculate the {bp.target_variable}."
    )


_MATH_CANONICAL_TEMPLATES = {
    "unit_price": lambda a, b: f"A supplier charges ${a} for {b} kg of alloy. Calculate the cost per kilogram.",
    "map_scale": lambda a, b: f"On a map, {b} cm represents an actual distance of {a} km. Determine the actual distance represented by each centimetre.",
    "gear_ratio": lambda a, b: f"A driving gear has {a} teeth and meshes with a driven gear with {b} teeth. Determine the driving-to-driven gear ratio.",
    "aspect_ratio": lambda a, b: f"A display panel is {a} cm wide and {b} cm high. Calculate its width-to-height aspect ratio.",
    "recipe_ratio": lambda a, b: f"A recipe uses {a} g of flour to prepare {b} servings. Determine the amount of flour needed per serving.",
    "slope": lambda a, b: f"A line rises {a} units vertically for every {b} units horizontally. Calculate its slope (rise divided by run).",
    "density": lambda a, b: f"A sample has a mass of {a} g and a volume of {b} cm^3. Calculate its density in grams per cubic centimetre.",
    "productivity_rate": lambda a, b: f"An assembly line produces {a} components in {b} hours. Calculate its production rate in components per hour.",
    "fuel_economy": lambda a, b: f"A vehicle travels {a} km using {b} L of fuel. Calculate its fuel economy in kilometres per litre.",
    "concentration": lambda a, b: f"A solution contains {a} g of dissolved solute in {b} L of solution. Calculate its concentration in grams per litre.",
}

_MATH_QUESTION_REQUIREMENTS = {
    "unit_price": (("price", "cost"), ("per kilogram", "per kg", "unit price")),
    "map_scale": (("map", "scale"), ("centimetre", "centimeter", "cm")),
    "gear_ratio": (("gear",), ("teeth",)),
    "aspect_ratio": (("aspect ratio", "display"), ("width",), ("height",)),
    "recipe_ratio": (("recipe",), ("serving", "portion")),
    "slope": (("slope", "gradient"), ("rise",), ("run",)),
    "density": (("density",), ("mass",), ("volume",)),
    "productivity_rate": (("production rate", "productivity", "assembly line"), ("components",), ("hour",)),
    "fuel_economy": (("fuel economy", "fuel efficiency"), ("fuel",), ("km/l", "kilometres per litre", "kilometers per liter")),
    "concentration": (("concentration",), ("solute",), ("solution", "g/l", "grams per litre")),
}

_CS_QUESTION_REQUIREMENTS = {
    "merge_sort": (("merge sort",),),
    "heapsort": (("heapsort", "heap sort"),),
    "quicksort_average": (("quicksort", "quick sort"),),
    "huffman_heap": (("huffman",), ("priority queue", "priority-queue", "tree construction", "tree")),
    "radix2_fft": (("fft", "fourier transform"), ("butterfly", "transform", "operation")),
    "balanced_bst": (("balanced bst", "binary search tree", "bst"),),
    "avl_tree": (("avl",), ("tree",)),
    "tree_sort": (("tree sort",),),
    "b_tree": (("b-tree", "b tree"),),
    "external_merge_sort": (("external merge sort", "external merge"),),
}


def _scenario_key(scenario: str) -> str:
    """Return the stable scenario family key, ignoring repair/cycle labels.

    Repair code may prefix a scenario with ``alternative`` and blueprint
    cycles may append a variant label. Neither changes the mathematical
    scenario family used to select a canonical question template.
    """
    prefix = str(scenario or "").split(":", 1)[0].strip().casefold()
    prefix = re.sub(r"^(?:alternative\s+)+", "", prefix)
    prefix = re.sub(r"\s+-\s+variant set\s+\d+$", "", prefix)
    return prefix.strip()


def _matches_requirement_groups(text: str, groups: tuple[tuple[str, ...], ...]) -> bool:
    lowered = text.casefold()
    return all(any(term in lowered for term in group) for group in groups)


def _scenario_matches_question(question: str, bp: VariationBlueprint) -> bool:
    """Reject Math/CS phrasings whose narrative does not match the blueprint."""
    domain = (bp.domain or "").casefold()
    key = _scenario_key(bp.scenario)
    if "math" in domain:
        requirements = _MATH_QUESTION_REQUIREMENTS.get(key)
        return bool(requirements and _matches_requirement_groups(question, requirements))
    if "computer" in domain or domain in {"cs", "algorithm"}:
        requirements = _CS_QUESTION_REQUIREMENTS.get(key)
        if not requirements or not _matches_requirement_groups(question, requirements):
            return False
        lowered = question.casefold()
        has_declared_model = "log" in lowered and (
            "t(n)" in lowered or "n log" in lowered or "n × log" in lowered
        )
        return has_declared_model
    return True


# ---------------------------------------------------------------------
# RAG context formatting
# ---------------------------------------------------------------------

def _clip_text(value: Optional[str], limit: int) -> str:
    """Return compact, whitespace-normalised context for the generation prompt."""
    if not value:
        return ""
    compact = " ".join(str(value).split())
    if len(compact) <= limit:
        return compact
    return compact[: max(0, limit - 1)].rstrip() + "…"


def _format_rag_context(
    rag_context: Optional[RAGKnowledgeContext],
    bloom_level: str,
) -> str:
    """Format only the most useful, bounded RAG context for a single question."""
    if rag_context is None:
        return ""

    sections: List[str] = []

    topic_info = _clip_text(rag_context.topic_info, 180)
    if topic_info:
        sections.append(f"Topic: {topic_info}")

    bloom_definition = _clip_text(
        rag_context.bloom_definitions.get(bloom_level, ""), 160
    )
    if bloom_definition:
        sections.append(f"Bloom ({bloom_level}): {bloom_definition}")

    guidance = _clip_text(
        BLOOM_TASK_GUIDANCE.get(
            bloom_level,
            "Match the requested cognitive level.",
        ),
        180,
    )
    sections.append(f"Cognitive task: {guidance}")

    # Keep a short rubric; long JSON rubrics add prompt cost without helping
    # the question-writing step materially.
    if rag_context.difficulty_rubric:
        rubric_items = []
        for key, value in list(rag_context.difficulty_rubric.items())[:3]:
            rubric_items.append(f"{key}: {_clip_text(str(value), 100)}")
        if rubric_items:
            sections.append("Difficulty: " + "; ".join(rubric_items))

    if rag_context.generation_patterns:
        patterns = [
            _clip_text(pattern, 100)
            for pattern in rag_context.generation_patterns[:2]
            if pattern
        ]
        if patterns:
            sections.append("Patterns: " + " | ".join(patterns))

    # benchmark_examples contains the fixed examples followed by retrieved
    # passages. Use at most the final two entries (the retrieved results) and
    # cap each passage to avoid sending whole Markdown chunks to a 4B model.
    examples = rag_context.benchmark_examples or []
    passages = [
        _clip_text(item, 420)
        for item in examples[-2:]
        if item and str(item).strip()
    ]
    if passages:
        sections.append("Relevant knowledge: " + " | ".join(passages))

    result = "\n".join(sections)
    # Hard upper bound for this supplementary context block.
    return _clip_text(result, 1500)


# ---------------------------------------------------------------------
# Default variation generator
# ---------------------------------------------------------------------

class DefaultVariationGenerator(VariationGenerator):
    """
    Generates question variations using the injected LLM,
    planner blueprints, RAG context, and answer generator.
    """

    def __init__(
        self,
        llm_provider: LLMProvider,
        answer_generator: AnswerKeyGenerator,
        blueprint_generator: Optional[BlueprintGenerator] = None,
    ):
        self.llm_provider = llm_provider
        self.answer_generator = answer_generator

        self.blueprint_generator = (
            blueprint_generator
            or DefaultBlueprintGenerator()
        )

    # -----------------------------------------------------------------
    # Main generation method
    # -----------------------------------------------------------------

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

        if count <= 0:
            raise ValueError("count must be greater than zero.")

        domain = target_domain or seed.domain

        variations: List[QuestionVariation] = []

        # -------------------------------------------------------------
        # Step 1: Obtain authoritative blueprints
        # -------------------------------------------------------------

        if blueprints is None:
            blueprints = self.blueprint_generator.generate_blueprints(
                parsed=parsed,
                objective=objective,
                count=count,
                start_index=start_index,
            )

        if len(blueprints) != count:
            raise ValueError(
                f"Expected {count} blueprints, "
                f"but received {len(blueprints)}."
            )

        # -------------------------------------------------------------
        # Step 2: Process each blueprint
        # -------------------------------------------------------------

        for offset, bp in enumerate(blueprints):

            index = start_index + offset

            bloom_level = bp.target_bloom_level or "Apply"

            bloom_guidance = BLOOM_TASK_GUIDANCE.get(
                bloom_level,
                BLOOM_TASK_GUIDANCE["Apply"],
            )

            # ---------------------------------------------------------
            # Step 3: Build a compact prompt from the authoritative blueprint
            # ---------------------------------------------------------

            # Keep the prompt short: blueprints carry the authoritative values,
            # while a small RAG excerpt provides factual grounding.
            system_prompt = (
                "You write one clear academic assessment question for AMYPO. "
                "Use the supplied domain, scenario, task type, formula and exact values. "
                "Do not substitute an unrelated topic or algorithm. "
                "Match the Bloom level. Do not solve the problem or add an answer. "
                "Return one question only."
            )

            known_values = "; ".join(
                f"{key}={_format_number(value)}"
                for key, value in bp.known_variables.items()
            )
            units_str = "; ".join(
                f"{key}={value}"
                for key, value in bp.units.items()
            )
            rag_information = _format_rag_context(
                rag_context=rag_context,
                bloom_level=bloom_level,
            )

            prompt_parts = [
                f"Domain: {bp.domain}",
                f"Topic: {_clip_text(bp.topic, 120)}",
                f"Scenario: {_clip_text(bp.scenario, 120)}",
                f"Task type: {_clip_text(bp.task_type, 120)}",
                f"Formula: {bp.formula}",
                f"Given: {known_values}",
                f"Units: {units_str}",
                f"Target: {bp.target_variable}",
                f"Objective: {_clip_text(bp.learning_objective, 180)}",
                f"Bloom: {bloom_level} — {bloom_guidance}",
            ]
            if rag_information:
                prompt_parts.append(f"Relevant knowledge (use only if applicable):\n{rag_information}")
            prompt_parts.append(
                "Write one original question using the exact given values. "
                "It must be self-contained, domain-correct and concise. "
                "The narrative must describe the exact scenario, not merely reuse its numbers. "
                "For Computer Science, state the supplied n-log-n model as an assumption. "
                "For Mathematics, preserve the named ratio or unit-rate context. "
                "Return only the question, with no preamble or solution."
            )
            prompt = "\n".join(prompt_parts)


            # ---------------------------------------------------------
            # Step 6: Generate the question using the LLM
            # ---------------------------------------------------------

            raw_text = self.llm_provider.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                domain=domain,
                index=index,
                temperature=0.2,
                num_predict=96,
                num_ctx=3072,
                keep_alive="10m",
            )

            if not isinstance(raw_text, str):
                raw_text = ""

            # ---------------------------------------------------------
            # Step 7: Validate and sanitize generated question
            # ---------------------------------------------------------

            var_text = self._sanitise_question(
                raw_text=raw_text,
                bp=bp,
            )

            # ---------------------------------------------------------
            # Step 8: Generate answer key
            # ---------------------------------------------------------

            answer_key_obj = (
                self.answer_generator.generate_answer_key(
                    variation_text=var_text,
                    domain=domain,
                    context={
                        "blueprint": bp,
                        "index": index,
                        "rag_context": rag_context,
                        "bloom_level": bloom_level,
                    },
                )
            )

            # ---------------------------------------------------------
            # Step 9: Calculate difficulty
            # ---------------------------------------------------------

            base_diff = (
                seed.difficulty
                if seed.difficulty is not None
                else 0.5
            )

            calculated_diff = round(
                min(
                    1.0,
                    max(
                        0.0,
                        base_diff + ((index % 5) - 2) * 0.05,
                    ),
                ),
                2,
            )

            # ---------------------------------------------------------
            # Step 10: Preserve learning objective
            # ---------------------------------------------------------

            obj_text = (
                objective.objective
                if objective is not None
                else f"Apply {domain} principles."
            )

            # ---------------------------------------------------------
            # Step 11: Construct variation object
            # ---------------------------------------------------------

            variation = QuestionVariation(
                id=str(uuid4()),

                seed_question_id=getattr(
                    seed,
                    "metadata",
                    {},
                ).get("id", "seed_1"),

                question=var_text,

                answer_key=(
                    f"{answer_key_obj.answer_text}\n"
                    f"Explanation: {answer_key_obj.explanation}"
                ),

                difficulty=calculated_diff,

                domain=domain,

                learning_objective=obj_text,

                context_changes=_json_blueprint_str(bp),

                # Keep exact RAG records on the internal candidate. The
                # public VariationOutput remains unchanged while the
                # orchestrator retains candidate-level provenance.
                retrieved_evidence=(
                    deepcopy(rag_context.retrieved_evidence)
                    if rag_context is not None
                    else []
                ),

                confidence_score=0.98,
            )

            variations.append(variation)

        return variations

    # -----------------------------------------------------------------
    # Question sanitization
    # -----------------------------------------------------------------

    @staticmethod
    def _sanitise_question(
        raw_text: str,
        bp: VariationBlueprint,
    ) -> str:
        """
        Validate generated question text.

        Accept a generated sentence only when:
        - It looks like a question or instruction.
        - Its length is reasonable.
        - It does not contain known malformed-output tokens.
        - It contains every numeric value required by the blueprint.

        If the LLM response is unusable, use a canonical fallback.
        """

        canonical = _build_canonical_question(bp)

        if not isinstance(raw_text, str):
            return canonical

        lines = [
            line.strip()
            for line in raw_text.splitlines()
            if line.strip()
        ]

        # Compare complete numeric tokens instead of substrings.
        # For example, blueprint value 20 must not match 202.00.
        blueprint_values = [
            float(value)
            for value in bp.known_variables.values()
        ]

        for line in lines:

            line_lower = line.lower()

            # It must look like an assessment question.
            if not (
                "calculate" in line_lower
                or "find" in line_lower
                or "determine" in line_lower
                or "explain" in line_lower
                or "describe" in line_lower
                or "compare" in line_lower
                or "analyze" in line_lower
                or "analyse" in line_lower
                or "evaluate" in line_lower
                or "justify" in line_lower
                or "design" in line_lower
                or "construct" in line_lower
                or "create" in line_lower
                or "?" in line
            ):
                continue

            # Avoid excessively long model responses.
            if len(line) > 220:
                continue

            # Reject malformed model output.
            if any(
                token in line_lower
                for token in _ERROR_TOKENS
            ):
                continue

            # Ensure the question contains at least one exact numeric
            # value from the blueprint. Strip the mock provider's
            # [Variation #N] prefix before extracting numeric tokens.
            numeric_text = re.sub(
                r"^\s*\[Variation\s+#\d+\]\s*",
                "",
                line,
                flags=re.IGNORECASE,
            )

            numbers_in_line = [
                float(value)
                for value in re.findall(
                    r"(?<!\w)[-+]?\d+(?:\.\d+)?(?!\w)",
                    numeric_text,
                )
            ]

            # A quantitative question must preserve ALL blueprint inputs.
            # Checking only one value allowed partially incorrect LLM output
            # to pass this stage and fail later during blueprint validation.
            has_all_blueprint_values = all(
                any(
                    abs(found - expected)
                    <= max(1e-6, abs(expected) * 1e-6)
                    for found in numbers_in_line
                )
                for expected in blueprint_values
            )

            if not has_all_blueprint_values:
                continue

            if not _scenario_matches_question(line, bp):
                continue

            return line

        return canonical


# ---------------------------------------------------------------------
# Blueprint serialization
# ---------------------------------------------------------------------

def _json_blueprint_str(
    bp: VariationBlueprint,
) -> str:
    """Serialize a blueprint for variation metadata."""

    return json.dumps(
        bp.model_dump(),
        ensure_ascii=False,
        indent=2,
    )
