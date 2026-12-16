import random

from m1scraper.build_json import (
    _agreement_pct,
    _pair_agreement,
    attach_announced_judges,
    build_judges_stats,
    upcoming_judges,
)

OV = {
    "venues": {"2001": ["大阪", "札幌", "福岡"]},
    "names": {
        "オ｜ル巨人": "オール巨人",
        "巨人": "オール巨人",
        "松本人志": "松本人志",
        "松本": "松本人志",
    },
    "byYear": {},
}


def _finals(year, judges, first, final=()):
    return {
        "year": year,
        "judges": judges,
        "firstRound": [dict(r) for r in first],
        "finalRound": [dict(r) for r in final],
    }


def test_venue_columns_excluded_and_diff_top_low():
    y = _finals(
        2001,
        ["大阪", "札幌", "福岡", "松本人志", "オ｜ル巨人"],
        [
            # 会場票(先頭3列)は個人審査員の統計から除外される
            {"name": "A", "combiId": 1, "scores": [100, 100, 100, 90, 80], "total": 470},
            {"name": "B", "combiId": 2, "scores": [50, 50, 50, 80, 70], "total": 300},
        ],
    )
    s = build_judges_stats([y], OV)
    yr = s["byYear"][0]
    assert [j["canonical"] for j in yr["judges"]] == ["松本人志", "オール巨人"]
    # 松本: [90, 80] 行平均 [85, 75] → diff +5.0、全行で最高点
    matsu = yr["judges"][0]
    assert matsu["mean"] == 85.0 and matsu["diff"] == 5.0
    assert matsu["top"] == 2 and matsu["low"] == 0
    assert matsu["max"] == 90 and matsu["min"] == 80
    # 会場票のみの平均ではなく個人審査員全体平均
    assert yr["judgeMean"] == 80.0
    assert s["venueColumns"] == {"2001": ["大阪", "札幌", "福岡"]}


def test_career_merges_raw_names_across_years():
    y1 = _finals(
        2007,
        ["オ｜ル巨人"],
        [],
    )
    y2 = _finals(
        2016,
        ["巨人", "松本"],
        [
            {"name": "A", "combiId": 1, "scores": [92, 90], "total": 182},
            {"name": "B", "combiId": 2, "scores": [88, 90], "total": 178},
        ],
    )
    s = build_judges_stats([y1, y2], OV)
    kyojin = next(c for c in s["career"] if c["name"] == "オール巨人")
    # 2007年は採点行なし → years に入らない(scored 0)。2016年分のみ
    assert kyojin["years"] == [2016]
    assert kyojin["scored"] == 2
    # 巨人: [92, 88] 行平均 [91, 89] → diff (+1 -1)/2 = 0.0、A行で最高点・B行で最低点
    assert kyojin["avgDiff"] == 0.0
    assert kyojin["topCount"] == 1 and kyojin["lowCount"] == 1


def test_unknown_judge_name_passes_through():
    y = _finals(
        2030,
        ["新人審査員", "松本"],
        [
            {"name": "A", "combiId": 1, "scores": [90, 92], "total": 182},
            {"name": "B", "combiId": 2, "scores": [95, 91], "total": 186},
        ],
    )
    s = build_judges_stats([y], OV)
    # 名寄せ未収録は警告して生表記のまま集計(ビルドは止めない)
    assert [j["canonical"] for j in s["byYear"][0]["judges"]] == ["新人審査員", "松本人志"]
    assert any(c["name"] == "新人審査員" for c in s["career"])


def test_final_votes_unanimous_and_margin():
    y1 = _finals(
        2010,
        ["松本人志"],
        [],
        [
            {"name": "A", "combiId": 1, "votes": 7, "champion": True},
            {"name": "B", "combiId": 2, "votes": 0, "champion": False},
        ],
    )
    y2 = _finals(
        2020,
        ["松本"],
        [],
        [
            {"name": "C", "combiId": 3, "votes": 4, "champion": True},
            {"name": "D", "combiId": 4, "votes": 3, "champion": False},
        ],
    )
    s = build_judges_stats([y1, y2], OV)
    fv = {r["year"]: r for r in s["finalVotes"]}
    assert fv[2010]["unanimous"] is True and fv[2010]["margin"] == 7
    assert fv[2020]["unanimous"] is False and fv[2020]["margin"] == 1
    assert fv[2020]["champion"] == "C"


def test_career_votes_only_when_voters_merged():
    y1 = _finals(  # voters 未マージ年 → votes 集計対象外
        2005,
        ["松本人志"],
        [],
        [{"name": "A", "combiId": 1, "votes": 4, "champion": True}],
    )
    y2 = _finals(
        2020,
        ["松本", "巨人"],
        [],
        [
            {"name": "C", "combiId": 3, "votes": 1, "champion": True, "voters": ["松本"]},
            {"name": "D", "combiId": 4, "votes": 1, "champion": False, "voters": ["巨人"]},
        ],
    )
    s = build_judges_stats([y1, y2], OV)
    career = {c["name"]: c for c in s["career"]}
    assert career["松本人志"]["votes"] == 1 and career["松本人志"]["champVotes"] == 1
    assert career["オール巨人"]["votes"] == 1 and career["オール巨人"]["champVotes"] == 0


def test_year_judges_report_own_max_min_combis():
    y = _finals(
        2016,
        ["松本", "巨人"],
        [
            {"name": "A", "combiId": 1, "scores": [95, 90], "total": 185},
            {"name": "B", "combiId": 2, "scores": [95, 88], "total": 183},
            # 2001〜2010の名寄せ未リンク組を想定(combiId なし)
            {"name": "C", "combiId": None, "scores": [90, 93], "total": 183},
        ],
    )
    s = build_judges_stats([y], OV)
    matsu, kyojin = s["byYear"][0]["judges"]
    # 自己最高点の同点は全組を出番順で列挙
    assert matsu["max"] == 95
    # 最高点の組には1本目の順位(rank)も付く。rank の無い行は None
    assert matsu["maxCombis"] == [
        {"name": "A", "combiId": 1, "rank": None},
        {"name": "B", "combiId": 2, "rank": None},
    ]
    assert matsu["min"] == 90
    assert matsu["minCombis"] == [{"name": "C", "combiId": None}]
    # 巨人: [90, 88, 93] → 最高はC(combiId なしはそのまま None)・最低はB
    assert kyojin["maxCombis"] == [{"name": "C", "combiId": None, "rank": None}]
    assert kyojin["minCombis"] == [{"name": "B", "combiId": 2}]



def test_standardized_top_matches_final_round_size_and_ignores_rank_column():
    # 2008年の公式アーカイブのように rank 欄が最終順位(王者=1)でも、並びは1本目の合計点で決める
    y = _finals(
        2008,
        ["松本", "巨人"],
        [
            {"name": "A", "combiId": 1, "scores": [95, 90], "total": 185, "rank": 2},
            {"name": "B", "combiId": 2, "scores": [90, 94], "total": 184, "rank": 1},
            {"name": "C", "combiId": 3, "scores": [91, 92], "total": 183, "rank": 3},
            {"name": "D", "combiId": 4, "scores": [80, 80], "total": 160, "rank": 4},
        ],
        [{"name": "B", "combiId": 2, "champion": True}, {"name": "A", "combiId": 1}],
    )
    s = build_judges_stats([y], OV)
    std = s["standardized"][0]
    assert len(std["actual"]) == len(std["standardized"]) == std["n"] == 2
    assert [c["name"] for c in std["actual"]] == ["A", "B"]


def test_influence_sums_to_100_and_score_extremes():
    y = _finals(
        2016,
        ["松本", "巨人"],
        # 12個の点(80〜97の異なる値)。上位5件と下位5件が重ならない大きさにする
        [
            {"name": f"c{i}", "combiId": i, "scores": [97 - i, 86 - i], "total": 183 - 2 * i}
            for i in range(6)
        ],
    )
    s = build_judges_stats([y], OV)
    # 合計点のばらつきへの寄与は、全員を足すと100%(1人ずつ小数1桁に丸めた誤差だけずれる)
    [yr] = s["byYear"]
    assert abs(sum(j["influence"] for j in yr["judges"]) - 100) <= 0.05 * len(yr["judges"])
    ex = s["scoreExtremes"]
    assert ex["highest"][0]["score"] == 97 and ex["lowest"][0]["score"] == 81
    assert min(e["score"] for e in ex["highest"]) >= max(e["score"] for e in ex["lowest"])


def test_leave_one_out_skips_mismatched_years_and_keeps_ties_apart():
    """全員の合計の上位N組が実際の最終決戦と違う年は数えない。選び直して同点になる列は入れ替わりに数えない。"""
    rows = [
        {"name": "A", "combiId": 1, "scores": [90, 80], "total": 170},
        {"name": "B", "combiId": 2, "scores": [80, 85], "total": 165},
        {"name": "C", "combiId": 3, "scores": [70, 90], "total": 160},
    ]
    ok = _finals(2016, ["松本", "巨人"], rows, [{"name": "A", "combiId": 1}])
    wrong = _finals(2017, ["松本", "巨人"], rows, [{"name": "B", "combiId": 2}])
    # 巨人を外すと A 90 / B 80 / C 70、松本を外すと A 80 / B 85 / C 90
    tie_rows = [
        {"name": "A", "combiId": 1, "scores": [90, 80], "total": 170},
        {"name": "B", "combiId": 2, "scores": [90, 75], "total": 165},
        {"name": "C", "combiId": 3, "scores": [60, 70], "total": 130},
    ]
    tie = _finals(2018, ["松本", "巨人"], tie_rows, [{"name": "A", "combiId": 1}])
    loo = build_judges_stats([ok, wrong, tie], OV)["leaveOneOut"]
    assert loo["skipped"] == [2017]
    by_year = {r["year"]: r for r in loo["rows"]}
    assert by_year[2016]["cutMargin"] == 5
    [change] = by_year[2016]["changes"]
    assert change["canonical"] == "松本人志"
    assert [c["name"] for c in change["added"]] == ["C"]
    assert [c["name"] for c in change["dropped"]] == ["A"]
    # 2018年は巨人を外すと A と B が 90 で並ぶ: 入れ替わりではなく同点
    [tied] = by_year[2018]["changes"]
    assert tied["tie"] and tied["added"] == [] and tied["dropped"] == []
    assert {c["name"] for c in tied["tied"]} == {"A", "B"}


def test_each_judge_vote_is_the_final_row_listing_them():
    """審査員の vote は voters にその人が居る最終決戦の行。票を入れた人数 = 票の合計。
    voters の無い年は全員 None。最高点の組の rank はその行の1本目の順位"""
    first = [
        {"name": "A", "combiId": 1, "rank": 2, "scores": [95, 90, 91], "total": 276},
        {"name": "B", "combiId": 2, "rank": 1, "scores": [93, 94, 92], "total": 279},
        {"name": "C", "combiId": 3, "rank": 3, "scores": [90, 89, 93], "total": 272},
    ]
    y1 = _finals(
        2020,
        ["松本", "巨人", "新人"],
        first,
        [
            {"name": "A", "combiId": 1, "votes": 2, "champion": True, "voters": ["松本", "新人"]},
            {"name": "B", "combiId": 2, "votes": 1, "champion": False, "voters": ["巨人"]},
        ],
    )
    y2 = _finals(  # voters 未マージの年
        2021,
        ["松本", "巨人"],
        [dict(r, scores=r["scores"][:2]) for r in first],
        [{"name": "A", "combiId": 1, "votes": 2, "champion": True}],
    )
    s = build_judges_stats([y1, y2], OV)
    by_year = {y["year"]: y["judges"] for y in s["byYear"]}
    finals = {2020: y1, 2021: y2}
    for year, judges in by_year.items():
        rows = finals[year]["finalRound"]
        for j in judges:
            listed = [r for r in rows if j["name"] in r.get("voters", [])]
            want = {"name": listed[0]["name"], "combiId": listed[0]["combiId"]} if listed else None
            assert j["vote"] == want
            ranks = {r["name"]: r["rank"] for r in finals[year]["firstRound"]}
            assert all(c["rank"] == ranks[c["name"]] for c in j["maxCombis"])
    assert sum(j["vote"] is not None for j in by_year[2020]) == sum(r["votes"] for r in y1["finalRound"])
    assert all(j["vote"] is None for j in by_year[2021])
    matsu = next(j for j in by_year[2020] if j["name"] == "松本")
    assert matsu["maxCombis"] == [{"name": "A", "combiId": 1, "rank": 2}]


def test_announced_judges_only_before_the_final():
    """発表済みの審査員は、その年の得点表が入るまでだけ出る。回数は得点表のある年の担当年数 + 1"""
    row = [{"name": "A", "combiId": 1, "scores": [90, 80], "total": 170}]
    y2024 = _finals(2024, ["松本", "巨人"], row)
    announced = {"2025": {"final": ["松本人志", "オール巨人"], "playoff": ["X（コンビ）"]}}

    s = build_judges_stats([y2024], OV)
    up = upcoming_judges(announced, s, OV)
    assert up["year"] == 2025
    assert [(j["name"], j["nth"]) for j in up["final"]] == [("松本人志", 2), ("オール巨人", 2)]
    assert up["samePrev"] is True

    # 2025年の得点表が入ったら消える
    s = build_judges_stats([y2024, _finals(2025, ["松本", "巨人"], row)], OV)
    assert upcoming_judges(announced, s, OV) is None

    # 日程はそのシーズンの年の決勝・敗者復活戦だけに足す
    head = {"year": 2025, "rounds": {"final": [{"id": "1"}], "playoff": [{"id": "2"}], "semifinal": [{"id": "3"}]}}
    attach_announced_judges(head, announced)
    assert head["rounds"]["final"][0]["judges"] == ["松本人志", "オール巨人"]
    assert head["rounds"]["playoff"][0]["judges"] == ["X（コンビ）"]
    assert "judges" not in head["rounds"]["semifinal"][0]
    other = {"year": 2024, "rounds": {"final": [{"id": "1"}]}}
    attach_announced_judges(other, announced)
    assert "judges" not in other["rounds"]["final"][0]


def test_pair_agreement_is_symmetric_bounded_and_rounds_like_js():
    """一致率(web/src/lib/agreement.ts と同じ定義): 入れ替えても同じ・同じ並びなら100%・0〜100%に収まる。
    丸めは JS の Math.round と同じく .5 を切り上げる(得点表と記録・統計で同じ数字を出すため)"""
    rnd = random.Random(7)
    for _ in range(300):
        n = rnd.randint(2, 10)
        a = [rnd.choice([None, *range(85, 99)]) for _ in range(n)]
        b = [rnd.randint(85, 98) for _ in range(n)]
        ab = _pair_agreement(a, b)
        assert ab == _pair_agreement(b, a)
        if ab is not None:
            assert 0 <= ab[0] <= 2 * ab[1]
            assert 0 <= _agreement_pct(*ab) <= 100
            assert _pair_agreement(a, a) == (2 * ab[1], ab[1])
    assert _pair_agreement([90], [80]) is None
    assert _agreement_pct(1, 4) == 13  # 12.5 → 13
    assert _agreement_pct(3, 4) == 38  # 37.5 → 38


def _three_judges(year, rows, final):
    return _finals(year, ["松本", "巨人", "大吉"], rows, final)


def test_agreement_consensus_pairs_and_rank_range():
    """③の年ごとの表は審査員の組ごとに1つ・添字が judges に収まる。②は0〜100%。④は 1 ≦ 最良 ≦ 最悪 ≦ 組数"""
    rows = [
        {"name": "A", "combiId": 1, "rank": 1, "scores": [97, 95, 90], "total": 282},
        {"name": "B", "combiId": 2, "rank": 2, "scores": [95, 96, 89], "total": 280},
        {"name": "C", "combiId": 3, "rank": 3, "scores": [90, 91, 94], "total": 275},
        {"name": "D", "combiId": 4, "rank": 4, "scores": [88, 89, 93], "total": 270},
    ]
    s = build_judges_stats([_three_judges(2016, rows, [{"name": "A", "combiId": 1}])], OV)
    [yr] = s["byYear"]
    k = len(yr["judges"])
    assert len(yr["pairs"]) == k * (k - 1) // 2
    assert all(0 <= a < k and 0 <= b < k and a != b and 0 <= p <= 100 for a, b, p in yr["pairs"])
    assert all(0 <= j["consensus"] <= 100 for j in yr["judges"])
    [ag] = s["agreement"]["years"]
    assert ag["least"]["pct"] <= ag["mean"] <= ag["most"]["pct"]
    for r in s["splitScores"]["highest"] + s["splitScores"]["lowest"]:
        assert 1 <= r["rankBest"] <= r["rankWorst"] <= r["rows"]
    # 大吉は A を 3位(90)、C を 1位(94)にした
    a_row = next(r for r in s["splitScores"]["highest"] + s["splitScores"]["lowest"] if r["name"] == "A")
    assert (a_row["rankBest"], a_row["rankWorst"]) == (1, 3)


def test_adjacent_skips_tied_totals_and_counts_ties_as_half():
    """⑦ 合計点が同点の隣り合う2組は数えない。逆にした割合は、同点にした審査員を半分に数える"""
    rows = [
        {"name": "A", "combiId": 1, "rank": 1, "scores": [95, 90, 92], "total": 277},
        {"name": "B", "combiId": 2, "rank": 2, "scores": [92, 92, 90], "total": 274},
        {"name": "C", "combiId": 3, "rank": 2, "scores": [90, 94, 90], "total": 274},
        {"name": "D", "combiId": 4, "rank": 4, "scores": [85, 85, 85], "total": 255},
    ]
    s = build_judges_stats([_three_judges(2016, rows, [{"name": "A", "combiId": 1}])], OV)
    adj = s["agreement"]
    assert adj["tiedTotals"] == 1
    by_pos = {a["pos"]: a for a in adj["adjacent"]}
    # 1位と2位(A 277 と B 274): 巨人が逆(90<92)、大吉は 92>90 で同じ向き → 逆1人 / 3人 = 33%
    assert by_pos[1]["pct"] == 33 and by_pos[1]["rows"][0]["reversed"] == [1]
    # 2位と3位は同点なので無い。3位と4位(C と D)は全員同じ向き
    assert 2 not in by_pos and by_pos[3]["pct"] == 0


def test_trimmed_keeps_border_ties_apart():
    """⑧ 最高点と最低点を外した合計で境目が同点なら tie にし、入れ替わりにも並びの変化にも数えない"""
    rows = [
        {"name": "A", "combiId": 1, "rank": 1, "scores": [99, 90, 90], "total": 279},
        {"name": "B", "combiId": 2, "rank": 2, "scores": [92, 90, 88], "total": 270},
        {"name": "C", "combiId": 3, "rank": 3, "scores": [91, 90, 80], "total": 261},
    ]
    # 外した合計(真ん中の1つ) A 90 / B 90 / C 90 → 上位1組の境目が同点
    tie = _three_judges(2016, rows, [{"name": "A", "combiId": 1}])
    flip_rows = [
        {"name": "A", "combiId": 1, "rank": 1, "scores": [99, 88, 80], "total": 267},
        {"name": "B", "combiId": 2, "rank": 2, "scores": [91, 90, 85], "total": 266},
        {"name": "C", "combiId": 3, "rank": 3, "scores": [85, 84, 83], "total": 252},
    ]
    # 外した合計 A 88 / B 90 → B が入り A が外れる
    flip = _three_judges(2017, flip_rows, [{"name": "A", "combiId": 1}])
    tr = {r["year"]: r for r in build_judges_stats([tie, flip], OV)["trimmed"]["rows"]}
    assert tr[2016]["tie"] and tr[2016]["added"] == [] and tr[2016]["dropped"] == []
    assert not tr[2016]["orderChanged"]
    assert [c["name"] for c in tr[2017]["added"]] == ["B"]
    assert [c["name"] for c in tr[2017]["dropped"]] == ["A"]
