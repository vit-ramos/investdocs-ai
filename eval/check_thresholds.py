"""Check the smoke evaluation reports against their minimum passing scores."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from eval.report import RESULTS_DIR

THRESHOLDS_PATH = Path(__file__).with_name("thresholds.yaml")
Rate = Annotated[float, Field(strict=True, ge=0.0, le=1.0)]
_rate = TypeAdapter(Rate)


class Thresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    faithfulness: Rate
    correct_refusal_rate: Rate


def check_thresholds(thresholds: Path, ragas: Path, refusals: Path) -> list[str]:
    """Read both reports and return all violations, including unavailable metrics."""
    limits = Thresholds.model_validate(yaml.safe_load(thresholds.read_text(encoding="utf-8")))
    checks = (
        ("faithfulness", limits.faithfulness, ragas, ("metrics", "faithfulness", "mean")),
        ("correct_refusal_rate", limits.correct_refusal_rate, refusals, ("correct_refusal_rate",)),
    )
    failures = []
    for metric, limit, path, keys in checks:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            for key in keys:
                value = value[key]
            actual = _rate.validate_python(value)
        except (OSError, KeyError, TypeError, ValueError):
            failures.append(f"{metric} · valor ausente ou inválido em {path}.")
            continue
        if actual < limit:
            failures.append(f"{metric} · {actual:g} abaixo do limiar de {limit:g}.")
    return failures


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verifica os limiares da avaliação de fumaça.")
    parser.add_argument("--thresholds", type=Path, default=THRESHOLDS_PATH)
    parser.add_argument("--ragas", type=Path, default=RESULTS_DIR / "latest.json")
    parser.add_argument("--refusals", type=Path, default=RESULTS_DIR / "refusals.json")
    args = parser.parse_args(argv)
    try:
        failures = check_thresholds(args.thresholds, args.ragas, args.refusals)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.exit(1, f"Falha ao ler os limiares ({exc})\n")
    if failures:
        parser.exit(1, "\n".join(failures) + "\n")
    print("Faithfulness e taxa de recusas corretas atingiram os limiares.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
