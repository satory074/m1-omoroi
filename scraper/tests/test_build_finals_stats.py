from m1scraper.build_json import (
    _comebacks,
    _reach_sets,
    _streak_info,
    _top_with_ties,
    build_finals_stats,
    build_rankings,
    build_round_stats,
    build_stats,
)


def test_top_with_ties_extends_boundary():
    items = [{"value": v} for v in (5, 4, 3, 3, 3, 2)]
    assert _top_with_ties(items, 3) == [{"value": v} for v in (5, 4, 3, 3, 3)]


def test_top_with_ties_passthrough_when_short():
    items = [{"value": 1}]
    assert _top_with_ties(items, 30) is items


def test_top_with_ties_exact_cut_without_tie():
    items = [{"value": v} for v in (5, 4, 3, 2)]
    assert _top_with_ties(items, 2) == [{"value": 5}, {"value": 4}]


def test_build_rankings_top_includes_boundary_ties():
    # 30位の値と同値の組は31位以降でもすべて含まれる
    records = []
    for i in range(40):
        records.append(
            {
                "id": i,
                "name": f"c{i:02d}",
                # 上位5組は2回、残り35組は1回準々決勝進出
                "history": {
                    "2020": {"results": {"quarterfinal": "fail"}},
                    **({"2021": {"results": {"quarterfinal": "fail"}}} if i < 5 else {}),
                },
            }
        )
    quarters = build_rankings(records)["mostQuarterfinals"]
    assert len(quarters) == 40  # 30で切らず、境界値1の同値35組を全部含む
    assert quarters[0]["value"] == 2 and quarters[-1]["value"] == 1


def test_build_rankings_semifinals_counted_regardless_of_result():
    """準決勝の進出は合否を問わない(通過・敗退・出場予定・敗者復活へ回った組も1回)。敗退 ≤ 進出 ≤ 準々決勝"""
    records = [
        {"id": 1, "name": "A", "history": {
            "2019": {"results": {"quarterfinal": "pass", "semifinal": "fail"}},
            "2020": {"results": {"quarterfinal": "pass", "semifinal": "fail", "playoff": "pass", "final": "fail"}},
            "2021": {"results": {"quarterfinal": "pass", "semifinal": "pass", "final": "champion"}},
            "2026": {"results": {"quarterfinal": "pass", "semifinal": "scheduled"}},
        }},
        {"id": 2, "name": "B", "history": {"2021": {"results": {"quarterfinal": "fail"}}}},
    ]
    r = build_rankings(records)
    semis = {x["name"]: x["value"] for x in r["mostSemifinals"]}
    assert semis == {"A": 4}  # 準決勝に出ていない B は載らない
    fails = {x["name"]: x["value"] for x in r["mostSemifinalFails"]}
    quarters = {x["name"]: x["value"] for x in r["mostQuarterfinals"]}
    assert all(fails.get(n, 0) <= v <= quarters[n] for n, v in semis.items())


def _finals(year, first, final, judges=None):
    return {
        "year": year,
        "judges": judges or [],
        "firstRound": [dict(r) for r in first],
        "finalRound": [dict(r) for r in final],
    }


def _stats(all_finals, records=None, champions=None):
    return build_finals_stats(all_finals, records or [], champions or {"champions": []})


def _names(s, rows):
    """roster の添字 → (年, 名前)。押すと出る名前の一覧が、数えた組そのものかを見る"""
    return [(s["roster"][i]["year"], s["roster"][i]["name"]) for i in rows]


def test_order_stats_denominator_skips_unknown_order_years():
    y1 = _finals(
        2005,
        [
            {"name": "A", "combiId": 1, "order": None, "total": 650, "rank": 1},
            {"name": "B", "combiId": 2, "order": None, "total": 640, "rank": 2},
        ],
        [{"name": "A", "combiId": 1, "votes": 4, "champion": True}],
    )
    y2 = _finals(
        2020,
        [
            {"name": "C", "combiId": 3, "order": 1, "total": 660, "rank": 1},
            {"name": "D", "combiId": 4, "order": 2, "total": 640, "rank": 2},
        ],
        [{"name": "C", "combiId": 3, "votes": 4, "champion": True, "order": 1}],
    )
    s = _stats([y1, y2])
    # order不明の2005年は分母に入らない
    assert [(r["order"], r["appearances"], r["finalists"], r["wins"]) for r in s["firstRoundOrderStats"]] == [
        (1, 1, 1, 1),
        (2, 1, 0, 0),
    ]
    assert s["firstRoundOrderStats"][0]["winners"] == [{"year": 2020, "name": "C", "combiId": 3}]
    assert [(r["order"], r["appearances"], r["wins"]) for r in s["finalOrderStats"]] == [(1, 1, 1)]
    # 名前の一覧は数えた行そのもの(出番の分からない2005年の A・B は入らない)
    one, two = s["firstRoundOrderStats"]
    assert _names(s, one["rows"]) == _names(s, one["finalRoundRows"]) == [(2020, "C")]
    assert _names(s, two["rows"]) == [(2020, "D")] and two["finalRoundRows"] == []
    assert _names(s, s["finalOrderStats"][0]["rows"]) == [(2020, "C")]


def test_champion_first_round_rank_distribution():
    years = []
    for year, rank in ((2001, 1), (2002, 1), (2003, 3)):
        rows = [
            {"name": f"w{year}", "combiId": year, "order": 1, "total": 650, "rank": rank},
            {"name": f"x{year}", "combiId": year * 10, "order": 2, "total": 660, "rank": 1 if rank != 1 else 2},
        ]
        years.append(
            _finals(year, rows, [{"name": f"w{year}", "combiId": year, "votes": 4, "champion": True}])
        )
    s = _stats(years)
    assert [(r["rank"], r["count"]) for r in s["championFirstRoundRank"]] == [(1, 2), (3, 1)]
    assert s["championFirstRoundRank"][1]["winners"] == [{"year": 2003, "name": "w2003", "combiId": 2003}]


def test_deviation_scores_and_rounded_tie_cut():
    # [660, 650, 640] → 偏差値 62.2 / 50.0 / 37.8
    y = _finals(
        2019,
        [
            {"name": "A", "combiId": 1, "order": 1, "total": 660, "rank": 1},
            {"name": "B", "combiId": 2, "order": 2, "total": 650, "rank": 2},
            {"name": "C", "combiId": 3, "order": 3, "total": 640, "rank": 3},
        ],
        [{"name": "A", "combiId": 1, "votes": 7, "champion": True}],
    )
    s = _stats([y])
    devs = {d["name"]: d["deviation"] for d in s["deviationScores"]}
    assert devs == {"A": 62.2, "B": 50.0, "C": 37.8}
    ranks = {d["name"]: d["rank"] for d in s["deviationScores"]}
    assert ranks == {"A": 1, "B": 2, "C": 3}


def test_deviation_same_rounded_value_shares_rank():
    # 同一年内で全組同点はσ=0でスキップ、2年構成で丸め後同値の順位共有を検証
    y1 = _finals(
        2001,
        [
            {"name": "A", "combiId": 1, "order": 1, "total": 660, "rank": 1},
            {"name": "B", "combiId": 2, "order": 2, "total": 640, "rank": 2},
        ],
        [],
    )
    y2 = _finals(
        2002,
        [
            {"name": "C", "combiId": 3, "order": 1, "total": 880, "rank": 1},
            {"name": "D", "combiId": 4, "order": 2, "total": 860, "rank": 2},
        ],
        [],
    )
    s = _stats([y1, y2])
    top = s["deviationScores"]
    # 2組ずつの年はどちらも 60.0 / 40.0 → 丸め後同値で順位共有
    assert [(d["deviation"], d["rank"]) for d in top] == [(60.0, 1), (60.0, 1), (40.0, 3), (40.0, 3)]


def test_deviation_scores_include_all_rows():
    # 全件表示: 上位20で切らない(3年×10組=30行がすべて残る)
    years = []
    for year in (2019, 2020, 2021):
        rows = [
            {"name": f"c{year}-{i}", "combiId": year * 100 + i, "order": i, "total": 600 + i, "rank": 11 - i}
            for i in range(1, 11)
        ]
        years.append(_finals(year, rows, []))
    s = _stats(years)
    assert len(s["deviationScores"]) == 30
    # 3年とも同じ得点分布なので各偏差値が3行ずつ同値 → 最下位グループは順位28
    assert s["deviationScores"][-1]["rank"] == 28


def test_deviation_skips_zero_sd_year():
    y = _finals(
        2003,
        [
            {"name": "A", "combiId": 1, "order": 1, "total": 650, "rank": 1},
            {"name": "B", "combiId": 2, "order": 2, "total": 650, "rank": 1},
        ],
        [],
    )
    assert _stats([y])["deviationScores"] == []


def test_final_round_appearances_combi_id_and_name_fallback():
    y1 = _finals(2002, [], [{"name": "笑い飯", "combiId": 900021, "votes": 0, "champion": False}])
    y2 = _finals(2003, [], [{"name": "笑い飯", "combiId": 900021, "votes": 3, "champion": False}])
    y3 = _finals(2004, [], [{"name": "無名コンビ", "combiId": None, "votes": 0, "champion": False}])
    records = [{"id": 900021, "name": "笑い飯", "history": {}}]
    s = _stats([y1, y2, y3], records)
    rows = {r["name"]: r for r in s["mostFinalRoundAppearances"]}
    assert rows["笑い飯"] == {"value": 2, "years": [2002, 2003], "name": "笑い飯", "id": 900021}
    assert rows["無名コンビ"]["value"] == 1 and rows["無名コンビ"]["id"] is None


def test_most_final_appearances_all_time_and_uncrowned():
    y1 = _finals(
        2002,
        [
            {"name": "笑い飯", "combiId": 900021, "total": 600, "rank": 1},
            {"name": "ドツボ", "combiId": 7, "total": 590, "rank": 2},
            {"name": "一発屋", "combiId": 9, "total": 580, "rank": 3},
        ],
        [{"name": "笑い飯", "combiId": 900021, "votes": 4, "champion": True}],
    )
    y2 = _finals(
        2003,
        [
            # combiId欠損でも全年からの名前逆引きが一意なら同一コンビに統合される
            {"name": "笑い飯", "combiId": None, "total": 610, "rank": 1},
            {"name": "ドツボ", "combiId": 7, "total": 605, "rank": 2},
        ],
        [{"name": "笑い飯", "combiId": None, "votes": 5, "champion": True}],
    )
    s = _stats([y1, y2], [{"id": 900021, "name": "笑い飯", "history": {}}])
    rows = {r["name"]: r for r in s["mostFinalAppearances"]}
    assert rows["笑い飯"] == {
        "value": 2, "years": [2002, 2003], "wins": 2, "name": "笑い飯", "id": 900021,
    }
    assert rows["ドツボ"]["wins"] == 0 and rows["一発屋"]["value"] == 1
    # 無冠の帝王: 2回以上進出かつ優勝なしのみ(1回きりの一発屋・優勝済みの笑い飯は対象外)
    assert [r["name"] for r in s["uncrownedKings"]] == ["ドツボ"]


def test_final_round_appearances_displays_current_db_name():
    # 改名(インディアンス→ちょんまげラーメン): 表示名は公式DBの現行名
    y = _finals(2021, [], [{"name": "インディアンス", "combiId": 649, "votes": 1, "champion": False}])
    records = [{"id": 649, "name": "ちょんまげラーメン", "history": {}}]
    s = _stats([y], records)
    assert s["mostFinalRoundAppearances"][0]["name"] == "ちょんまげラーメン"


def test_revival_stats_split_and_winners():
    y2001 = _finals(  # 制度前 → 分母に入らない
        2001,
        [{"name": "中川家", "combiId": 1, "total": 800, "rank": 1}],
        [{"name": "中川家", "combiId": 1, "votes": 6, "champion": True}],
    )
    y2007 = _finals(
        2007,
        [
            {"name": "サンド", "combiId": 2, "total": 650, "rank": 1, "revival": True},
            {"name": "トータル", "combiId": 3, "total": 640, "rank": 2},
            {"name": "キング", "combiId": 4, "total": 600, "rank": 3},
        ],
        [
            {"name": "サンド", "combiId": 2, "votes": 4, "champion": True},
            {"name": "トータル", "combiId": 3, "votes": 3, "champion": False},
        ],
    )
    s = _stats([y2001, y2007])
    rs = s["revivalStats"]
    assert rs["sinceYear"] == 2002
    counts = lambda b: {k: b[k] for k in ("appearances", "finalists", "wins")}
    assert counts(rs["revival"]) == {"appearances": 1, "finalists": 1, "wins": 1}
    assert counts(rs["straight"]) == {"appearances": 2, "finalists": 1, "wins": 0}
    # 名前の一覧: 制度前の2001年は入らない
    rv, st = rs["revival"], rs["straight"]
    assert _names(s, rv["rows"]) == _names(s, rv["finalRoundRows"]) == _names(s, rv["winRows"]) == [(2007, "サンド")]
    assert _names(s, st["rows"]) == [(2007, "トータル"), (2007, "キング")]
    assert _names(s, st["finalRoundRows"]) == [(2007, "トータル")] and st["winRows"] == []
    assert rs["winners"] == [{"year": 2007, "name": "サンド", "combiId": 2}]


def test_champion_nth_final_distribution():
    years = []
    for year, nth in ((2015, 1), (2016, 1), (2017, 3)):
        years.append(
            _finals(
                year,
                [{"name": f"w{year}", "combiId": year, "total": 650, "rank": 1, "finalAppearance": nth}],
                [{"name": f"w{year}", "combiId": year, "votes": 4, "champion": True}],
            )
        )
    s = _stats(years)
    assert [(r["n"], r["count"]) for r in s["championNthFinal"]] == [(1, 2), (3, 1)]
    assert s["championNthFinal"][1]["winners"] == [{"year": 2017, "name": "w2017", "combiId": 2017}]


def test_name_length_stats():
    y = _finals(
        2020,
        [
            {"name": "和牛", "combiId": 1, "total": 650, "rank": 1},
            {"name": "オズワルド", "combiId": 2, "total": 640, "rank": 2},
        ],
        [{"name": "和牛", "combiId": 1, "votes": 4, "champion": True}],
    )
    records = [
        {"id": 1, "name": "和牛", "history": {}},
        {"id": 2, "name": "オズワルド", "history": {}},
        {"id": 3, "name": "ミキ", "history": {}},
        {"id": 4, "name": "Ｄｏｎ　浅草", "history": {}},  # NFKC+空白除去で5文字
    ]
    s = _stats([y], records)
    rows = {r["length"]: r for r in s["nameLengthStats"]}
    assert rows[2] == {
        "length": 2, "entrants": 2, "finalists": 1, "champions": 1,
        "finalCombis": [{"name": "和牛", "combiId": 1}], "championCombis": [{"name": "和牛", "combiId": 1}],
    }
    assert rows[5] == {
        "length": 5, "entrants": 2, "finalists": 1, "champions": 0,
        "finalCombis": [{"name": "オズワルド", "combiId": 2}], "championCombis": [],
    }


def test_agency_normalization_and_excluded_count():
    y = _finals(
        2020,
        [
            {"name": "A", "combiId": 1, "order": 1, "total": 650, "rank": 1},
            {"name": "B", "combiId": 2, "order": 2, "total": 640, "rank": 2},
            {"name": "C", "combiId": 3, "order": 3, "total": 630, "rank": 3},
            {"name": "D", "combiId": None, "order": 4, "total": 620, "rank": 4},
        ],
        [],
    )
    records = [
        {"id": 1, "name": "A", "belong": "プロ（吉本興業）", "history": {}},
        {"id": 2, "name": "B", "belong": "吉本興業", "history": {}},  # レガシー生文字列
        {"id": 3, "name": "C", "belong": "アマチュア", "history": {}},
    ]
    s = _stats([y], records)
    rows = {r["agency"]: r for r in s["agencyFinals"]}
    assert rows["吉本興業"] == {
        "agency": "吉本興業", "value": 2, "combis": 2,
        "names": [{"name": "A", "combiId": 1, "n": 1}, {"name": "B", "combiId": 2, "n": 1}],
    }
    assert rows["アマチュア"]["value"] == 1
    assert s["agencyFinalsExcluded"] == 1


def test_formation_years_spans_and_unknown():
    records = [
        {
            "id": 1,
            "name": "A",
            "formed": 2010,
            "history": {
                "2015": {"results": {"semifinal": "fail", "quarterfinal": "pass"}},
                "2020": {"results": {"final": "fail", "semifinal": "pass", "quarterfinal": "pass"}},
            },
        },
        {
            "id": 2,
            "name": "B",
            "formed": None,  # 結成年不明
            "history": {"2015": {"results": {"semifinal": "fail"}}},
        },
    ]
    champions = {"champions": [{"year": 2018, "name": "霜降り明星", "formed": 2013, "id": 9}]}
    s = _stats([], records, champions)
    f = s["formationYears"]
    # 決勝の得点表がまだ無い年の決勝進出も、名簿に足して名前を出す
    assert [(r["years"], r["count"], _names(s, r["rows"])) for r in f["final"]] == [(10, 1, [(2020, "A")])]
    assert f["semifinal"] == [{"years": 5, "count": 1}, {"years": 10, "count": 1}]
    assert f["quarterfinal"] == [{"years": 5, "count": 1}, {"years": 10, "count": 1}]
    assert f["unknownFormed"] == {"quarterfinal": 0, "semifinal": 1, "final": 0}
    assert f["champion"] == [
        {"years": 5, "count": 1, "combis": [{"year": 2018, "name": "霜降り明星", "combiId": 9}]}
    ]


# --- 2026-11 追加: 連続進出・ラストイヤー・1人あたり平均点・顔ぶれの推移・シード比較 ---


def _row(name, cid, total, scores=None, rank=None):
    return {"name": name, "combiId": cid, "total": total, "scores": scores or [], "rank": rank}


def test_final_streak_counts_held_tournaments_across_hiatus():
    # 2011〜2014は大会が無いので 2009・2010・2015 は「3大会連続」。2017 は 2016 を挟むので途切れる
    years = [2009, 2010, 2015, 2016, 2017]
    present = {2009: True, 2010: True, 2015: True, 2016: False, 2017: True}
    finals = [
        _finals(y, [_row("A", 1, 600)] * present[y] + [_row(f"x{y}", 100 + y, 500)], [])
        for y in years
    ]
    s = _stats(finals)
    a = next(r for r in s["finalStreaks"] if r["id"] == 1)
    assert (a["value"], a["start"], a["end"], a["ongoing"]) == (3, 2009, 2015, False)
    # 連続の長さは出場回数を超えない
    assert a["value"] <= sum(present.values())
    rep = s["repeatFinalists"]
    assert rep["back"] <= rep["pairs"]


def test_last_year_finalists_match_eligibility_limit():
    records = [
        {"id": 1, "name": "A", "formed": 1994, "history": {}},  # 2004 = 結成10年(第1期の上限)
        {"id": 2, "name": "B", "formed": 2002, "history": {}},  # 2017 = 結成15年(第2期の上限)
        {"id": 3, "name": "C", "formed": 2003, "history": {}},  # 2017 = 14年(ラストイヤーではない)
    ]
    finals = [
        _finals(2004, [_row("A", 1, 673)], [{"name": "A", "combiId": 1, "champion": True}]),
        _finals(2017, [_row("B", 2, 645), _row("C", 3, 656)], [{"name": "C", "combiId": 3}]),
    ]
    ly = _stats(finals, records)["lastYearFinalists"]
    limit = {2004: 10, 2017: 15}
    assert {r["name"] for r in ly["rows"]} == {"A", "B"}
    assert all(r["year"] - r["formed"] == limit[r["year"]] for r in ly["rows"])
    b = next(r for r in ly["rows"] if r["name"] == "B")
    # 1本目の順位は合計点から数える(rank 欄は使わない)
    assert b["rank"] == 2 and b["finalRound"] is False
    assert ly["finalists"] == 3 and ly["champions"] == 1


def test_per_judge_average_excludes_venue_columns():
    first = [_row("A", 1, 380, [100, 100, 90, 90])]
    finals = [_finals(2001, first, [], judges=["大阪", "札幌", "松本", "紳助"])]
    s = build_finals_stats(
        finals, [], {"champions": []}, venues={"2001": ["大阪", "札幌"]}
    )
    top = s["perJudgeTop"][0]
    assert top["judges"] == 2 and top["perJudge"] == 90.0
    assert all(0 <= r["perJudge"] <= 100 for r in s["perJudgeTop"])


def test_finalists_by_year_buckets_cover_every_finalist():
    records = [
        {"id": 1, "name": "A", "formed": 2010, "belong": "プロ（吉本興業）",
         "members": [{"from": "大阪府", "birth": "1990年01月01日"}, {"from": "兵庫県", "birth": "1990年12月31日"}]},
        {"id": 2, "name": "B", "formed": 2012, "belong": "プロ（吉本興業/フリー）",
         "members": [{"from": "大阪府"}, {"from": "東京都"}]},
        {"id": 3, "name": "C", "formed": 2008, "belong": "プロ（マセキ芸能社）",
         "members": [{"from": "茨城県"}, {"from": None}]},
    ]
    first = [_row("A", 1, 600), _row("B", 2, 590), _row("C", 3, 580), _row("D", None, 570)]
    s = build_finals_stats(
        [_finals(2020, first, [])], records, {"champions": []}, finals_dates={2020: (2020, 12, 20)}
    )
    y = s["finalistsByYear"][0]
    assert sum(y["kansai"].values()) == y["n"] == 4
    assert sum(y["yoshimoto"].values()) == y["n"]
    assert y["kansai"] == {"all": 1, "some": 1, "none": 0, "unknown": 2}
    assert y["yoshimoto"] == {"yes": 2, "no": 1, "unknown": 1}
    # 誕生日が決勝日(12/20)より後の人は1つ若い: 30歳 と 29歳
    assert y["meanAge"] == 29.5 and y["ageN"] == 2


def test_last_year_entrants_are_formed_limit_years_ago():
    records = [
        {"id": 1, "name": "A", "formed": 2011,
         "history": {"2025": {"results": {"semifinal": "fail"}},
                     "2026": {"results": {"first": "seed_pass", "quarterfinal": "scheduled"}}}},
        {"id": 2, "name": "B", "formed": 2011, "history": {"2026": {"results": {"first": "fail"}}}},
        {"id": 3, "name": "C", "formed": 2012, "history": {"2026": {"results": {"first": "pass"}}}},
        {"id": 4, "name": "D", "formed": 2011, "history": {"2025": {"results": {"first": "fail"}}}},
    ]
    ly = build_rankings(records)["lastYearEntrants"]
    assert ly["year"] == 2026
    assert all(c["formed"] == ly["year"] - ly["limit"] for c in ly["combis"])
    # 今年エントリーした組だけ・到達の深い順
    assert [c["name"] for c in ly["combis"]] == ["A", "B"]
    assert ly["combis"][0]["round"] == "quarterfinal" and ly["combis"][0]["result"] == "scheduled"


def test_semifinals_before_first_final_is_at_least_one():
    """決勝に進んだ組は、その年までに準決勝の記録が必ず1回以上ある(敗者復活の組も)。後の年は数えない。"""
    finals = [_finals(y, [], []) for y in (2002, 2003, 2004, 2005, 2007, 2016)]
    records = [
        {"id": 1, "name": "A", "history": {
            "2003": {"results": {"semifinal": "fail"}},
            "2004": {"results": {"semifinal": "fail"}},
            "2005": {"results": {"semifinal": "pass", "final": "fail"}},
            "2007": {"results": {"semifinal": "pass", "final": "fail"}},
        }},
        {"id": 2, "name": "B", "history": {
            "2016": {"results": {"semifinal": "fail", "playoff": "pass", "final": "fail"}},
        }},
        {"id": 3, "name": "C", "history": {"2002": {"results": {"semifinal": "pass", "final": "champion"}}}},
    ]
    s = _stats(finals, records)["semifinalsBeforeFirstFinal"]
    reached = {c["name"]: r["n"] for r in s["dist"] for c in r["combis"]}
    assert reached == {"A": 3, "B": 1, "C": 1}
    assert all(r["n"] >= 1 and r["count"] <= r["attempts"] for r in s["dist"])


def test_formation_reach_counts_later_rounds_and_is_monotone():
    """到達は「その回戦かそれより先」。どの行も 決勝 ≤ 準決勝 ≤ 準々決勝 ≤ 3回戦 ≤ 分母。"""
    def entry(formed, **results):
        return {"id": None, "formed": formed, "results": results}

    year_files = {
        # 2020年は3回戦が無い: 準々決勝に出た組は3回戦以降にも入る
        2020: {"source": "db", "entries": [
            entry(2010, first="seed_pass", second="pass", quarterfinal="fail"),
            entry(2010, first="fail"),
            entry(2010, first="absent"),            # 欠席だけ → 分母に入れない
            entry(None, first="fail"),              # 結成年なし
            entry(2025, first="fail"),              # 年数が負
            entry(2015, final="champion"),          # 王者(大会が終わった印)
        ]},
        # 王者の居ない年(進行中)は数えない
        2026: {"source": "db", "entries": [entry(2016, first="pass", second="scheduled")]},
    }
    fr = build_stats(year_files)["formationReach"]
    assert fr["excludedYears"] == [2026]
    ten = next(r for r in fr["rows"] if r["years"] == 10)
    assert ten["entries"] == 2 and ten["reached"]["third"] == 1 and ten["reached"]["quarterfinal"] == 1
    assert fr["excluded"]["noResult"] == 1
    assert fr["excluded"]["unknownFormed"] == 1 and fr["excluded"]["outOfRange"] == 1
    for r in fr["rows"]:
        R = r["reached"]
        assert R["final"] <= R["semifinal"] <= R["quarterfinal"] <= R["third"] <= r["entries"]


# --- 回戦の到達: 連続・返り咲き(build_rankings / _reach_sets / _comebacks) ---


def _year(entries, done=True):
    """年度ファイル1年分。done なら王者の行を足して「終わった大会」にする"""
    rows = [dict(e) for e in entries]
    if done:
        rows.append({"id": 999, "name": "王者", "results": {"semifinal": "pass", "final": "champion"}})
    return {"source": "official-archive", "entries": rows}


def test_comeback_counts_tournaments_across_the_hiatus():
    """休止(2011〜2014)をまたぐ2010→2015は1大会ぶり(=連続)。返り咲きは大会数と年数の両方を返す"""
    sf = {"semifinal": "fail"}
    year_files = {
        2009: _year([{"id": 1, "name": "X", "results": sf}]),
        2010: _year([{"id": 2, "name": "Y", "results": sf}]),
        2015: _year([{"id": 2, "name": "Y", "results": sf}]),
        2016: _year([{"id": 1, "name": "X", "results": sf}]),
    }
    sets = _reach_sets(year_files, "semifinal", 2001, {})
    rows = {r["name"]: r for r in _comebacks(sets, 30)}
    assert "Y" not in rows  # 2010→2015 は前の大会にも居た(返り咲きではない)
    assert (rows["X"]["value"], rows["X"]["span"], rows["X"]["from"], rows["X"]["to"]) == (3, 7, 2009, 2016)
    held = sorted(sets)
    assert _streak_info([2010, 2015], held, 2016)[:3] == (2, 2010, 2015)


def test_reach_merges_archive_duplicates_and_counts_skipped_rounds():
    """アーカイブで表記違いの2行は1組。3回戦の無かった2020年の準々決勝進出も3回戦に数える"""
    year_files = {
        2008: _year(
            [
                {"id": 5, "name": "NON STYLE", "results": {"semifinal": "pass", "final": "champion"}},
                {"id": None, "name": "ＮＯＮ ＳＴＹＬＥ", "results": {"semifinal": "fail_inferred"}},
            ],
            done=False,
        )
    }
    assert list(_reach_sets(year_files, "semifinal", 2001, {5: "NON STYLE"})[2008]) == [5]

    records = [
        {"id": 1, "name": "A", "history": {
            "2019": {"results": {"third": "pass", "quarterfinal": "fail"}},
            "2020": {"results": {"quarterfinal": "fail"}},  # 2020年は準々決勝から
            "2021": {"results": {"third": "fail"}},
        }},
    ]
    row = build_rankings(records)["mostThirds"][0]
    assert (row["value"], row["streak"], row["ongoing"]) == (3, 3, True)


def test_reach_rankings_keep_streak_leaders_outside_count_top():
    """連続 ≤ 回数。回数の上位30組に入らない組も、連続の上位なら表に入る(連続順の表に出すため)"""
    def rec(i, years):
        return {"id": i, "name": f"c{i:02d}", "history": {str(y): {"results": {"semifinal": "fail"}} for y in years}}

    records = [rec(i, (2015, 2017, 2019)) for i in range(31)]  # 3回・連続1年
    records.append(rec(100, (2015, 2016)))  # 2回・2年連続
    records.append(rec(101, (2018,)))  # 2018年も大会として並べるため
    table = build_rankings(records)["mostSemifinals"]
    assert all(r["streak"] <= r["value"] for r in table)
    z = next(r for r in table if r["id"] == 100)
    assert (z["rank"], z["streakRank"], z["from"], z["to"]) == (32, 1, 2015, 2016)


def test_schedule_stats_keep_wildcard_out_of_judged_counts():
    """ワイルドカードの勝者は準決勝の出番・ブロックの行に入れず別の行。準々決勝で「通過」に書き換えられていても
    準決勝進出(審査で選ばれた組)には数えない。出番は日程の並び(1番手=ワイルドカード)"""
    entries = [
        {"id": 1, "name": "WC", "results": {"quarterfinal": "pass", "semifinal": "fail"}},
        {"id": 2, "name": "B", "results": {"quarterfinal": "pass", "semifinal": "pass", "final": "champion"}},
        {"id": 3, "name": "C", "results": {"quarterfinal": "pass", "semifinal": "fail"}},
        {"id": 4, "name": "D", "results": {"quarterfinal": "fail"}},
    ]
    year_files = {2023: {"source": "official-archive", "entries": entries}}
    seasons = {
        2023: {
            "year": 2023,
            "rounds": {
                "quarterfinal": [{"id": "10", "area": "大阪", "entrants": ["1", "2", "3", "4"]}],
                "semifinal": [{"id": "11", "entrants": ["1", "2", "3"], "groups": ["A", "A", "B"]}],
            },
        }
    }
    sch = build_round_stats(year_files, {}, seasons, {2023: 1})["schedule"]
    assert (sch["semifinalWildcard"]["n"], sch["semifinalWildcard"]["next"]) == (1, 0)
    assert [(b["key"], b["n"], b["next"]) for b in sch["semifinalOrder"]] == [("2", 1, 1), ("3", 1, 0)]
    assert [(b["key"], b["n"], b["next"]) for b in sch["semifinalBlocks"]] == [("A", 1, 1), ("B", 1, 0)]
    venue = sch["quarterfinalVenues"][0]
    assert (venue["area"], venue["n"], venue["next"], venue["final"]) == ("大阪", 4, 2, 1)
    order = {b["key"]: (b["n"], b["next"]) for b in sch["quarterfinalOrder"]}
    assert order["top"] == (1, 0) and order["tori"] == (1, 0)
    assert sum(order[k][0] for k in ("q1", "q2", "q3", "q4")) == 4
