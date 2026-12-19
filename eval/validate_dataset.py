"""Validate JSONL evaluation items against the manifest and available local PDFs."""

import argparse
from collections.abc import Sequence
from pathlib import Path

import pymupdf
import yaml
from pydantic import ValidationError

from app.core.schemas import GoldenItem
from app.ingestion.manifest import Manifest, load_manifest

GOLDEN_PATH = Path("eval/datasets/golden.jsonl")
ADVERSARIAL_PATH = Path("eval/datasets/adversarial.jsonl")


def validate_datasets(
    paths: Sequence[Path], manifest: Manifest, raw_dir: Path
) -> tuple[int, list[str], list[str]]:
    """Return the number of items read, validation errors and missing-PDF warnings."""
    documents = {entry.filename for entry in manifest.documents}
    page_counts: dict[str, int | None] = {}
    missing: list[str] = []
    errors: list[str] = []
    count = 0
    for path in paths:
        try:
            with path.open(encoding="utf-8") as handle:
                for lineno, line in enumerate(handle, start=1):
                    if not line.strip():
                        continue
                    count += 1
                    location = f"{path}:{lineno}"
                    try:
                        item = GoldenItem.model_validate_json(line)
                    except ValidationError as exc:
                        errors.append(f"{location}: item inválido ({exc})")
                        continue
                    for source in item.sources:
                        if source.doc not in documents:
                            errors.append(
                                f"{location}: documento ausente do manifesto ({source.doc})"
                            )
                            continue
                        if source.doc not in page_counts:
                            pdf = raw_dir / source.doc
                            page_counts[source.doc] = None
                            try:
                                pdf.stat()
                                with pymupdf.open(pdf) as document:
                                    if not document.is_pdf:
                                        raise ValueError("o arquivo não é um PDF")
                                    page_counts[source.doc] = document.page_count
                            except FileNotFoundError:
                                missing.append(f"PDF ausente, páginas não verificadas ({pdf})")
                            except (OSError, RuntimeError, ValueError) as exc:
                                errors.append(f"{location}: erro ao ler {pdf} ({exc})")
                        last_page = page_counts[source.doc]
                        if last_page is not None:
                            invalid = sorted({page for page in source.pages if page > last_page})
                            if invalid:
                                errors.append(
                                    f"{location}: páginas inexistentes em {source.doc} "
                                    f"({invalid}, total de páginas: {last_page})"
                                )
        except (OSError, UnicodeError) as exc:
            errors.append(f"{path}: falha ao ler o conjunto ({exc})")
    return count, errors, missing


def main() -> int:
    parser = argparse.ArgumentParser(description="Valida conjuntos de avaliação em JSONL.")
    parser.add_argument("datasets", metavar="JSONL", nargs="*", type=Path)
    parser.add_argument("--manifest", type=Path, default=Path("data/manifest.yaml"))
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    try:
        manifest = load_manifest(args.manifest)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.exit(1, f"Falha ao ler o manifesto {args.manifest} ({exc})\n")
    count, errors, warnings = validate_datasets(
        args.datasets or [GOLDEN_PATH, ADVERSARIAL_PATH], manifest, args.raw_dir
    )
    for warning in warnings:
        print(f"Aviso: {warning}")
    for error in errors:
        print(error)
    print(f"Itens verificados: {count}. Erros: {len(errors)}.")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
