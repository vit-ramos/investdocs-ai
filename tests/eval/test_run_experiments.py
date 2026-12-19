import pytest

from eval import run_experiments


@pytest.mark.parametrize("with_faithfulness", [False, True])
def test_dry_run_writes_comparative_report_offline(tmp_path, monkeypatch, with_faithfulness):
    def unexpected(*args, **kwargs):
        pytest.fail("Dry run must only use fakes")

    monkeypatch.setattr(run_experiments, "build_retriever", unexpected)
    monkeypatch.setattr(run_experiments, "build_scorer", unexpected)
    monkeypatch.setattr(run_experiments.Container, "embedder", unexpected)
    args = ["--dry-run", "--subset", "2", "--out-dir", str(tmp_path)]
    if with_faithfulness:
        args.append("--faithfulness")
    assert run_experiments.main(args) == 0

    (path,) = tmp_path.glob("*_dry-run_experiments.md")
    report = path.read_text(encoding="utf-8")
    assert "As pontuações são sintéticas." in report
    assert "source_recall@5" in report
    score = "1.000" if with_faithfulness else "—"
    for name, retrieval, reranker in (
        ("vector", "vector", "none"),
        ("bm25", "bm25", "none"),
        ("hybrid", "hybrid", "none"),
        ("hybrid+rerank", "hybrid", "bge"),
    ):
        assert f"| {name} | {retrieval} | {reranker} | 1.000 | 1.000 | 1.000 | {score} |" in report
    assert "hit@5 de 1.000 para 1.000 (`hybrid` → `hybrid+rerank`)" in report


def test_experiments_reject_unknown_reranker(tmp_path):
    config = tmp_path / "invalid.yaml"
    config.write_text(
        "experiments: [{name: invalid, retrieval: hybrid, reranker: unknown}]",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="reranker"):
        run_experiments.load_experiments(config)
