"""先回りの結果(overrides/season_results.json)は、公式DBに結果がある回戦を上書きしない。"""

from m1scraper.build_json import apply_season_results


def test_公式の結果は上書きせず_出場予定と空の回戦だけ埋める():
    records = [
        {"id": 1, "history": {"2026": {"results": {"semifinal": "fail", "playoff": "scheduled"}}}},
        {"id": 2, "history": {"2026": {"results": {"playoff": "pass", "final": "fail"}}}},  # 公式が先に更新された組
        {"id": 3, "history": {"2025": {"results": {"final": "fail"}}}},  # その年の履歴が無い組
    ]
    overrides = {"2026": {"_source": "x", "playoff": {"pass": [1], "fail": [2]}, "final": {"fail": [1, 2, 3]}}}
    report = apply_season_results(records, overrides)["2026"]
    assert records[0]["history"]["2026"]["results"] == {"semifinal": "fail", "playoff": "pass", "final": "fail"}
    assert records[1]["history"]["2026"]["results"] == {"playoff": "pass", "final": "fail"}  # 公式のまま
    assert "2026" not in records[2]["history"]
    assert (report["filled"], report["caught_up"], len(report["conflicts"]), report["missing"]) == (2, 1, 1, [3])
