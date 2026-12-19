from pathlib import Path

import pymupdf

from app.core.schemas import SourceRef
from app.ingestion.manifest import load_manifest
from eval.retrieval_eval import load_golden
from eval.validate_dataset import validate_datasets


def test_examples_match_manifest_without_local_pdfs(tmp_path):
    manifest = load_manifest("data/manifest.yaml")
    paths = sorted(Path("eval/datasets").glob("*.example.jsonl"))

    count, errors, warnings = validate_datasets(paths, manifest, tmp_path)

    assert count == 6
    assert errors == []
    assert len(warnings) == 2
    assert {len(load_golden(path)) for path in paths} == {3}
    assert all(item.id.startswith("exemplo-") for path in paths for item in load_golden(path))


def test_reports_all_invalid_lines_and_checks_physical_pages(tmp_path):
    manifest = load_manifest("data/manifest.yaml")
    item = load_golden("eval/datasets/golden.example.jsonl")[0]
    doc = item.sources[0].doc
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.new_page()
        pdf.save(tmp_path / doc)
    dataset = tmp_path / "mixed.jsonl"
    dataset.write_text(
        "\n".join(
            [
                "",
                item.model_dump_json(),
                item.model_copy(
                    update={"sources": [*item.sources, SourceRef(doc="unknown.pdf", pages=[1])]}
                ).model_dump_json(),
                item.model_copy(
                    update={"sources": [*item.sources, SourceRef(doc=doc, pages=[3])]}
                ).model_dump_json(),
                item.model_copy(
                    update={"sources": [item.sources[0].model_copy(update={"pages": [0]})]}
                ).model_dump_json(),
                "{",
            ]
        ),
        encoding="utf-8",
    )

    count, errors, warnings = validate_datasets([dataset], manifest, tmp_path)

    assert count == 5
    assert len(errors) == 4
    assert not warnings
    assert f"{dataset}:3: documento ausente" in errors[0]
    assert f"{dataset}:4: páginas inexistentes" in errors[1]
    assert f"{dataset}:5: item inválido" in errors[2]
    assert f"{dataset}:6: item inválido" in errors[3]


def test_corrupt_pdf_is_an_error(tmp_path):
    manifest = load_manifest("data/manifest.yaml")
    path = Path("eval/datasets/golden.example.jsonl")
    item = load_golden(path)[0]
    (tmp_path / item.sources[0].doc).write_bytes(b"invalid PDF")

    _, errors, warnings = validate_datasets([path], manifest, tmp_path)

    assert len(errors) == 1
    assert "erro ao ler" in errors[0]
    assert len(warnings) == 1
