import json

import pytest

from eval.check_thresholds import main


@pytest.fixture
def reports(tmp_path):
    thresholds = tmp_path / "thresholds.yaml"
    thresholds.write_text("faithfulness: 0.8\ncorrect_refusal_rate: 0.9\n", encoding="utf-8")
    return thresholds, tmp_path / "latest.json", tmp_path / "refusals.json"


def _check(reports):
    thresholds, ragas, refusals = reports
    return main(
        ["--thresholds", str(thresholds), "--ragas", str(ragas), "--refusals", str(refusals)]
    )


def test_accepts_equal_or_higher_scores(reports):
    _, ragas, refusals = reports
    ragas.write_text('{"metrics":{"faithfulness":{"mean":0.8,"n_scored":10}}}', encoding="utf-8")
    refusals.write_text('{"correct_refusal_rate":0.95}', encoding="utf-8")
    assert _check(reports) == 0


def test_reports_both_regressions(reports, capsys):
    _, ragas, refusals = reports
    ragas.write_text('{"metrics":{"faithfulness":{"mean":0.79}}}', encoding="utf-8")
    refusals.write_text('{"correct_refusal_rate":0.88}', encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _check(reports)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "faithfulness · 0.79 abaixo do limiar de 0.8" in err
    assert "correct_refusal_rate · 0.88 abaixo do limiar de 0.9" in err


@pytest.mark.parametrize("mean", [None, "0.9", float("nan"), float("inf"), -0.1, 1.1, True])
def test_rejects_unavailable_or_invalid_scores(reports, capsys, mean):
    _, ragas, refusals = reports
    ragas.write_text(json.dumps({"metrics": {"faithfulness": {"mean": mean}}}), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _check(reports)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "faithfulness · valor ausente ou inválido" in err
    assert "correct_refusal_rate · valor ausente ou inválido" in err


def test_rejects_out_of_range_threshold(reports, capsys):
    thresholds, _, _ = reports
    thresholds.write_text("faithfulness: 1.5\ncorrect_refusal_rate: 0.9\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _check(reports)
    assert exc.value.code == 1
    assert "Falha ao ler os limiares" in capsys.readouterr().err
