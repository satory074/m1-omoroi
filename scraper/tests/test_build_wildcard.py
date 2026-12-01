"""ワイルドカード勝者の印(annotate_wildcards)と、準決勝の人数検証(validate_years)の不変条件。"""

from m1scraper.build_json import annotate_wildcards, validate_years

QF_PASS = {"third": "pass", "quarterfinal": "pass", "semifinal": "fail"}
QF_FAIL_ONLY = {"third": "pass", "quarterfinal": "fail"}


def _world(year, *rows):
    """年度ファイル1年分と、同じ results を持つ records を作る(build_years と同じく dict を共有)。"""
    records = []
    entries = []
    for cid, name, results in rows:
        res = dict(results)
        records.append({"id": cid, "name": name, "history": {str(year): {"no": cid, "results": res}}})
        entries.append({"id": cid, "name": name, "results": res})
    return {year: {"year": year, "source": "official-db", "entries": entries}}, records


def _marked(year_files):
    return [e["id"] for yf in year_files.values() for e in yf["entries"] if e.get("wildcard")]


def test_marks_only_the_listed_winner_once_even_after_db_rewrote_to_pass():
    # 公式DBが勝者の準々決勝を「通過」に書き換えた年: 結果からは分からないが、表の id に付く
    years, records = _world(
        2024,
        (1, "通過組", QF_PASS),
        (2, "勝者", QF_PASS),
        (3, "敗退組", QF_FAIL_ONLY),
    )
    winners, problems = annotate_wildcards(years, records, {"2024": {"id": 2, "name": "勝者"}})
    assert problems == []
    assert winners == {2024: 2}
    assert _marked(years) == [2]
    # コンビ詳細の束(history)にも同じ年だけ付く
    assert [r["id"] for r in records if r["history"]["2024"].get("wildcard")] == [2]


def test_listed_id_without_semifinal_is_not_marked():
    # 表の id の打ち間違い(準決勝に出ていない組)には印を付けず、警告する
    years, records = _world(2024, (1, "通過組", QF_PASS), (3, "敗退組", QF_FAIL_ONLY))
    winners, problems = annotate_wildcards(years, records, {"2024": {"id": 3, "name": "敗退組"}})
    assert winners == {}
    assert _marked(years) == []
    assert len(problems) == 1


def test_unlisted_year_uses_the_one_combi_that_went_from_fail_to_semifinal():
    # 新シーズン: 表に無くても「準々決勝 敗退 → 準決勝」の1組に付け、追記を促す
    years, records = _world(
        2027,
        (1, "通過組", QF_PASS),
        (2, "勝者", {"quarterfinal": "fail", "semifinal": "scheduled"}),
        (3, "敗退組", QF_FAIL_ONLY),
    )
    winners, problems = annotate_wildcards(years, records, {})
    assert winners == {2027: 2}
    assert _marked(years) == [2]
    assert len(problems) == 1


def test_validate_years_allows_one_extra_semifinalist_for_the_wildcard():
    years, records = _world(
        2026,
        (1, "通過組", {"third": "pass", "quarterfinal": "pass", "semifinal": "scheduled"}),
        (2, "勝者", {"third": "pass", "quarterfinal": "fail", "semifinal": "scheduled"}),
        (3, "敗退組", QF_FAIL_ONLY),
    )
    # 勝者が分からなければ「準決勝 2人 > 準々決勝 通過 1人」
    assert len(validate_years(years)) == 1
    winners, _ = annotate_wildcards(years, records, {"2026": {"id": 2, "name": "勝者"}})
    assert validate_years(years, winners) == []
