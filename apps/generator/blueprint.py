"""
Variation Blueprint Generator module.
Creates structured blueprints with locked formulas, controlled numeric parameters,
and rich entity/scenario diversity prior to LLM natural language synthesis.

Each domain has 30 authored base scenarios. Additional indexed cycles derive
new domain-valid parameter values so generation does not repeat after item 30.
Eight strategy labels rotate across generated blueprints.

Strategies:
  direct_calculation   – apply the formula directly
  reverse_variable     – solve for a different variable (e.g. find time given v and d)
  real_world_scenario  – novel entity/context, same formula
  unit_conversion      – parameters in different units requiring conversion
  comparison           – compare two entities using the same formula
  error_analysis       – given a wrong answer, find the mistake
  word_problem         – multi-sentence narrative framing
  constraint_scenario  – add a boundary condition (e.g. max speed, min yield)
"""

from abc import ABC, abstractmethod
from math import log2
from typing import List, Optional, Tuple

from packages.schemas.models import VariationBlueprint
from apps.generator.interfaces import ParsedQuestion, LearningObjective

# ---------------------------------------------------------------------------
# Variation strategy rotation
# ---------------------------------------------------------------------------
STRATEGIES: List[str] = [
    "direct_calculation",
    "real_world_scenario",
    "reverse_variable",
    "comparison",
    "unit_conversion",
    "error_analysis",
    "word_problem",
    "constraint_scenario",
]

# ---------------------------------------------------------------------------
# Physics / Kinematics  (distance m, time s)  →  v = d / t
# ---------------------------------------------------------------------------
PHYSICS_KINEMATICS_SCENARIOS: List[Tuple[str, float, float]] = [
    ("cyclist",             240.0,  12.0),
    ("train",               450.0,  15.0),
    ("runner",              180.0,   9.0),
    ("delivery truck",      300.0,  15.0),
    ("boat",                120.0,   6.0),
    ("aircraft",            600.0,  20.0),
    ("athlete",             100.0,   5.0),
    ("motorcycle",          360.0,  12.0),
    ("bobsled",             250.0,  10.0),
    ("drone",               150.0,  10.0),
    ("submersible",         200.0,   8.0),
    ("tram car",            280.0,  14.0),
    ("racing car",          480.0,  16.0),
    ("skydiver",            500.0,  25.0),
    ("marathon runner",     320.0,  16.0),
    ("cable car",           160.0,   8.0),
    ("hydroplane",          420.0,  14.0),
    ("solar car",           350.0,  10.0),
    ("speedboat",           540.0,  18.0),
    ("freight train",       720.0,  24.0),
    ("fighter jet",         900.0,  30.0),
    ("hiking party",         96.0,   8.0),
    ("electric scooter",    180.0,  12.0),
    ("rowing boat",         140.0,  14.0),
    ("canoe",                90.0,   9.0),
    ("hot-air balloon",     120.0,  20.0),
    ("glider",              300.0,  15.0),
    ("snowmobile",          280.0,  14.0),
    ("wind turbine blade",  220.0,  11.0),
    ("lunar rover",         160.0,   8.0),
]

# ---------------------------------------------------------------------------
# Electrical Engineering  (current A, resistance Ω)  →  V = I × R
# ---------------------------------------------------------------------------
EE_CIRCUIT_SCENARIOS: List[Tuple[str, float, float]] = [
    ("LED indicator circuit",           0.02,    220.0),
    ("household appliance branch",      5.0,      44.0),
    ("series resistor network",         0.5,     100.0),
    ("parallel resistor branch",        1.2,      50.0),
    ("RC charging circuit",             0.08,    560.0),
    ("motor drive circuit",            10.0,      22.0),
    ("audio amplifier stage",           0.15,    330.0),
    ("battery internal resistance",     2.0,       1.5),
    ("heater element",                  8.0,      27.5),
    ("signal conditioning circuit",     0.03,   1000.0),
    ("microcontroller GPIO pin",        0.005,  1000.0),
    ("transistor base resistor",        0.001,  4700.0),
    ("voltage divider upper leg",       0.4,     250.0),
    ("voltage divider lower leg",       0.4,     125.0),
    ("solenoid coil winding",           3.0,      12.0),
    ("relay coil activation",           0.1,     120.0),
    ("solar panel output stage",        4.0,      30.0),
    ("phone charger circuit",           1.0,      18.0),
    ("EV battery cell balancer",        5.0,       1.0),
    ("industrial sensor loop",          0.02,    500.0),
    ("DC motor startup winding",       12.0,       5.0),
    ("LED strip power supply",          2.0,      60.0),
    ("resistive temperature sensor",    0.05,    680.0),
    ("emergency lighting backup",       0.3,      80.0),
    ("variable power supply load",      1.5,      40.0),
    ("wireless transmitter stage",      0.01,   3300.0),
    ("printed circuit board trace",     0.25,    200.0),
    ("fuse protection circuit",         6.0,      10.0),
    ("op-amp feedback resistor",        0.001,  10000.0),
    ("battery charger sense resistor",  2.0,       0.1),
]

# ---------------------------------------------------------------------------
# Chemistry  (actual g, theoretical g)  →  yield% = actual/theoretical × 100
# ---------------------------------------------------------------------------
CHEM_REACTION_SCENARIOS: List[Tuple[str, float, float]] = [
    ("aspirin synthesis reaction",           4.5,   5.0),
    ("biodiesel transesterification",       18.0,  20.0),
    ("nylon-6,6 polymerisation",             7.2,   8.0),
    ("copper sulfate crystallisation",      23.5,  25.0),
    ("ethanol fermentation",                 8.1,   9.0),
    ("hydrogen peroxide decomposition",     14.4,  16.0),
    ("sodium chloride precipitation",       19.6,  21.0),
    ("citric acid extraction",               6.3,   7.0),
    ("acetic acid esterification",          11.2,  14.0),
    ("calcium carbonate decomposition",     27.5,  30.0),
    ("ammonia Haber process batch",         34.0,  40.0),
    ("glucose oxidation reaction",           8.9,  10.0),
    ("iron oxide reduction smelting",       48.0,  52.0),
    ("methanol steam reforming",             5.6,   6.0),
    ("phenolphthalein indicator synthesis",  2.1,   2.5),
    ("indigo dye vat preparation",          12.5,  15.0),
    ("potassium nitrate recrystallisation", 38.0,  42.0),
    ("zinc displacement reaction",          19.0,  20.0),
    ("silver mirror reaction",               0.9,   1.0),
    ("iodine titration endpoint",            7.0,   8.0),
    ("biodegradable polymer synthesis",     16.0,  18.0),
    ("magnesium combustion product",         9.5,  10.0),
    ("starch hydrolysis experiment",        11.0,  12.5),
    ("aluminium anodisation bath",          55.0,  60.0),
    ("casein plastic moulding",              4.0,   4.5),
    ("soap saponification batch",           21.0,  24.0),
    ("fluorescent dye coupling",             3.6,   4.0),
    ("titanium dioxide photocatalysis",      7.2,   8.0),
    ("phosphoric acid esterification",      13.0,  14.0),
    ("bromine water addition reaction",      5.5,   6.0),
]

# ---------------------------------------------------------------------------
# Computer Science — scenarios whose stated operation model is O(n log n)
# ---------------------------------------------------------------------------
# IMPORTANT: Every scenario below is intentionally compatible with the same
# explicit estimate model T(n) = c * n * log2(n). The question states that model
# as an assumption; it does not claim that every implementation has identical
# constants or best/worst-case behaviour.
CS_ALGORITHM_SCENARIOS: List[Tuple[str, float, float]] = [
    ("merge_sort: comparison-count estimate", 1024.0, 1.0),
    ("heapsort: comparison-count estimate", 512.0, 1.0),
    ("quicksort_average: average-case comparison estimate", 2048.0, 1.0),
    ("huffman_heap: priority-queue tree construction", 1000.0, 1.0),
    ("radix2_fft: butterfly-operation estimate", 2048.0, 0.5),
    ("balanced_bst: construction from random distinct keys", 800.0, 1.5),
    ("avl_tree: construction by successive insertions", 1200.0, 1.0),
    ("tree_sort: average-case key comparison estimate", 1500.0, 1.0),
    ("b_tree: construction by successive insertions", 4096.0, 0.75),
    ("external_merge_sort: comparison work across merge levels", 5000.0, 0.8),
    ("merge_sort: comparison-count estimate for sensor records", 4096.0, 0.65),
    ("heapsort: comparison-count estimate for exam scores", 2048.0, 0.9),
    ("quicksort_average: average-case comparison estimate for files", 4096.0, 0.7),
    ("huffman_heap: priority-queue construction for symbols", 2048.0, 0.8),
    ("radix2_fft: butterfly-operation estimate for signal samples", 4096.0, 0.4),
    ("balanced_bst: construction from random database keys", 1600.0, 1.2),
    ("avl_tree: construction for indexed records", 2400.0, 0.85),
    ("tree_sort: average-case comparison estimate for inventory", 3000.0, 0.75),
    ("b_tree: construction for database index keys", 8192.0, 0.55),
    ("external_merge_sort: comparison work for log files", 10000.0, 0.5),
    ("merge_sort: comparison-count estimate for transactions", 8192.0, 0.6),
    ("heapsort: comparison-count estimate for measurements", 4096.0, 0.7),
    ("quicksort_average: average-case estimate for catalogue entries", 8192.0, 0.5),
    ("huffman_heap: priority-queue construction for a text corpus", 4096.0, 0.6),
    ("radix2_fft: butterfly-operation estimate for audio data", 8192.0, 0.3),
    ("balanced_bst: construction from random catalogue keys", 3200.0, 1.0),
    ("avl_tree: construction for telemetry records", 4800.0, 0.7),
    ("tree_sort: average-case estimate for product identifiers", 6000.0, 0.6),
    ("b_tree: construction for storage index entries", 16384.0, 0.4),
    ("external_merge_sort: comparison work for archival records", 20000.0, 0.35),
]

# ---------------------------------------------------------------------------
# Mathematics — all scenarios genuinely use a ratio or unit-rate relationship
# ---------------------------------------------------------------------------
MATH_SCENARIOS: List[Tuple[str, float, float]] = [
    ("unit_price: alloy purchase", 48.0, 6.0),
    ("map_scale: regional road map", 72.0, 9.0),
    ("gear_ratio: motor drive", 48.0, 6.0),
    ("aspect_ratio: display panel", 48.0, 18.0),
    ("recipe_ratio: flour per serving", 360.0, 12.0),
    ("slope: coordinate grid line", 24.0, 6.0),
    ("density: metal sample", 84.0, 12.0),
    ("productivity_rate: assembly line", 420.0, 7.0),
    ("fuel_economy: delivery vehicle", 360.0, 12.0),
    ("concentration: saline solution", 18.0, 3.0),
    ("unit_price: laboratory reagent", 63.0, 9.0),
    ("map_scale: hiking map", 120.0, 15.0),
    ("gear_ratio: conveyor gearbox", 60.0, 12.0),
    ("aspect_ratio: presentation screen", 64.0, 36.0),
    ("recipe_ratio: rice per portion", 500.0, 20.0),
    ("slope: ramp profile", 15.0, 5.0),
    ("density: liquid sample", 45.0, 15.0),
    ("productivity_rate: document scanning", 540.0, 9.0),
    ("fuel_economy: test vehicle", 420.0, 14.0),
    ("concentration: sugar solution", 32.0, 8.0),
    ("unit_price: electrical cable", 96.0, 8.0),
    ("map_scale: campus map", 45.0, 5.0),
    ("gear_ratio: robotics mechanism", 72.0, 9.0),
    ("aspect_ratio: camera sensor", 36.0, 24.0),
    ("recipe_ratio: spice mixture", 90.0, 15.0),
    ("slope: road gradient", 18.0, 12.0),
    ("density: polymer specimen", 96.0, 16.0),
    ("productivity_rate: component testing", 750.0, 15.0),
    ("fuel_economy: electric-generator fuel test", 525.0, 15.0),
    ("concentration: buffer solution", 27.0, 4.5),
]

MATH_SCENARIO_CONFIG = {
    "unit_price": {"unit_a": "$", "unit_b": "kg", "result_unit": "$/kg", "target": "unit price", "task": "unit-rate calculation"},
    "map_scale": {"unit_a": "km", "unit_b": "cm", "result_unit": "km/cm", "target": "map scale rate", "task": "map-scale ratio calculation"},
    "gear_ratio": {"unit_a": "teeth", "unit_b": "teeth", "result_unit": "ratio", "target": "gear ratio", "task": "mechanical ratio calculation"},
    "aspect_ratio": {"unit_a": "cm", "unit_b": "cm", "result_unit": "ratio", "target": "aspect ratio", "task": "aspect-ratio calculation"},
    "recipe_ratio": {"unit_a": "g", "unit_b": "servings", "result_unit": "g/serving", "target": "ingredient amount per serving", "task": "recipe proportion calculation"},
    "slope": {"unit_a": "units", "unit_b": "units", "result_unit": "slope", "target": "slope", "task": "gradient calculation"},
    "density": {"unit_a": "g", "unit_b": "cm^3", "result_unit": "g/cm^3", "target": "density", "task": "density calculation"},
    "productivity_rate": {"unit_a": "components", "unit_b": "hours", "result_unit": "components/hour", "target": "production rate", "task": "unit-rate calculation"},
    "fuel_economy": {"unit_a": "km", "unit_b": "L", "result_unit": "km/L", "target": "fuel economy", "task": "fuel-efficiency calculation"},
    "concentration": {"unit_a": "g", "unit_b": "L", "result_unit": "g/L", "target": "concentration", "task": "concentration calculation"},
}


# ---------------------------------------------------------------------------
# Domain dispatch helpers
# ---------------------------------------------------------------------------

def _get_domain_scenarios(domain: str) -> List[Tuple[str, float, float]]:
    d = domain.lower()
    if "computer" in d or d in {"cs", "algorithm"}:
        return CS_ALGORITHM_SCENARIOS
    if "electrical" in d or d in {"ee", "circuit"}:
        return EE_CIRCUIT_SCENARIOS
    if "chem" in d:
        return CHEM_REACTION_SCENARIOS
    if "math" in d:
        return MATH_SCENARIOS
    return PHYSICS_KINEMATICS_SCENARIOS


def _make_blueprint(
    domain: str,
    topic: str,
    obj_text: str,
    index: int,
    strategy: Optional[str] = None,
    bloom_level: str = "Apply",
) -> VariationBlueprint:
    """
    Build a domain-appropriate blueprint for any non-negative index.

    The first 30 positions use the authored base scenarios. Later cycles
    derive new, numerically valid parameter sets and identify them with a
    distinct scenario label. This prevents indexes 30, 60, ... from silently
    repeating the first cycle.

    The formulas remain unchanged; only their input parameters and contextual
    labels vary.
    """
    if index < 0:
        raise ValueError("Blueprint index cannot be negative.")

    domain_lower = domain.lower()
    strat = strategy or STRATEGIES[index % len(STRATEGIES)]
    scenarios = _get_domain_scenarios(domain)

    cycle, scenario_index = divmod(index, len(scenarios))
    scenario_name, param_a, param_b = scenarios[scenario_index]

    # Build additional cycles from the same domain-valid base examples.
    # Separate scaling factors keep the two parameters informative.
    if cycle > 0:
        scenario_name = f"{scenario_name} - variant set {cycle + 1}"

        if "electrical" in domain_lower or domain_lower in {"ee", "circuit"}:
            param_a = float(f"{param_a * (1.0 + 0.13 * cycle):.7g}")
            param_b = float(f"{param_b * (1.0 + 0.07 * cycle):.7g}")

        elif "chem" in domain_lower:
            scale = 1.0 + 0.11 * cycle
            param_a = round(param_a * scale, 1)
            param_b = round(param_b * scale, 1)
            # Preserve a chemically plausible actual yield below theoretical.
            if param_a >= param_b:
                param_a = round(max(0.1, param_b - 0.1), 1)

        elif "computer" in domain_lower or domain_lower in {"cs", "algorithm"}:
            param_a = max(2.0, round(param_a * (1.0 + 0.13 * cycle)))
            param_b = float(f"{param_b * (1.0 + 0.05 * cycle):.7g}")

        elif "math" in domain_lower:
            param_a = float(f"{param_a * (1.0 + 0.11 * cycle):.7g}")
            param_b = float(f"{param_b * (1.0 + 0.07 * cycle):.7g}")

        else:
            # Physics / kinematics and the default physical domain.
            param_a = max(1.0, round(param_a * (1.0 + 0.17 * cycle)))
            param_b = max(1.0, round(param_b * (1.0 + 0.09 * cycle)))

    # Physics reverse-variable tasks use the same kinematic relationship,
    # but ask for time rather than velocity.
    if "physics" in domain_lower and strat == "reverse_variable":
        distance = float(param_a)
        time_value = float(param_b)
        velocity = round(distance / max(time_value, 1e-12), 4)

        return VariationBlueprint(
            domain=domain,
            topic=topic,
            learning_objective=obj_text,
            formula="t = d / v",
            task_type="quantitative calculation",
            scenario=scenario_name,
            target_variable="time",
            known_variables={
                "distance": distance,
                "velocity": velocity,
            },
            units={
                "distance": "m",
                "velocity": "m/s",
                "time": "s",
            },
            strategy_name=strat,
            target_bloom_level=bloom_level,
        )

    if "computer" in domain_lower or domain_lower in {"cs", "algorithm"}:
        return VariationBlueprint(
            domain=domain,
            topic=topic,
            learning_objective=obj_text,
            formula="T(n) = c * n * log2(n)",
            task_type="n-log-n operation-count estimate under the explicitly stated model",
            scenario=scenario_name,
            target_variable="operation count",
            known_variables={
                "size": float(param_a),
                "constant": float(param_b),
            },
            units={
                "size": "elements",
                "operation_count": "operations",
            },
            strategy_name=strat,
            target_bloom_level=bloom_level,
        )

    if "electrical" in domain_lower or domain_lower in {"ee", "circuit"}:
        return VariationBlueprint(
            domain=domain,
            topic=topic,
            learning_objective=obj_text,
            formula="V = I * R",
            task_type="quantitative circuit calculation",
            scenario=scenario_name,
            target_variable="voltage",
            known_variables={
                "current": float(param_a),
                "resistance": float(param_b),
            },
            units={
                "current": "A",
                "resistance": "Ω",
                "voltage": "V",
            },
            strategy_name=strat,
            target_bloom_level=bloom_level,
        )

    if "chem" in domain_lower:
        return VariationBlueprint(
            domain=domain,
            topic=topic,
            learning_objective=obj_text,
            formula="yield = actual / theoretical * 100",
            task_type="quantitative chemistry calculation",
            scenario=scenario_name,
            target_variable="percent yield",
            known_variables={
                "actual": float(param_a),
                "theoretical": float(param_b),
            },
            units={
                "actual": "g",
                "theoretical": "g",
                "yield": "%",
            },
            strategy_name=strat,
            target_bloom_level=bloom_level,
        )

    if "math" in domain_lower:
        scenario_kind = scenario_name.split(":", 1)[0].strip().lower()
        config = MATH_SCENARIO_CONFIG.get(scenario_kind)
        if config is None:
            raise ValueError(f"Unsupported Mathematics blueprint scenario: {scenario_name!r}")
        return VariationBlueprint(
            domain=domain,
            topic=topic,
            learning_objective=obj_text,
            formula="result = parameter_a / parameter_b",
            task_type=config["task"],
            scenario=scenario_name,
            target_variable=config["target"],
            known_variables={
                "parameter_a": float(param_a),
                "parameter_b": float(param_b),
            },
            units={
                "parameter_a": config["unit_a"],
                "parameter_b": config["unit_b"],
                "result": config["result_unit"],
            },
            strategy_name=strat,
            target_bloom_level=bloom_level,
        )

    # Default: Physics kinematics — velocity.
    return VariationBlueprint(
        domain=domain,
        topic=topic,
        learning_objective=obj_text,
        formula="v = d / t",
        task_type="quantitative calculation",
        scenario=scenario_name,
        target_variable="velocity",
        known_variables={
            "distance": float(param_a),
            "time": float(param_b),
        },
        units={
            "distance": "m",
            "time": "s",
            "velocity": "m/s",
        },
        strategy_name=strat,
        target_bloom_level=bloom_level,
    )


# ---------------------------------------------------------------------------
# Abstract interface
# ---------------------------------------------------------------------------

class BlueprintGenerator(ABC):

    @abstractmethod
    def generate_blueprints(
        self,
        parsed: Optional[ParsedQuestion],
        objective: Optional[LearningObjective],
        count: int,
        start_index: int = 0,
    ) -> List[VariationBlueprint]:
        pass


# ---------------------------------------------------------------------------
# Default implementation
# ---------------------------------------------------------------------------

class DefaultBlueprintGenerator(BlueprintGenerator):

    def generate_blueprints(
        self,
        parsed: Optional[ParsedQuestion],
        objective: Optional[LearningObjective],
        count: int,
        start_index: int = 0,
    ) -> List[VariationBlueprint]:
        domain = parsed.domain if parsed else "Physics"
        topic = getattr(parsed, "concept", "Core Principles")
        obj_text = (
            objective.objective
            if objective
            else f"Apply domain principles of {domain} to solve quantitative problems."
        )
        bloom = getattr(objective, "blooms_level", "Apply") if objective else "Apply"

        blueprints: List[VariationBlueprint] = []
        for offset in range(count):
            index = start_index + offset
            bp = _make_blueprint(
                domain=domain,
                topic=topic,
                obj_text=obj_text,
                index=index,
                bloom_level=bloom,
            )
            blueprints.append(bp)
        return blueprints
