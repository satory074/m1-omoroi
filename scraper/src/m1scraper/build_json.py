"""work/* + overrides/* から配信用JSON(data/*)を生成し、整合性を検証する。

生成物:
  meta.json            スキーマ版・生成日時・年度一覧
  years/{year}.json    年度×回戦の主データ
  combi/index.json     検索用索引 [[id, 名前, かな, [出場年...], 最高到達ラウンド], ...]
                       ※ 最高到達は 0=不明 / 1..6 = MAIN_ROUNDS(1回戦〜決勝)
  combi/members.json   芸人名(メンバー)検索用索引 [[名前, かな, 名前, かな, ...], ...]
                       ※ index.json と同じ並び・同じ行数(行 i = index[i] のコンビ)
  combi/{NN}.json      詳細シャード (NN = id % 100)
  rankings.json        記録ランキング(事前集計)
  stats.json           年度別統計(事前集計)
  champions.json       歴代王者(優勝者)の集計
  advancers.json       準々決勝以上進出コンビ(最高到達ラウンド別の集計)
  popularity.json      YouTube再生数による注目度 (work/popularity.json があれば)
  finals/{year}.json   決勝得点表 (work/finals/ があれば)
"""

import json
import re
import shutil
import statistics
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from fractions import Fraction

from .config import DATA_DIR, DB_YEARS, OVERRIDES_DIR, WORK_DIR
from .models import ROUND_KEYS

SCHEMA_VERSION = 1
SHARD_COUNT = 100

PASSING = {"pass", "seed_pass", "champion"}


def _norm_name(name: str) -> str:
    """全角/半角の表記揺れを吸収した名寄せキー(NFKC正規化)。"""
    return unicodedata.normalize("NFKC", name).strip()


def _load_legacy_combis() -> list[dict]:
    """overrides/legacy_combis.json の合成コンビレコード(2001〜2010の著名組)を読む。

    公式コンビDB(2015年以降)に無い組を詳細ページ化するための手動データ。
    history は空で投入し、merge_archive_history がアーカイブ年で満たす。
    """
    path = OVERRIDES_DIR / "legacy_combis.json"
    if not path.exists():
        return []
    out = []
    for c in json.loads(path.read_text(encoding="utf-8")):
        out.append(
            {
                "id": c["id"],
                "name": c["name"],
                "kana": c.get("kana"),
                "formed": c.get("formed"),
                "formedRaw": c.get("formedRaw"),
                "belong": c.get("belong"),
                "members": c.get("members", []),
                "photo": None,
                "history": {},
                "wikipedia": c.get("wikipedia"),
                "legacy": True,
                # アーカイブ名の別表記(全半角/綴り違い)。名寄せ用でシャードには出さない
                "aliases": c.get("aliases", []),
            }
        )
    return out


def _load_combi_records() -> list[dict]:
    path = WORK_DIR / "combi.jsonl"
    if path.exists():
        return [json.loads(line) for line in path.open(encoding="utf-8")]
    gz_path = WORK_DIR / "combi.jsonl.gz"
    if gz_path.exists():
        import gzip

        with gzip.open(gz_path, "rt", encoding="utf-8") as f:
            return [json.loads(line) for line in f]
    raise SystemExit(f"{path} がありません。先に `m1 parse-combi` を実行してください")


def _write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[build] -> {path.relative_to(DATA_DIR.parent)} ({path.stat().st_size // 1024}KB)")


def build_years(records: list[dict]) -> dict[int, dict]:
    """公式DB由来の年度ファイル群を組み立てる。"""
    years: dict[int, list] = defaultdict(list)
    for rec in records:
        for year_str, entry in rec["history"].items():
            row = {
                "id": rec["id"],
                "no": entry.get("no"),
                "name": rec["name"],
                "kana": rec["kana"],
                "results": entry["results"],
            }
            if rec.get("formed") is not None:
                row["formed"] = rec["formed"]
            if entry.get("raw"):
                row["raw"] = entry["raw"]
            if rec.get("photo"):
                row["photo"] = rec["photo"]
            years[int(year_str)].append(row)

    out = {}
    for year, entries in sorted(years.items()):
        entries.sort(key=lambda r: (r["no"] is None, r["no"] or 0, r["id"]))
        out[year] = {
            "year": year,
            "source": "official-db",
            "rounds": ROUND_KEYS,
            "entries": entries,
        }
    return out


def validate_years(year_files: dict[int, dict], wildcards: dict[int, int] | None = None):
    """回戦を追うごとに人数が減ることを検証(構造変化・パース漏れの検知)。

    wildcards = {年: ワイルドカード勝者のコンビID}(annotate_wildcards の戻り値)。
    """
    wildcards = wildcards or {}
    problems = []
    for year, yf in year_files.items():
        appeared = {rk: 0 for rk in ROUND_KEYS}
        passed = {rk: 0 for rk in ROUND_KEYS}
        wildcard_extra = 0
        for e in yf["entries"]:
            for rk, res in e["results"].items():
                appeared[rk] += 1
                if res in PASSING:
                    passed[rk] += 1
            # 準決勝にはワイルドカード(準々決勝の敗退組から1組)も進む。公式DBが勝者の準々決勝を
            # 「通過」に書き換えた年は通過の数に入っているので、敗退のまま残っている年だけ足す
            if (
                e.get("id") is not None
                and e["id"] == wildcards.get(year)
                and e["results"].get("quarterfinal") not in PASSING
            ):
                wildcard_extra += 1
        # 敗者復活戦は本線と人数が独立なので単調性チェックから除外。
        # ただし決勝には敗者復活戦の勝者も進むため、その分を許容する
        chain = [rk for rk in ROUND_KEYS if rk != "playoff" and appeared[rk] > 0]
        for a, b in zip(chain, chain[1:]):
            allowed = passed[a] + (passed["playoff"] if b == "final" else 0)
            if a == "quarterfinal" and b == "semifinal":
                allowed += wildcard_extra
            if appeared[b] > allowed:
                problems.append(
                    f"{year}: {b} 出場 {appeared[b]}人 > 前回戦通過 {allowed}人"
                )
    if problems:
        for p in problems:
            print(f"[build] 整合性警告: {p}")
    else:
        print("[build] 整合性チェックOK(回戦人数の単調減少)")
    return problems


def _top_with_ties(items: list, n: int, key=lambda it: it["value"]) -> list:
    """上位n件+境界の同値をすべて含める(件数で機械的に切らない)。itemsはソート済み前提。"""
    if len(items) <= n:
        return items
    cut = key(items[n - 1])
    end = n
    while end < len(items) and key(items[end]) == cut:
        end += 1
    return items[:end]


def _finals_roster(finals_sorted: list[dict]) -> tuple[list[dict], dict[int, int]]:
    """決勝1本目の全行を年の順に並べた名簿と、行(id(row))→名簿の添字。

    記録・統計で「数字を押すとその組が出る」一覧は、名前を集計ごとに繰り返さず、この名簿の添字で持つ
    (繰り返すと finals_stats.json が倍になり、事前描画の HTML にも埋め込まれるため)。
    """
    roster: list[dict] = []
    ridx: dict[int, int] = {}
    for finals in finals_sorted:
        for row in finals.get("firstRound", []):
            ridx[id(row)] = len(roster)
            roster.append({"year": finals["year"], "name": row["name"], "combiId": row.get("combiId")})
    return roster, ridx


def _check_named_counts(label: str, named: list[tuple[str, int, list]], roster_len: int) -> None:
    """画面に出す数と、押すと出る名前の一覧(roster の添字)の件数が合うか。合わなければビルドを止める。"""
    for what, count, refs in named:
        if len(refs) != count:
            raise SystemExit(f"[build] {label}: {what} の数 {count} と名前の一覧 {len(refs)} 件が合わない")
        if any(not isinstance(i, int) or not 0 <= i < roster_len for i in refs):
            raise SystemExit(f"[build] {label}: {what} の名前の一覧に名簿に無い行がある")


def _longest_streak(years: list[int]) -> tuple[int, int, int]:
    """昇順の年リストから最長連続区間 (長さ, 開始年, 終了年) を返す。同長なら最初の区間。"""
    best = (0, 0, 0)
    run_start = years[0]
    prev = None
    for y in years:
        if prev is not None and y != prev + 1:
            run_start = y
        length = y - run_start + 1
        if length > best[0]:
            best = (length, run_start, y)
        prev = y
    return best


def _m1_limit_years(year: int) -> int:
    """その年の出場資格「結成N年以内」のN。web/src/lib/eligibility.ts の m1LimitYears と同じ意味。

    第1期 2001–2010 は10年、第2期 2015– は15年。満経過年数(大会年 − 結成年)がこれに一致する年がラストイヤー。
    """
    return 10 if year <= 2010 else 15


def _agency_name(belong: str | None) -> str | None:
    """公式DBの所属表記「プロ（吉本興業）」を事務所名「吉本興業」にする。レガシーは生の文字列のまま。"""
    if belong is None:
        return None
    m = re.fullmatch(r"プロ（(.+)）", belong)
    return m.group(1) if m else belong


# 関西 = 近畿の2府4県。決勝の顔ぶれの推移(finalistsByYear)で使う。出身地(公式DBの members[].from)で判定し、活動拠点ではない
KANSAI_PREFECTURES = {"大阪府", "京都府", "兵庫県", "奈良県", "和歌山県", "滋賀県"}


def build_rankings(records: list[dict], known: dict[str, int | None] | None = None) -> dict:
    """コンビタブの通算記録(2015年以降)。known = {回戦: その回戦へ進む組が出そろった最新の年}(継続中の判定用。
    省略時は records の最新の年)。"""
    def top(counter: dict[int, int], names: dict[int, str], n=30):
        ranked = sorted(counter.items(), key=lambda kv: (-kv[1], names.get(kv[0], "")))
        return _top_with_ties(
            [{"id": cid, "name": names[cid], "value": v} for cid, v in ranked], n
        )

    # 「敗退」判定は明示的な fail に加えて推定敗退(fail_inferred)も数える。
    # ランキングはアーカイブ統合前の2015年以降データで集計するため現状 fail_inferred は
    # 出現しないが、集計対象が変わっても「そのラウンドで負けた回数」の意味がぶれないようにしておく。
    # (2001〜2010は1回戦敗退者が記録に残らず、全期間集計はバイアスが出るため対象にしない。
    #  決勝進出のみ全期間データが揃うので finals_stats.mostFinalAppearances 側で集計する)
    FAILED = ("fail", "fail_inferred")

    names = {r["id"]: r["name"] for r in records}
    semifinal_fails: dict[int, int] = defaultdict(int)
    for rec in records:
        for entry in rec["history"].values():
            if entry["results"].get("semifinal") in FAILED:
                semifinal_fails[rec["id"]] += 1

    # 進出は「その回戦かそれより先に進んだ」(合否は問わない。build_advancers と同じ基準)。
    # 3回戦の無かった2020年の準々決勝進出者も3回戦に数える(キーの有無で数えると12年連続が切れる)
    latest = max((int(y) for rec in records for y in rec.get("history", {})), default=None)
    known = known or dict.fromkeys(("third", "quarterfinal", "semifinal"), latest)
    reach, count = _reach_rankings(records, known, 30)

    # 2015年以降は毎年準々決勝があり、準決勝へのシードも無い: 準決勝敗退 ≤ 準決勝 ≤ 準々決勝 ≤ 3回戦
    for cid in count["third"].keys() | semifinal_fails.keys():
        chain = (semifinal_fails[cid], count["semifinal"].get(cid, 0), count["quarterfinal"].get(cid, 0), count["third"].get(cid, 0))
        if not chain[0] <= chain[1] <= chain[2] <= chain[3]:
            print(
                f"[build] rankings整合性警告: {names[cid]}({cid}) 準決勝敗退 {chain[0]} / "
                f"準決勝 {chain[1]} / 準々決勝 {chain[2]} / 3回戦 {chain[3]}"
            )

    return {
        "mostSemifinalFails": top(semifinal_fails, names),
        "mostThirds": reach["third"],
        "mostQuarterfinals": reach["quarterfinal"],
        "mostSemifinals": reach["semifinal"],
        "reachTop": 30,
        "reachKnown": known,
        "lastYearEntrants": _last_year_entrants(records),
    }


def _last_year_entrants(records: list[dict]) -> dict | None:
    """最新の年(records の history に出てくる最大の年)がラストイヤーの組と、その年の到達回戦。

    シーズン中に「ラストイヤーの組がどこまで残っているか」を見るためのもの。round はその年の
    results で一番先の本線の回戦(敗者復活戦は数えない)、result はその回戦の結果(scheduled なら出場予定)。
    best は年度JSONの best と同じ意味の通算最高(1..6=MAIN_ROUNDS、7=優勝、0=結果なし)。
    """
    latest = max((int(y) for rec in records for y in rec.get("history", {})), default=None)
    if latest is None:
        return None
    limit = _m1_limit_years(latest)
    formed_target = latest - limit
    combis = []
    for rec in records:
        entry = rec.get("history", {}).get(str(latest))
        if entry is None or rec.get("formed") != formed_target:
            continue
        res = entry.get("results") or {}
        level = _round_level(res)
        round_key = MAIN_ROUNDS[level - 1] if level else None
        combis.append(
            {
                "id": rec["id"],
                "name": rec["name"],
                "formed": rec["formed"],
                "round": round_key,
                "result": res.get(round_key) if round_key else None,
                "best": max(
                    (_result_level(h.get("results") or {}) for h in rec["history"].values()),
                    default=0,
                ),
            }
        )
    combis.sort(key=lambda c: (-(MAIN_ROUNDS.index(c["round"]) + 1 if c["round"] else 0), c["name"]))
    return {"year": latest, "limit": limit, "formed": formed_target, "combis": combis}


def _season_done(yf: dict) -> bool:
    """大会が終わった年か(王者が決まっている)。進行中のシーズンを統計に混ぜないために使う。"""
    return any(e["results"].get("final") == "champion" for e in yf["entries"])


def _played_level(results: dict) -> int | None:
    """出場した年の到達段階(1..6)。出場予定が残る・欠席のみ・結果なしの年は None。

    到達は _round_level と同じ「キーが在ること」(合否は問わない)なので、3回戦の無かった2020年の
    準々決勝進出者やシードで回戦を飛ばした組も「その回戦かそれより先」に入る。
    """
    values = [v for rk, v in results.items() if rk in MAIN_ROUNDS]
    if "scheduled" in values:
        return None
    if not any(v != "absent" for v in values):
        return None
    return _round_level(results)


# 結成年数別の到達率で数える回戦(1回戦・2回戦は分母の大半が通るので省く)
REACH_ROUNDS = ("third", "quarterfinal", "semifinal", "final")
REACH_NAMED = ("semifinal", "final")


def _formation_reach(year_files: dict[int, dict]) -> dict:
    """結成年数(大会年 − 結成年)別に、その回戦かそれより先まで進んだ割合(2015年以降・終わった大会)。

    分母 = その結成年数で出場した延べ組数(コンビ×年)。出場予定が残る・欠席のみ・結果なしの組、
    結成年が無い組、年数がその年の資格(0〜15年)の外の組(再結成で負になる等)は外して件数だけ返す。
    長く続く組ほど高く出るが、勝ち上がれない組は解散して分母から消えるので年数そのものの効果ではない
    (フロントで明記する)。結成年は公式DBの現在の登録値。
    """
    rows: dict[int, dict] = {}
    excluded = {"scheduled": 0, "noResult": 0, "unknownFormed": 0, "outOfRange": 0}
    used_years, excluded_years = [], []
    for year, yf in sorted(year_files.items()):
        if year < 2015:
            continue
        if not _season_done(yf):
            excluded_years.append(year)
            continue
        used_years.append(year)
        for e in yf["entries"]:
            results = e["results"]
            if any(v == "scheduled" for rk, v in results.items() if rk in MAIN_ROUNDS):
                excluded["scheduled"] += 1
                continue
            level = _played_level(results)
            if level is None:
                excluded["noResult"] += 1
                continue
            if e.get("formed") is None:
                excluded["unknownFormed"] += 1
                continue
            span = year - int(e["formed"])
            if not 0 <= span <= _m1_limit_years(year):
                excluded["outOfRange"] += 1
                continue
            row = rows.setdefault(
                span,
                {
                    "years": span,
                    "entries": 0,
                    "reached": dict.fromkeys(REACH_ROUNDS, 0),
                    # 準決勝以降・決勝の組の名前(3回戦・準々決勝は延べ数千組あるので数だけ)
                    "names": {rk: [] for rk in REACH_NAMED},
                },
            )
            row["entries"] += 1
            for rk in REACH_ROUNDS:
                hit = level >= MAIN_ROUNDS.index(rk) + 1
                row["reached"][rk] += hit
                if hit and rk in REACH_NAMED:
                    row["names"][rk].append({"year": year, "name": e.get("name"), "combiId": e.get("id")})
    for row in rows.values():
        for rk in REACH_NAMED:
            if len(row["names"][rk]) != row["reached"][rk]:
                raise SystemExit(f"[build] stats: 結成{row['years']}年の{rk}の数と名前の一覧が合わない")
    return {
        "fromYear": used_years[0] if used_years else None,
        "toYear": used_years[-1] if used_years else None,
        "excludedYears": excluded_years,
        "rows": [rows[k] for k in sorted(rows)],
        "excluded": excluded,
    }


def build_stats(year_files: dict[int, dict]) -> dict:
    by_year = []
    for year, yf in sorted(year_files.items()):
        rounds = {}
        for rk in ROUND_KEYS:
            appeared = sum(1 for e in yf["entries"] if rk in e["results"])
            passed = sum(1 for e in yf["entries"] if e["results"].get(rk) in PASSING)
            if appeared:
                rounds[rk] = {"appeared": appeared, "passed": passed}
        by_year.append(
            {
                "year": year,
                "source": yf["source"],
                "entries": len(yf["entries"]),
                "byRound": rounds,
            }
        )
    reach = _formation_reach(year_files)
    print(
        f"[build] 結成年数別の到達率: {reach['fromYear']}〜{reach['toYear']}年 "
        f"{sum(r['entries'] for r in reach['rows'])}件 / 除外 {reach['excluded']} / 進行中 {reach['excludedYears']}"
    )
    return {
        "byYear": by_year,
        "formationReach": reach,
    }


# ---------------------------------------------------------------------------
# 回戦の到達(連続・返り咲き・初/連続/返り咲き・エントリーNo.)
#
# 「到達」は _round_level と同じく「その回戦かそれより先のキーがある」(合否は問わない)。
# 3回戦の無かった2020年の準々決勝進出者(114組)も3回戦に到達したと数える。
# 大会の並びは開かれた年だけ(休止の2011〜2014を飛ばす)。2010→2015は前後の大会で、B14 と同じ。
# ---------------------------------------------------------------------------


def _reach_known(yf: dict, rk: str) -> bool:
    """その年、rk へ進む組が出そろったか(王者が決まった年、または1つ前の回戦に出場予定が残っていない)。

    進行中のシーズンの「継続中」や、まだ結果の出ていない回戦を数えないために使う。
    1回戦には終わった年でも出場予定のまま残る行がある(2025年に24件)ので、1つ前の回戦だけを見る。
    """
    if _season_done(yf):
        return True
    level = MAIN_ROUNDS.index(rk) + 1
    if not any(_round_level(e["results"]) >= level for e in yf["entries"]):
        return False
    prev = MAIN_ROUNDS[level - 2]
    return not any(e["results"].get(prev) == "scheduled" for e in yf["entries"])


def _ids_by_norm_name(year_files: dict[int, dict]) -> dict[str, set]:
    ids: dict[str, set] = defaultdict(set)
    for yf in year_files.values():
        for e in yf["entries"]:
            if e.get("id") is not None:
                ids[_norm_name(e["name"])].add(e["id"])
    return ids


def _reach_sets(
    year_files: dict[int, dict], rk: str, since: int, names_by_id: dict[int, str]
) -> dict[int, dict]:
    """{年: {組のキー: (コンビID|None, 表示名)}}。rk へ進む組が出そろった年(_reach_known)だけ。

    組のキーはコンビID。ID の無いアーカイブ行は、正規化した名前が ID 付きの行の1組だけに当たればその ID、
    当たらない・複数に当たるなら名前のキー(_make_final_identity と同じく誤った統合より別の組として数える)。
    アーカイブで同じ年に表記違いで2行ある組(2008年の NON STYLE 等)は同じキーになり1組に数える。
    表示名は ID があれば公式DBの今の名前(改名を反映)、無ければアーカイブの表記。
    """
    ids_by_name = _ids_by_norm_name(year_files)
    level = MAIN_ROUNDS.index(rk) + 1
    out: dict[int, dict] = {}
    for year, yf in sorted(year_files.items()):
        if year < since or not _reach_known(yf, rk):
            continue
        reached: dict = {}
        for e in yf["entries"]:
            if _round_level(e["results"]) < level:
                continue
            cid = e.get("id")
            if cid is None:
                nm = _norm_name(e["name"])
                known = ids_by_name.get(nm, set())
                cid = next(iter(known)) if len(known) == 1 else None
            key = cid if cid is not None else f"name:{_norm_name(e['name'])}"
            reached.setdefault(key, (cid, names_by_id.get(cid, e["name"]) if cid is not None else e["name"]))
        out[year] = reached
    return out


def _streak_info(years: list[int], held: list[int], known_year: int | None) -> tuple[int, int, int, bool]:
    """到達した年(昇順)の最長連続 (長さ, 開始年, 終了年, 継続中か)。連続は開かれた大会(held)の並びで数える。

    同じ長さの区間が複数あれば、known_year(その回戦へ進む組が出そろった最新の年)まで続く区間を優先し、
    無ければ最初の区間。継続中 = 区間が known_year で終わっている。
    """
    pos = {y: i for i, y in enumerate(held)}
    best = (0, 0, 0)
    run_start = None
    prev = None
    runs = []
    for y in years:
        if prev is None or pos[y] != pos[prev] + 1:
            if prev is not None:
                runs.append((run_start, prev))
            run_start = y
        prev = y
    if prev is not None:
        runs.append((run_start, prev))
    for a, b in runs:
        length = pos[b] - pos[a] + 1
        if length > best[0] or (length == best[0] and b == known_year):
            best = (length, a, b)
    return best[0], best[1], best[2], best[0] > 0 and best[2] == known_year


def _comebacks(sets: dict[int, dict], n: int) -> list[dict]:
    """前に進んでから最も間の空いた返り咲き。1組につき最長の1回だけ(B14 の連続進出と同じく組単位)。

    value = 何大会ぶりか(開かれた大会の並びで数える。2010→2015は1大会ぶり)、span = 何年ぶりか。
    2大会以上空いたもの(前の大会に居なかったもの)だけ。並びは大会数→年数の多い順、同じなら新しい返り咲き→名前。
    """
    held = sorted(sets)
    pos = {y: i for i, y in enumerate(held)}
    seen: dict = defaultdict(list)
    names: dict = {}
    for y in held:
        for key, (cid, name) in sets[y].items():
            seen[key].append(y)
            names[key] = (cid, name)
    rows = []
    for key, ys in seen.items():
        best = None
        for a, b in zip(ys, ys[1:]):
            gap = pos[b] - pos[a]
            if gap >= 2 and (best is None or (gap, b - a) > (best[0], best[1])):
                best = (gap, b - a, a, b)
        if best:
            cid, name = names[key]
            rows.append({"id": cid, "name": name, "value": best[0], "span": best[1], "from": best[2], "to": best[3]})
    rows.sort(key=lambda r: (-r["value"], -r["span"], -r["to"], r["name"]))
    return _top_with_ties(rows, n)


def _check_final_reach(final_sets: dict[int, dict], all_finals: list[dict]) -> list[str]:
    """得点表のある年は、年度ファイルの決勝進出の組と得点表の1本目の組が同じか(数と、ID の付いた組)。"""
    notes = []
    for finals in all_finals:
        year = finals["year"]
        reached = final_sets.get(year)
        rows = finals.get("firstRound", [])
        if reached is None:
            notes.append(f"{year}: 年度ファイルに決勝進出の組が無い")
            continue
        if len(reached) != len(rows):
            notes.append(f"{year}: 年度ファイルの決勝進出 {len(reached)}組 / 得点表 {len(rows)}組")
        ids = {cid for cid, _ in reached.values() if cid is not None}
        missing = [r["name"] for r in rows if r.get("combiId") is not None and r["combiId"] not in ids]
        if missing:
            notes.append(f"{year}: 得点表にあって年度ファイルの決勝進出に無い組 {missing}")
    return notes


def _reach_rankings(
    records: list[dict], known: dict[str, int | None], n: int
) -> tuple[dict[str, list[dict]], dict[str, dict[int, int]]]:
    """3回戦・準々決勝・準決勝の通算到達回数と最長連続(2015年以降。records の history は公式DBの年だけ)。

    行 = 回数の上位n組(同点込み)と、最長連続の上位n組(同点込み)を合わせたもの。画面で「回数順」「連続順」を
    切り替えるため。rank / streakRank は全組の中の標準競技順位で、rank ≤ n が回数順の表、streakRank ≤ n が
    連続順の表に出る。継続中 = known[rk](その回戦へ進む組が出そろった最新の年)まで続いている。
    戻り値 = (表, {回戦: {コンビID: 回数}}(全組。整合性の確認用))。
    """
    held = sorted({int(y) for rec in records for y in rec.get("history", {})})
    out = {}
    counts: dict[str, dict[int, int]] = {}
    for rk in ("third", "quarterfinal", "semifinal"):
        level = MAIN_ROUNDS.index(rk) + 1
        rows = []
        for rec in records:
            ys = sorted(
                int(y) for y, h in rec.get("history", {}).items() if _round_level(h.get("results") or {}) >= level
            )
            if not ys:
                continue
            streak, a, b, ongoing = _streak_info(ys, held, known.get(rk))
            if streak > len(ys):
                raise SystemExit(f"[build] rankings: {rec['name']} の {rk} 連続 {streak} が回数 {len(ys)} を超えている")
            rows.append(
                {"id": rec["id"], "name": rec["name"], "value": len(ys), "streak": streak, "from": a, "to": b, "ongoing": ongoing}
            )

        def ranks(key):
            ordered = sorted(rows, key=lambda r: (-r[key], r["name"]))
            rank = {}
            for i, r in enumerate(ordered):
                rank[id(r)] = i + 1 if i == 0 or ordered[i - 1][key] != r[key] else rank[id(ordered[i - 1])]
            return ordered, rank

        by_count, count_rank = ranks("value")
        by_streak, streak_rank = ranks("streak")
        chosen = {id(r) for r in _top_with_ties(by_count, n)} | {
            id(r) for r in _top_with_ties(by_streak, n, key=lambda r: r["streak"])
        }
        table = []
        for r in by_count:
            if id(r) in chosen:
                table.append({**r, "rank": count_rank[id(r)], "streakRank": streak_rank[id(r)]})
        # 連続の1位が表に入っていなければ切り方が壊れている
        top_streak = by_streak[0]["streak"] if by_streak else 0
        if by_streak and not any(r["streak"] == top_streak for r in table):
            raise SystemExit(f"[build] rankings: {rk} の最長連続 {top_streak} の組が表に無い")
        out[rk] = table
        counts[rk] = {r["id"]: r["value"] for r in rows}
    return out, counts


# 年ごとの「初・連続・返り咲き」の回戦と、過去を数え始める年・行を出し始める年。
# 準々決勝は旧M-1で唯一準々決勝のあった2010年も過去に含める(ユーザーの決定。2015年の前の大会が2010年)。
BREAKDOWN_ROUNDS = (("quarterfinal", 2010, 2015), ("semifinal", 2001, 2002), ("final", 2001, 2002))
# エントリーNo. の記録と早さ別で数える回戦(2015年以降。No. は公式DBの年だけにある)
ENTRY_NO_ROUNDS = ("quarterfinal", "semifinal", "final")


def build_round_stats(
    year_files: dict[int, dict],
    names_by_id: dict[int, str],
    seasons: dict[int, dict] | None = None,
    wildcards: dict[int, int] | None = None,
) -> dict:
    """記録・統計「大会」タブの回戦の到達(data/round_stats.json)。

    stats.json はトップページも読み事前描画にも埋め込むので、名前の一覧の多いこちらは別ファイルにする。
    名前は combis([コンビID, 表示名])と roster([年, combis の添字])に1度だけ並べ、どの一覧も roster の添字で持つ。
    seasons = 年ごとの準々決勝・準決勝の日程(official_schedule.load_seasons)、wildcards = {年: ワイルドカードの勝者ID}。
    """
    combis: list[list] = []
    combi_idx: dict = {}
    roster: list[list[int]] = []
    roster_idx: dict = {}

    def ref(year: int, key, cid, name) -> int:
        if key not in combi_idx:
            combi_idx[key] = len(combis)
            combis.append([cid, name])
        rk = (year, key)
        if rk not in roster_idx:
            roster_idx[rk] = len(roster)
            roster.append([year, combi_idx[key]])
        return roster_idx[rk]

    named: list[tuple[str, int, list]] = []
    reach_known = {}

    # --- 初・連続・返り咲き ---
    breakdown = {}
    for rk, since, rows_from in BREAKDOWN_ROUNDS:
        sets = _reach_sets(year_files, rk, since, names_by_id)
        held = sorted(sets)
        reach_known[rk] = held[-1] if held else None
        before: set = set()
        rows = []
        for i, y in enumerate(held):
            cur = sets[y]
            prev = sets[held[i - 1]] if i > 0 else {}
            if y >= rows_from:
                groups = {"first": [], "again": [], "back": []}
                for key in sorted(cur, key=lambda k: cur[k][1]):
                    g = "first" if key not in before else "again" if key in prev else "back"
                    groups[g].append(ref(y, key, *cur[key]))
                n = len(cur)
                if sum(len(v) for v in groups.values()) != n:
                    raise SystemExit(f"[build] round_stats: {y}年 {rk} の初・連続・返り咲きの合計が進出数と合わない")
                row = {"year": y, "n": n}
                for g, refs in groups.items():
                    row[g] = len(refs)
                    row[f"{g}Rows"] = refs
                    named.append((f"{y}年 {rk} {g}", len(refs), refs))
                rows.append(row)
            before |= set(cur)
        breakdown[rk] = {"historyFrom": since, "rows": rows}
        if rows:
            last = rows[-1]
            print(
                f"[build] 初・連続・返り咲き {rk}: {rows[0]['year']}〜{last['year']}年 "
                f"/ {last['year']}年 初{last['first']}・連続{last['again']}・返り咲き{last['back']}"
            )

    # --- エントリーNo.(最大の No.)と早さ別(その年の No. の順位で5等分) ---
    db_years = [y for y, yf in sorted(year_files.items()) if yf["source"] == "official-db"]
    no_rows = []
    record: dict = {}
    quint = [
        {"q": q + 1, "entries": 0, "notPlayed": 0, "reached": dict.fromkeys(ENTRY_NO_ROUNDS, 0),
         "rows": {rk: [] for rk in ENTRY_NO_ROUNDS}}
        for q in range(5)
    ]
    quint_years = []
    for y in db_years:
        yf = year_files[y]
        entries = [e for e in yf["entries"] if e.get("no") is not None]
        if len(entries) != len(yf["entries"]):
            raise SystemExit(f"[build] round_stats: {y}年にエントリーNo. の無い行がある")
        known = {rk: _reach_known(yf, rk) for rk in ENTRY_NO_ROUNDS}
        row = {"year": y, "entries": len(entries), "lastNo": max(e["no"] for e in entries)}
        for rk in ENTRY_NO_ROUNDS:
            if not known[rk]:
                continue
            level = MAIN_ROUNDS.index(rk) + 1
            reached = [e for e in entries if _round_level(e["results"]) >= level]
            if not reached:
                continue
            top = max(reached, key=lambda e: e["no"])
            if any(e["no"] > top["no"] for e in reached):
                raise SystemExit(f"[build] round_stats: {y}年 {rk} の最大エントリーNo. の計算が壊れている")
            cell = {"no": top["no"], "row": ref(y, top["id"], top["id"], names_by_id.get(top["id"], top["name"]))}
            row[rk] = cell
            if rk not in record or top["no"] > record[rk]["no"]:
                record[rk] = {"year": y, **cell}
        no_rows.append(row)

        # 早さ別は、準決勝へ進む組が出そろった年だけ(決勝は敗者復活戦の前なら決まった組まで)
        if not known["semifinal"]:
            continue
        quint_years.append(y)
        ordered = sorted(entries, key=lambda e: (e["no"], e["id"]))
        n = len(ordered)
        sizes = [0] * 5
        for i, e in enumerate(ordered):
            q = i * 5 // n
            sizes[q] += 1
            qt = quint[q]
            qt["entries"] += 1
            values = [v for k, v in e["results"].items() if k in MAIN_ROUNDS]
            if not any(v not in ("absent", "scheduled") for v in values):
                qt["notPlayed"] += 1
            level = _round_level(e["results"])
            for rk in ENTRY_NO_ROUNDS:
                if known[rk] and level >= MAIN_ROUNDS.index(rk) + 1:
                    qt["reached"][rk] += 1
                    qt["rows"][rk].append(ref(y, e["id"], e["id"], names_by_id.get(e["id"], e["name"])))
        if sum(sizes) != n or max(sizes) - min(sizes) > 1:
            raise SystemExit(f"[build] round_stats: {y}年の5等分の大きさが {sizes}")

    for qt in quint:
        r = qt["reached"]
        if not r["final"] <= r["semifinal"] <= r["quarterfinal"] <= qt["entries"]:
            raise SystemExit(f"[build] round_stats: 早さ {qt['q']} の到達数の大小が逆 {r} / {qt['entries']}")
        for rk in ENTRY_NO_ROUNDS:
            named.append((f"早さ{qt['q']} {rk}", r[rk], qt["rows"][rk]))
    # 早さ別の各列の合計 = その年々の到達数の合計(内訳・年度ファイルと同じ数え方であることの確認)
    for rk in ENTRY_NO_ROUNDS:
        level = MAIN_ROUNDS.index(rk) + 1
        total = sum(
            1
            for y in quint_years
            if _reach_known(year_files[y], rk)
            for e in year_files[y]["entries"]
            if _round_level(e["results"]) >= level
        )
        if sum(qt["reached"][rk] for qt in quint) != total:
            raise SystemExit(f"[build] round_stats: 早さ別の {rk} の合計が年度ファイルの到達数と合わない")

    schedule = _schedule_stats(seasons or {}, year_files, wildcards or {}, names_by_id, ref, named)

    _check_named_counts("round_stats", named, len(roster))
    q_line = " / ".join(
        f"{qt['q']}: {qt['reached']['quarterfinal']}/{qt['entries']}" for qt in quint
    )
    print(f"[build] エントリーの早さ別(準々決勝以上/組数) {quint_years[0] if quint_years else '-'}〜: {q_line}")
    return {
        "combis": combis,
        "roster": roster,
        "reachKnown": reach_known,
        "breakdown": breakdown,
        "entryNo": {"rows": no_rows, "record": record},
        "entryQuintiles": {"years": quint_years, "rows": quint},
        "schedule": schedule,
        # 大会の途中の年(決勝は決まった組まで、の注記用)
        "pendingYear": max((y for y, yf in year_files.items() if not _season_done(yf)), default=None),
    }


# 準々決勝の1日の出番を4つに等分したときの名前(トップバッター・トリは別の行で、4区分にも含めて数える)
QF_QUARTERS = ("q1", "q2", "q3", "q4")


def _schedule_stats(
    seasons: dict[int, dict],
    year_files: dict[int, dict],
    wildcards: dict[int, int],
    names_by_id: dict[int, str],
    ref,
    named: list,
) -> dict:
    """準決勝の出番順・ブロック、準々決勝の会場・出番と、その先へ進んだ組(round_stats.json の schedule)。

    数えるのは審査で選ばれた組だけ: 決勝進出 = 準決勝の通過(敗者復活戦の勝者は入れない)、
    準決勝進出 = 準々決勝の通過で、ワイルドカード(投票)の勝者は入れない。
    ワイルドカードの勝者は2017年から準決勝の1番手に固定(公式の進行)なので、出番の行とブロックから外して別の行にする。
    出番は日程の並び(欠席を除いた実際の出番)。年度ファイルと組が合わない年・回戦は警告して使わない。
    """
    from .official_schedule import check_season

    def bucket(**keys):
        return {**keys, "n": 0, "next": 0, "rows": [], "nextRows": []}

    def add(b: dict, r: int, advanced: bool) -> None:
        b["n"] += 1
        b["rows"].append(r)
        if advanced:
            b["next"] += 1
            b["nextRows"].append(r)

    sf_pos: dict[int, dict] = {}
    sf_wc = bucket(key="wildcard")
    sf_blocks: dict[str, dict] = {}
    qf_venues: dict[tuple[int, str], dict] = {}
    qf_order = {k: bucket(key=k) for k in ("top", *QF_QUARTERS, "tori")}
    used = {"semifinal": [], "quarterfinal": []}
    sf_total = qf_total = qf_days = 0

    for year, season in sorted(seasons.items()):
        yf = year_files.get(year)
        if yf is None:
            print(f"[build] 年ごとの日程 {year}: 年度ファイルが無いので使いません")
            continue
        wc = wildcards.get(year)
        problems = check_season(season, yf, wc)
        by_id = {e["id"]: e for e in yf["entries"] if e.get("id") is not None}

        def usable(rk: str, *need: str) -> bool:
            if problems[rk]:
                print(f"[build] 年ごとの日程 {year} {rk}: 使いません({'; '.join(problems[rk])})")
                return False
            ids = [int(c) for v in season["rounds"][rk] for c in v["entrants"]]
            if any(by_id[c]["results"].get(k) == "scheduled" for c in ids for k in need):
                return False  # まだ結果が出ていない
            return True

        def r_of(cid: int) -> int:
            return ref(year, cid, cid, names_by_id.get(cid, by_id[cid]["name"]))

        if usable("semifinal", "semifinal"):
            used["semifinal"].append(year)
            for v in season["rounds"]["semifinal"]:
                groups = v.get("groups") or [""] * len(v["entrants"])
                for i, c in enumerate(v["entrants"], 1):
                    cid = int(c)
                    fin = by_id[cid]["results"].get("semifinal") in PASSING
                    r = r_of(cid)
                    sf_total += 1
                    if cid == wc:
                        add(sf_wc, r, fin)
                        continue
                    add(sf_pos.setdefault(i, bucket(key=str(i))), r, fin)
                    add(sf_blocks.setdefault(groups[i - 1] or "?", bucket(key=groups[i - 1] or "?")), r, fin)

        if usable("quarterfinal", "quarterfinal", "semifinal"):
            used["quarterfinal"].append(year)
            for v in season["rounds"]["quarterfinal"]:
                ids = [int(c) for c in v["entrants"]]
                n = len(ids)
                qf_days += 1
                area = v.get("area") or "不明"
                vb = qf_venues.setdefault((year, area), {**bucket(year=year, area=area), "days": 0, "final": 0, "finalRows": []})
                vb["days"] += 1
                for i, cid in enumerate(ids):
                    res = by_id[cid]["results"]
                    semi = cid != wc and res.get("quarterfinal") in PASSING
                    fin = semi and res.get("semifinal") in PASSING
                    r = r_of(cid)
                    qf_total += 1
                    add(vb, r, semi)
                    if fin:
                        vb["final"] += 1
                        vb["finalRows"].append(r)
                    add(qf_order[QF_QUARTERS[i * 4 // n]], r, semi)
                    if i == 0:
                        add(qf_order["top"], r, semi)
                    if i == n - 1:
                        add(qf_order["tori"], r, semi)

    # 合計の確かめ(破れたら数え方が壊れている)
    if sum(b["n"] for b in sf_pos.values()) + sf_wc["n"] != sf_total:
        raise SystemExit("[build] round_stats: 準決勝の出番の合計が出場数と合わない")
    if sum(b["n"] for b in sf_blocks.values()) + sf_wc["n"] != sf_total:
        raise SystemExit("[build] round_stats: 準決勝のブロックの合計 + ワイルドカードが出場数と合わない")
    if sum(qf_order[k]["n"] for k in QF_QUARTERS) != qf_total:
        raise SystemExit("[build] round_stats: 準々決勝の4区分の合計が出場数と合わない")
    if not qf_order["top"]["n"] == qf_order["tori"]["n"] == qf_days:
        raise SystemExit("[build] round_stats: 準々決勝のトップバッター・トリの数が日数と合わない")
    if sum(b["n"] for b in qf_venues.values()) != qf_total:
        raise SystemExit("[build] round_stats: 準々決勝の会場の合計が出場数と合わない")

    sf_rows = [sf_pos[k] for k in sorted(sf_pos)]
    blocks = [sf_blocks[k] for k in sorted(sf_blocks)]
    venues = [qf_venues[k] for k in sorted(qf_venues)]
    order = [qf_order[k] for k in ("top", *QF_QUARTERS, "tori")]
    for b in [*sf_rows, sf_wc, *blocks, *venues, *order]:
        label = f"日程 {b.get('key') or (b.get('year'), b.get('area'))}"
        named.append((f"{label} 出場", b["n"], b["rows"]))
        named.append((f"{label} 先へ", b["next"], b["nextRows"]))
        if "final" in b:
            named.append((f"{label} 決勝", b["final"], b["finalRows"]))
    if used["semifinal"]:
        first = sf_rows[0]
        print(
            f"[build] 準決勝の出番順 {used['semifinal'][0]}〜{used['semifinal'][-1]}年: {sf_total}組 / "
            f"1番手(ワイルドカード以外) {first['next']}/{first['n']} / ワイルドカード {sf_wc['next']}/{sf_wc['n']} / "
            f"ブロック {' '.join(f'{b['key']} {b['next']}/{b['n']}' for b in blocks)}"
        )
    if used["quarterfinal"]:
        print(
            f"[build] 準々決勝の出番 {used['quarterfinal'][0]}〜{used['quarterfinal'][-1]}年: {qf_total}組 {qf_days}日 / "
            + " ".join(f"{b['key']} {b['next']}/{b['n']}" for b in order)
        )
    return {
        "years": used,
        "semifinalOrder": sf_rows,
        "semifinalWildcard": sf_wc,
        "semifinalBlocks": blocks,
        "quarterfinalVenues": venues,
        "quarterfinalOrder": order,
    }


def build_champions(
    finals_list: list[dict], combi_by_id: dict[int, dict], overrides: dict[str, dict]
) -> dict:
    """歴代王者(優勝者)のメタデータを集計する。

    出身地・結成年・生年月日は公式コンビDB(2015年以降のみ)由来のため、
    2001〜2010の王者は overrides/champions_meta.json で補完する。
    年齢は決勝(12月)時点の満年齢とみなし「優勝年 − 生年」で算出する
    (歴代王者はいずれも誕生日が決勝より前のため誤差なし)。
    """
    out = []
    for finals in sorted(finals_list, key=lambda f: f["year"]):
        year = finals["year"]
        champ = next((r for r in finals.get("finalRound", []) if r.get("champion")), None)
        if not champ:
            continue

        rec = combi_by_id.get(champ.get("combiId")) if champ.get("combiId") is not None else None
        ov = overrides.get(str(year), {})
        formed = rec.get("formed") if rec else None
        if formed is None:
            formed = ov.get("formed")
        members_src = (rec.get("members") if rec else None) or ov.get("members") or []

        members = []
        for m in members_src:
            birth = m.get("birth")
            age = year - int(birth[:4]) if birth and birth[:4].isdigit() else None
            members.append({"name": m.get("name"), "from": m.get("from"), "age": age})

        out.append(
            {
                "year": year,
                "name": champ["name"],
                "id": champ.get("combiId"),
                "formed": formed,
                "members": members,
            }
        )

    return {"champions": out}


# ROUND_KEYS から playoff(敗者復活戦)を除いた本線。到達段階の比較に使う。
# web/src/lib/rounds.ts の furthestRound() と同じ意味論(敗者復活戦は本線に数えない)
MAIN_ROUNDS = [rk for rk in ROUND_KEYS if rk != "playoff"]


def best_round(rec: dict) -> int:
    """全出場年を通じた最高到達ラウンド。0=不明、1..6 が MAIN_ROUNDS に対応。

    「到達」は当該年の results にそのキーが在ることで判定する(合否は問わない)。
    build_advancers と同じ判定基準。results が空の組(エントリーのみで結果が未確定。
    約3,271組で、その大半は進行中シーズン — 2026年1,875組・2025年679組)は 0 を返す。
    2001〜2010のアーカイブ由来は merge_archive_history で結果が入るので 0 にはならない。

    combi/index.json の5要素目として配る。int にしているのはラウンドキー文字列より
    gzip後で約12KB小さいため(実測: int +12.8KB / 文字列 +24.5KB)。
    """
    return max(
        (_round_level(hist.get("results") or {}) for hist in (rec.get("history") or {}).values()),
        default=0,
    )


def _round_level(results: dict) -> int:
    """1年分の results の到達段階。0=なし、1..6 が MAIN_ROUNDS に対応(合否は問わない)。"""
    level = 0
    for rk in results:
        if rk in MAIN_ROUNDS:
            level = max(level, MAIN_ROUNDS.index(rk) + 1)
    return level


# 最高戦績の「優勝」。MAIN_ROUNDS の決勝(6)の1つ上。web/src/lib/rounds.ts の BEST_CHAMPION と一致させる
BEST_CHAMPION = len(MAIN_ROUNDS) + 1


def _result_level(results: dict) -> int:
    """1年分の results の戦績段階。_round_level に「優勝=BEST_CHAMPION」を足したもの。"""
    if results.get("final") == "champion":
        return BEST_CHAMPION
    return _round_level(results)


def annotate_best_results(year_files: dict[int, dict], records: list[dict]) -> int:
    """各年度エントリーに best = その年まで(その年を含む)の最高戦績 を付ける。戻り値は付与件数。

    値は 1..6 = MAIN_ROUNDS、7 = 優勝(BEST_CHAMPION)。0(結果が1つも無い)はキーを付けない。
    後の年の成績は混ぜない(2016年の一覧に、2018年に優勝した組の「優勝」を出さない)。
    id の無いアーカイブ行は他の年と紐付けられないので、その年の results だけで決める。
    merge_archive_history の後に呼ぶこと(2001〜2010の出場を history に入れてから数えるため)。
    フロントは年度一覧のコンビ名横のバッジに使う(YearPage.tsx)。
    """
    by_id = {r["id"]: r for r in records}
    # コンビごとに (年, 段階) を年順に並べ、累積最大で「その年まで」を引けるようにする
    running: dict[int, list[tuple[int, int]]] = {}
    for rid, rec in by_id.items():
        pairs = sorted(
            (int(y), _result_level(h.get("results") or {})) for y, h in (rec.get("history") or {}).items()
        )
        acc, best = [], 0
        for y, lv in pairs:
            best = max(best, lv)
            acc.append((y, best))
        running[rid] = acc

    def until(rid, year: int) -> int:
        best = 0
        for y, lv in running.get(rid, []):
            if y > year:
                break
            best = lv
        return best

    count = 0
    for year, yf in year_files.items():
        for e in yf["entries"]:
            own = _result_level(e.get("results") or {})
            lv = max(own, until(e.get("id"), year)) if e.get("id") is not None else own
            if lv:
                e["best"] = lv
                count += 1
    return count


def build_member_index(records: list[dict]) -> tuple[list[list[str]], int]:
    """combi/index.json と同じ並び(id昇順)のメンバー名検索索引を作る。

    行 i は index.json の行 i と同じコンビ。各行は [名前, かな, 名前, かな, ...] の
    フラット配列(かな欠損は空文字)。名前が無いメンバーは検索できないので落とす。
    メンバーが居ない/全員名前なしのコンビも空配列の行を残す(落とすと位置がずれる)。

    各行にidを持たせない(位置対応にする)のは、持たせるとgzip後に約+11%になるため。
    消費側は index[i] を同じ添字で引けるので、idは不要。呼び出し側は index と同じ
    sorted(records, key=id) を渡すこと(行数の一致は build() で検証する)。

    正規化(NFKC・ひらがな→カタカナ等)はここでは行わない。焼き込むと配信量が
    約+28%になる一方、クライアント側の正規化は初回1回きり約100msで済むため。
    """
    out: list[list[str]] = []
    dropped = 0
    for rec in records:
        row: list[str] = []
        for m in rec.get("members") or []:
            name = (m.get("name") or "").strip()
            if not name:
                dropped += 1
                continue
            row.append(name)
            row.append((m.get("kana") or "").strip())
        out.append(row)
    return out, dropped


ADVANCER_TIERS = ["quarterfinal", "semifinal", "final"]  # 昇順(final が最上位)


def build_advancers(records: list[dict]) -> dict:
    """準々決勝以上に到達したコンビを最高到達ラウンド別に集計する。

    最高到達ラウンド(準々決勝/準決勝/決勝)で相互排他に3グループへ分割する
    (決勝到達組は決勝グループのみ)。準々決勝の独立ラウンドは毎年あるわけでは
    ないため「到達」は3キーの有無で判定する(合否は問わない)。
    出身地・生年は公式コンビDB(2015年以降)/レガシー由来のため、それ以外は欠損のまま。
    age は「初めてその最高ラウンドに到達した年 − 生年」で算出する。
    entryYears は最高ラウンドに関係ない全出場年(昇順)。年度ページの
    「資格がありながら未エントリー」判定が、その年に出たか/前後に出たかを見るのに使う。
    records は merge_archive_history 後を渡すこと(2001〜2010の出場も含める)。
    """
    tiers: dict[str, list] = {r: [] for r in ADVANCER_TIERS}
    for rec in records:
        reached: dict[str, list[int]] = {r: [] for r in ADVANCER_TIERS}
        for year_str, entry in rec.get("history", {}).items():
            res = entry.get("results", {})
            for r in ADVANCER_TIERS:
                if r in res:
                    reached[r].append(int(year_str))
        max_r = next((r for r in reversed(ADVANCER_TIERS) if reached[r]), None)
        if max_r is None:
            continue
        years = sorted(reached[max_r])
        first_year = years[0]
        members = []
        for m in rec.get("members", []):
            birth = m.get("birth")
            age = first_year - int(birth[:4]) if birth and birth[:4].isdigit() else None
            members.append({"name": m.get("name"), "from": m.get("from"), "age": age})
        tiers[max_r].append(
            {
                "id": rec["id"],
                "name": rec["name"],
                "formed": rec.get("formed"),
                "firstYear": first_year,
                "reachCount": len(years),
                "entryYears": sorted(int(y) for y in rec.get("history", {})),
                "members": members,
            }
        )
    for r in ADVANCER_TIERS:
        tiers[r].sort(key=lambda c: (c["firstYear"], c["name"]))
    # 上位ラウンドから並べる: 決勝 → 準決勝 → 準々決勝
    order = ["final", "semifinal", "quarterfinal"]
    return {"tiers": [{"round": r, "combis": tiers[r]} for r in order]}


def merge_archive_history(records: list[dict], year_files: dict[int, dict]) -> int:
    """official-archive 年度(2001〜2010)の id 付き entry を、該当コンビの history に統合する。

    公式コンビDB由来の history は2015年以降しか無いため、アーカイブ参加を逆マージして
    コンビ詳細ページに pre-2015 の出場行を表示できるようにする。戻り値は追記した行数。
    """
    by_id = {r["id"]: r for r in records}
    added = 0
    for year, yf in year_files.items():
        if yf.get("source") != "official-archive":
            continue
        for e in yf["entries"]:
            rec = by_id.get(e.get("id"))
            if rec is None:
                continue
            # アーカイブ(2001〜2010)とDB(2015+)は年が重ならないので、既に行があれば
            # 同じ年の別の行 = アーカイブ上で全半角違いに分かれた同じコンビ(2008年の
            # 「NON STYLE」=決勝優勝 と「ＮＯＮ ＳＴＹＬＥ」=準決勝まで 等、約20件)。
            # 後勝ちで上書きすると優勝や決勝進出が消えるので、回戦ごとに和を取る
            hist = rec.setdefault("history", {})
            prev = hist.get(str(year))
            hist[str(year)] = {
                "no": e.get("no") if prev is None or prev.get("no") is None else prev["no"],
                "results": e["results"] if prev is None else _merge_results(prev["results"], e["results"]),
            }
            added += 1
    return added


# 同じ回戦に2つの結果があるときの優先度。分割された行の境目では、次の回戦が
# 別表記で載っているため「推定敗退」が出る。直接観測した結果を優先する
_RESULT_STRENGTH = {"champion": 5, "seed_pass": 4, "pass": 3, "fail": 2, "fail_inferred": 1}


def _merge_results(a: dict, b: dict) -> dict:
    """2つの results を回戦ごとに合わせた新しい dict(年度ファイル側の results は書き換えない)。"""
    out = dict(a)
    for rk, res in b.items():
        if rk not in out or _RESULT_STRENGTH.get(res, 0) > _RESULT_STRENGTH.get(out[rk], 0):
            out[rk] = res
    return out


def _make_final_identity(all_finals: list[dict]):
    """finals の firstRound/finalRound 行 → コンビ同一性キーを返す関数を作る。

    キーは combiId 優先。null の行は全年 firstRound からの正規化名→ID逆引きが
    一意に決まる場合のみそのIDへ統合し、曖昧(同名別コンビ)や不明なら名前キーで
    独立カウントする(link() と同じく誤リンクより未リンクを優先)。
    """
    ids_by_name: dict[str, set] = defaultdict(set)
    for finals in all_finals:
        for row in finals.get("firstRound", []):
            if row.get("combiId") is not None:
                ids_by_name[_norm_name(row["name"])].add(row["combiId"])

    def identity(row: dict) -> int | str:
        key = row.get("combiId")
        if key is None:
            nm = _norm_name(row["name"])
            known = ids_by_name.get(nm, set())
            key = next(iter(known)) if len(known) == 1 else f"name:{nm}"
        return key

    return identity


def normalize_first_round_ranks(all_finals: list[dict]) -> list[str]:
    """firstRound の rank を「1本目(ファーストラウンド)の順位」にそろえる。戻り値は振り直した年の説明。

    公式アーカイブ final.htm の「順位」欄は年によって意味が違い、2007・2008年は決勝全体の最終順位
    (王者=1)が入っている(2002年などは1本目の順位)。合計点が高いのに rank が下、という逆転が1組でも
    ある年は rank 欄を1本目の順位として信用できないので、合計点から振り直す(同点は同順位)。
    逆転の無い年は触らない。同点の年の公式の決着(2021年の錦鯉とインディアンス等)を残すため。
    """
    notes = []
    for finals in all_finals:
        rows = [r for r in finals.get("firstRound", []) if r.get("total") is not None]
        ranked = [r for r in rows if r.get("rank") is not None]
        bad = next(
            (
                (a, b)
                for a in ranked
                for b in ranked
                if a["total"] > b["total"] and a["rank"] > b["rank"]
            ),
            None,
        )
        if bad is None:
            continue
        a, b = bad
        notes.append(
            f"{finals['year']}: rank 欄が1本目の合計点の順と食い違うので合計点から振り直した"
            f"(例: {a['name']} {a['total']}点が rank {a['rank']}、{b['name']} {b['total']}点が rank {b['rank']})"
        )
        for r in rows:
            r["rank"] = 1 + sum(1 for x in rows if x["total"] > r["total"])
    return notes


def annotate_final_appearances(all_finals: list[dict]) -> None:
    """finals の firstRound 各行に finalAppearance(その年時点で通算N回目の決勝進出)を付与する。"""
    identity = _make_final_identity(all_finals)
    count: dict = defaultdict(int)
    for finals in sorted(all_finals, key=lambda f: f["year"]):
        for row in finals.get("firstRound", []):
            key = identity(row)
            count[key] += 1
            row["finalAppearance"] = count[key]


def _load_final_votes() -> dict:
    """overrides/final_votes.json(最終決戦の審査員別投票、出典=各年Wikipedia)を読む。"""
    path = OVERRIDES_DIR / "final_votes.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def merge_final_votes(all_finals: list[dict], votes_by_year: dict) -> list[str]:
    """finals の finalRound 各行へ voters(その組に投票した審査員名)をマージする。

    手入力ミス(表記違い・転記ミス)検知のため年単位で検証し、不整合があれば
    その年を丸ごとスキップして警告する(voters の有無が年内で混在しないように)。
    voters は judges 配列の並び順に正規化して格納する。
    """
    problems = []
    finals_by_year = {f["year"]: f for f in all_finals}
    for year_str, entries in sorted(votes_by_year.items()):
        year = int(year_str)
        finals = finals_by_year.get(year)
        if finals is None:
            problems.append(f"{year}: finals データが存在しない")
            continue
        final_round = finals.get("finalRound", [])
        judge_order = {j: i for i, j in enumerate(finals.get("judges", []))}
        by_name = {_norm_name(e["name"]): e for e in entries}
        errs = []
        if set(by_name) != {_norm_name(r["name"]) for r in final_round}:
            errs.append("コンビ名の集合が finalRound と一致しない(0票の組も全組列挙する)")
        all_voters = [v for e in entries for v in e["voters"]]
        if len(all_voters) != len(set(all_voters)):
            errs.append("同一審査員が複数回投票している")
        unknown = [v for v in all_voters if v not in judge_order]
        if unknown:
            errs.append(f"judges に無い審査員名: {unknown}")
        if not errs:
            for row in final_round:
                e = by_name[_norm_name(row["name"])]
                if row.get("votes") is not None and len(e["voters"]) != row["votes"]:
                    errs.append(f"{row['name']}: voters {len(e['voters'])}名 ≠ votes {row['votes']}")
        if errs:
            problems.extend(f"{year}: {e}" for e in errs)
            continue
        for row in final_round:
            row["voters"] = sorted(
                by_name[_norm_name(row["name"])]["voters"], key=judge_order.__getitem__
            )
    for p in problems:
        print(f"[build] final_votes整合性警告: {p}")
    return problems


def apply_season_results(records: list[dict], overrides: dict) -> dict:
    """公式コンビDBがまだ「出場予定」の結果を overrides/season_results.json で先に埋める。

    決勝・敗者復活戦の結果は放送の夜に決まるが、公式DBの更新は数日遅れることがある。その間だけ使う橋渡し。
    埋めるのは、その年の履歴がある組の、結果が無いか「出場予定」(scheduled)の回戦だけ。公式に結果があれば
    公式を使い(同じなら「追いついた」、違えば警告)、こちらでは上書きしない。履歴の無い組は警告して飛ばす。
    戻り値は年 → {filled, caught_up, conflicts, missing} の件数(テスト・ログ用)。
    """
    by_id = {r["id"]: r for r in records}
    report: dict = {}
    for year_str, rounds in overrides.items():
        if not year_str.isdigit():
            continue
        counts = {"filled": 0, "caught_up": 0, "conflicts": [], "missing": []}
        for round_key, by_result in rounds.items():
            if round_key.startswith("_"):
                continue
            if round_key not in ROUND_KEYS:
                raise SystemExit(f"season_results.json: {year_str} の回戦名が不正: {round_key}")
            for result, ids in by_result.items():
                for cid in ids:
                    entry = by_id.get(cid, {}).get("history", {}).get(year_str)
                    if entry is None:
                        counts["missing"].append(cid)
                        continue
                    results = entry.setdefault("results", {})
                    now = results.get(round_key)
                    if now is None or now == "scheduled":
                        results[round_key] = result
                        counts["filled"] += 1
                    elif now == result:
                        counts["caught_up"] += 1
                    else:
                        counts["conflicts"].append(f"{cid} {round_key}: 公式 {now} / 先回り {result}")
        report[year_str] = counts
        print(
            f"[build] 先回りの結果 {year_str}: 埋めた {counts['filled']} / 公式が追いついた {counts['caught_up']}"
            + (" (この年は season_results.json から消してよい)" if counts["filled"] == 0 and not counts["conflicts"] else "")
        )
        for c in counts["conflicts"]:
            print(f"[build] 先回りの結果の警告: {year_str}: 公式と食い違うので公式を使う {c}")
        if counts["missing"]:
            print(f"[build] 先回りの結果の警告: {year_str}: その年の履歴が無い組 {counts['missing']}")
    return report


def _load_season_results() -> dict:
    """overrides/season_results.json(年 → 回戦 → 結果 → [コンビID])を読む。"""
    path = OVERRIDES_DIR / "season_results.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _load_wildcards() -> dict:
    """overrides/wildcard.json(年 → ワイルドカード勝者 {id, name, source})を読む。"""
    path = OVERRIDES_DIR / "wildcard.json"
    if not path.exists():
        return {}
    return {k: v for k, v in json.loads(path.read_text(encoding="utf-8")).items() if k.isdigit()}


def annotate_wildcards(
    year_files: dict[int, dict], records: list[dict], overrides: dict
) -> tuple[dict[int, int], list[str]]:
    """ワイルドカード(準々決勝の敗退組から投票で準決勝へ進む1組)の勝者に印を付ける。

    年度ファイルの行に wildcard: true、コンビの history[年] にも wildcard: true(コンビ詳細の束に載せる)。
    勝者は overrides/wildcard.json の id。公式DBは勝者の準々決勝を後から「通過」に書き換える年が
    多いので、結果からは決められない。表に無い年だけ「準々決勝が敗退なのに準決勝に結果がある組」が
    ちょうど1組ならそれを勝者とし、表への追記を促す(新シーズン用)。
    表の組がその年の準々決勝と準決勝の両方に結果を持たなければ付けずに警告する(誤った印より印なし)。
    戻り値 = ({年: 勝者のコンビID}, 警告)。
    """
    problems = []
    winners: dict[int, int] = {}
    rec_by_id = {r["id"]: r for r in records}
    for year, yf in sorted(year_files.items()):
        rows_by_id = {e["id"]: e for e in yf["entries"] if e.get("id") is not None}
        # 敗退から準決勝へ進んだ組(書き換え前ならワイルドカードの勝者)
        derived = sorted(
            cid
            for cid, e in rows_by_id.items()
            if e["results"].get("quarterfinal") in ("fail", "fail_inferred")
            and "semifinal" in e["results"]
        )
        entry = overrides.get(str(year))
        if entry is None:
            if not derived:
                continue
            if len(derived) > 1:
                problems.append(f"{year}: 準々決勝で敗退して準決勝に出た組が {len(derived)} 組ある {derived}")
                continue
            target = derived[0]
            problems.append(
                f"{year}: overrides/wildcard.json に無いので {rows_by_id[target]['name']}(id {target}) を"
                "自動で勝者にした。表に1年分を足すこと"
            )
        else:
            target = entry["id"]
            if derived and derived != [target]:
                problems.append(f"{year}: 表の勝者 id {target} と、敗退から準決勝へ進んだ組 {derived} が食い違う")
        row = rows_by_id.get(target)
        if row is None or "quarterfinal" not in row["results"] or "semifinal" not in row["results"]:
            problems.append(
                f"{year}: 勝者 id {target} がこの年の準々決勝と準決勝の両方に結果を持たない(印を付けない)"
            )
            continue
        row["wildcard"] = True
        hist = rec_by_id.get(target, {}).get("history", {}).get(str(year))
        if hist is not None:
            hist["wildcard"] = True
        winners[year] = target
    for p in problems:
        print(f"[build] wildcard整合性警告: {p}")
    return winners, problems


def _load_finals_extra() -> dict:
    """overrides/finals_extra.json(2001〜2010の出番順・敗者復活、出典=Wikipedia本体記事)を読む。"""
    path = OVERRIDES_DIR / "finals_extra.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def merge_finals_extra(all_finals: list[dict], extra_by_year: dict) -> list[str]:
    """finals へ出番順(firstRoundOrder/finalOrder)をマージする。

    手入力ミス検知のため年×フィールド単位で検証し、不整合があればそのフィールドを
    スキップして警告する。検証: NFKC名前セットが当該ラウンドと一致し、値が
    1..N の順列であること。override は既存の order より優先する。
    """
    problems = []
    finals_by_year = {f["year"]: f for f in all_finals}
    for year_str, extra in sorted(extra_by_year.items()):
        year = int(year_str)
        finals = finals_by_year.get(year)
        if finals is None:
            problems.append(f"{year}: finals データが存在しない")
            continue
        for field, round_key in (("firstRoundOrder", "firstRound"), ("finalOrder", "finalRound")):
            orders = extra.get(field)
            if orders is None:
                continue
            rows = finals.get(round_key, [])
            by_name = {_norm_name(n): v for n, v in orders.items()}
            if set(by_name) != {_norm_name(r["name"]) for r in rows}:
                problems.append(f"{year}: {field} のコンビ名集合が {round_key} と一致しない")
                continue
            if sorted(by_name.values()) != list(range(1, len(rows) + 1)):
                problems.append(f"{year}: {field} の値が 1..{len(rows)} の順列でない")
                continue
            for row in rows:
                row["order"] = by_name[_norm_name(row["name"])]
    for p in problems:
        print(f"[build] finals_extra整合性警告: {p}")
    return problems


def annotate_revivals(
    all_finals: list[dict], year_files: dict[int, dict], extra_by_year: dict
) -> list[str]:
    """finals の firstRound の敗者復活組に revival: true を付与する。

    2015年以降は years の playoff 結果(pass がその年の敗者復活勝者)から自動導出し、
    2002〜2010は overrides/finals_extra.json の revival(出典=Wikipedia)を使う。
    敗者復活戦の無い2001年はどちらも無いので付与なし。改名等で決勝行と照合できない
    場合は警告してスキップする(誤マークより未マークを優先)。
    """
    problems = []
    for finals in all_finals:
        year = finals["year"]
        rows = finals.get("firstRound", [])
        target_id = None
        target_name = extra_by_year.get(str(year), {}).get("revival")
        if target_name is None:
            yf = year_files.get(year)
            if yf is None:
                continue
            winners = [
                e for e in yf["entries"] if e.get("results", {}).get("playoff") == "pass"
            ]
            if not winners:
                continue
            if len(winners) > 1:
                problems.append(f"{year}: playoff pass が {len(winners)} 組ある")
                continue
            target_id = winners[0].get("id")
            target_name = winners[0]["name"]
        row = None
        if target_id is not None:
            row = next((r for r in rows if r.get("combiId") == target_id), None)
        if row is None:
            nm = _norm_name(target_name)
            row = next((r for r in rows if _norm_name(r["name"]) == nm), None)
        if row is None:
            problems.append(f"{year}: 敗者復活 {target_name} が firstRound に見つからない")
            continue
        row["revival"] = True
    for p in problems:
        print(f"[build] revival整合性警告: {p}")
    return problems


def _find_champion_first_round(finals: dict) -> dict | None:
    """その年の優勝コンビの firstRound 行を返す(combiId優先、次にNFKC名で照合)。"""
    champ = next((r for r in finals.get("finalRound", []) if r.get("champion")), None)
    if champ is None:
        return None
    rows = finals.get("firstRound", [])
    if champ.get("combiId") is not None:
        row = next((r for r in rows if r.get("combiId") == champ["combiId"]), None)
        if row is not None:
            return row
    nm = _norm_name(champ["name"])
    return next((r for r in rows if _norm_name(r["name"]) == nm), None)


def build_finals_stats(
    all_finals: list[dict],
    records: list[dict],
    champions: dict,
    venues: dict[str, list[str]] | None = None,
    finals_dates: dict[int, tuple[int, int, int]] | None = None,
) -> dict:
    """決勝データ横断の統計(data/finals_stats.json)を集計する。

    出番順・順位・偏差値は各年 finals から、結成年数は merge_archive_history 後の
    records から、優勝系列は champions.json(2001〜2010の結成年補完済み)から算出。
    出番順が不明(order null)の行・結成年不明の組は分母から除外する。
    venues(overrides/judges.json の会場票列。2001年の大阪/札幌/福岡)は1人あたり平均点から外す。
    finals_dates(決勝開催日)は決勝進出者の満年齢に使い、無い年は12月31日で数える(people_stats と同じ)。
    """
    by_id = {r["id"]: r for r in records}
    finals_sorted = sorted(all_finals, key=lambda f: f["year"])
    roster, ridx = _finals_roster(finals_sorted)
    # (年, コンビID) → roster の添字。records の history から数える集計(B4)を roster へつなぐ
    roster_by_id = {(r["year"], r["combiId"]): i for i, r in enumerate(roster) if r["combiId"] is not None}

    def roster_row(year: int, name: str, combi_id: int | None) -> int:
        """その年の決勝の行の添字。得点表にまだ無い組(シーズン中に決勝進出が決まった組など)は名簿に足す"""
        key = (year, combi_id)
        if combi_id is None or key not in roster_by_id:
            roster.append({"year": year, "name": name, "combiId": combi_id})
            if combi_id is not None:
                roster_by_id[key] = len(roster) - 1
            return len(roster) - 1
        return roster_by_id[key]

    # --- B1: 1本目出番順別(分母=orderが判明している行のみ)。rows・finalRoundRows は roster の添字 ---
    first_order: dict[int, dict] = defaultdict(
        lambda: {"appearances": 0, "finalists": 0, "wins": 0, "winners": [], "rows": [], "finalRoundRows": []}
    )
    # --- B2: 最終決戦出番順別 ---
    final_order: dict[int, dict] = defaultdict(
        lambda: {"appearances": 0, "wins": 0, "winners": [], "rows": []}
    )
    # --- B3: 王者の1本目順位別 ---
    champ_rank: dict[int, dict] = defaultdict(lambda: {"count": 0, "winners": []})
    # --- B9: 敗者復活 vs ストレート(制度のある2002年以降が分母) ---
    revival_winners = []
    def _revival_bucket() -> dict:
        return {"appearances": 0, "finalists": 0, "wins": 0, "rows": [], "finalRoundRows": [], "winRows": []}

    revival_bucket = _revival_bucket()
    straight_bucket = _revival_bucket()
    # --- B10: 通算N回目の決勝で優勝(finalAppearance注釈から) ---
    champ_nth: dict[int, dict] = defaultdict(lambda: {"count": 0, "winners": []})

    for finals in finals_sorted:
        year = finals["year"]
        finalist_ids = {
            r["combiId"] for r in finals.get("finalRound", []) if r.get("combiId") is not None
        }
        finalist_names = {_norm_name(r["name"]) for r in finals.get("finalRound", [])}
        champ_row = _find_champion_first_round(finals)
        for row in finals.get("firstRound", []):
            is_finalist = (
                row.get("combiId") in finalist_ids or _norm_name(row["name"]) in finalist_names
            )
            ri = ridx[id(row)]
            if year >= 2002:  # 2001年は敗者復活戦なし
                bucket = revival_bucket if row.get("revival") else straight_bucket
                bucket["appearances"] += 1
                bucket["rows"].append(ri)
                bucket["finalists"] += is_finalist
                if is_finalist:
                    bucket["finalRoundRows"].append(ri)
                if row is champ_row:
                    bucket["wins"] += 1
                    bucket["winRows"].append(ri)
                    if row.get("revival"):
                        revival_winners.append(
                            {"year": year, "name": row["name"], "combiId": row.get("combiId")}
                        )
            order = row.get("order")
            if order is None:
                continue
            slot = first_order[order]
            slot["appearances"] += 1
            slot["rows"].append(ri)
            slot["finalists"] += is_finalist
            if is_finalist:
                slot["finalRoundRows"].append(ri)
            if row is champ_row:
                slot["wins"] += 1
                slot["winners"].append(
                    {"year": year, "name": row["name"], "combiId": row.get("combiId")}
                )
        for row in finals.get("finalRound", []):
            order = row.get("order")
            if order is None:
                continue
            slot = final_order[order]
            slot["appearances"] += 1
            match = _finalist_matcher([row])
            hit = next((r for r in finals.get("firstRound", []) if match(r)), None)
            slot["rows"].append(
                ridx[id(hit)] if hit is not None else roster_row(year, row["name"], row.get("combiId"))
            )
            if row.get("champion"):
                slot["wins"] += 1
                slot["winners"].append(
                    {"year": year, "name": row["name"], "combiId": row.get("combiId")}
                )
        if champ_row is not None and champ_row.get("rank") is not None:
            r = champ_rank[champ_row["rank"]]
            r["count"] += 1
            r["winners"].append(
                {"year": year, "name": champ_row["name"], "combiId": champ_row.get("combiId")}
            )
        if champ_row is not None and champ_row.get("finalAppearance"):
            n = champ_row["finalAppearance"]
            champ_nth[n]["count"] += 1
            champ_nth[n]["winners"].append(
                {"year": year, "name": champ_row["name"], "combiId": champ_row.get("combiId")}
            )

    # --- B4: 結成年数別(結成N年 = 大会年 − 結成年。出場資格と同じ数え方) ---
    formation: dict[str, dict[int, int]] = {r: defaultdict(int) for r in ADVANCER_TIERS}
    # 決勝だけ名前を持つ(準決勝・準々決勝は延べ数百〜千組あるので数だけ)
    formation_final_rows: dict[int, list] = defaultdict(list)
    unknown_formed = {r: 0 for r in ADVANCER_TIERS}
    for rec in records:
        formed = rec.get("formed")
        for year_str, entry in rec.get("history", {}).items():
            res = entry.get("results", {})
            for round_key in ADVANCER_TIERS:
                if round_key not in res:
                    continue
                span = int(year_str) - formed if formed is not None else None
                if span is None or span < 0:
                    unknown_formed[round_key] += 1
                else:
                    formation[round_key][span] += 1
                    if round_key == "final":
                        formation_final_rows[span].append(roster_row(int(year_str), rec["name"], rec["id"]))
    champion_formation: dict[int, dict] = defaultdict(lambda: {"count": 0, "combis": []})
    for ch in champions.get("champions", []):
        if ch.get("formed") is None:
            continue
        span = ch["year"] - ch["formed"]
        champion_formation[span]["count"] += 1
        champion_formation[span]["combis"].append({"year": ch["year"], "name": ch["name"], "combiId": ch.get("id")})

    # --- B5: 得点偏差値(各年firstRound内で標準化、丸め後に同点判定) ---
    deviations = []
    order_devs: dict[int, list[float]] = defaultdict(list)  # H: 出番順別の平均偏差値
    for finals in finals_sorted:
        rows = [r for r in finals.get("firstRound", []) if r.get("total") is not None]
        totals = [r["total"] for r in rows]
        if len(totals) < 2:
            continue
        mean = statistics.fmean(totals)
        sd = statistics.pstdev(totals)
        if sd == 0:
            continue
        for row in rows:
            if row.get("order") is not None:
                order_devs[row["order"]].append(50 + 10 * (row["total"] - mean) / sd)
            deviations.append(
                {
                    "year": finals["year"],
                    "name": row["name"],
                    "combiId": row.get("combiId"),
                    "total": row["total"],
                    "deviation": round(50 + 10 * (row["total"] - mean) / sd, 1),
                    "firstRoundRank": row.get("rank"),
                }
            )
    deviations.sort(key=lambda d: (-d["deviation"], d["year"], d["name"]))
    # B1 の各出番に平均偏差値を足す(偏差値は B5 と同じ年内の式。丸めは平均を取った後)
    for order, devs in order_devs.items():
        if order in first_order:
            first_order[order]["meanDeviation"] = round(statistics.fmean(devs), 1)
    rank = 0
    for i, d in enumerate(deviations):
        if i == 0 or d["deviation"] != deviations[i - 1]["deviation"]:
            rank = i + 1
        d["rank"] = rank

    # --- B6: 最終決戦進出回数(combiId優先、null行はNFKC名キー) ---
    fr_count: dict = defaultdict(lambda: {"value": 0, "years": [], "name": None, "id": None})
    for finals in finals_sorted:
        for row in finals.get("finalRound", []):
            cid = row.get("combiId")
            key = cid if cid is not None else f"name:{_norm_name(row['name'])}"
            slot = fr_count[key]
            slot["value"] += 1
            slot["years"].append(finals["year"])
            slot["id"] = cid
            # 表示名は公式DBの現行名(改名反映)。無ければ finals の表記
            rec = by_id.get(cid) if cid is not None else None
            slot["name"] = rec["name"] if rec else row["name"]
    fr_ranked = sorted(fr_count.values(), key=lambda s: (-s["value"], s["name"]))
    most_final_rounds = _top_with_ties(fr_ranked, 30)

    # --- B8: 全期間(2001〜)の決勝進出回数と無冠の帝王 ---
    # rankings.json の通算記録(2015年以降)と違い、決勝は全期間データが揃うのでここで集計する
    identity = _make_final_identity(all_finals)
    fa_count: dict = defaultdict(
        lambda: {"value": 0, "years": [], "wins": 0, "name": None, "id": None}
    )
    for finals in finals_sorted:
        champ = next((r for r in finals.get("finalRound", []) if r.get("champion")), None)
        champ_key = identity(champ) if champ is not None else None
        for row in finals.get("firstRound", []):
            key = identity(row)
            slot = fa_count[key]
            slot["value"] += 1
            slot["years"].append(finals["year"])
            if key == champ_key:
                slot["wins"] += 1
            cid = key if isinstance(key, int) else None
            slot["id"] = cid
            # 表示名は公式DBの現行名(改名反映)。無ければ finals の表記
            rec = by_id.get(cid) if cid is not None else None
            slot["name"] = rec["name"] if rec else row["name"]
    fa_ranked = sorted(fa_count.values(), key=lambda s: (-s["value"], s["name"]))
    most_finals_all = _top_with_ties(fa_ranked, 30)
    # 無冠の帝王: 複数回決勝に進みながら優勝なし(1回のみの組は多すぎるので対象外)
    uncrowned = [s for s in fa_ranked if s["wins"] == 0 and s["value"] >= 2]

    # --- B7: 事務所別 延べ決勝進出(belongの現行表記で集計) ---
    agency: dict[str, dict] = defaultdict(lambda: {"value": 0, "ids": defaultdict(int)})
    agency_excluded = 0
    for finals in finals_sorted:
        for row in finals.get("firstRound", []):
            cid = row.get("combiId")
            rec = by_id.get(cid) if cid is not None else None
            if rec is None:
                agency_excluded += 1
                continue
            name = _agency_name(rec.get("belong")) or "不明"
            agency[name]["value"] += 1
            agency[name]["ids"][cid] += 1
    agency_rows = [
        {
            "agency": name,
            "value": s["value"],
            "combis": len(s["ids"]),
            # その事務所の組と決勝進出の回数(表示名は公式DBの現行名)。回数の多い順
            "names": sorted(
                ({"name": by_id[cid]["name"], "combiId": cid, "n": n} for cid, n in s["ids"].items()),
                key=lambda c: (-c["n"], c["name"]),
            ),
        }
        for name, s in agency.items()
    ]
    agency_rows.sort(key=lambda a: (-a["value"], a["agency"]))

    # --- B13: コンビ名の文字数と成績(「短い名前ほど優勝する」説の検証) ---
    def _name_len(name: str) -> int:
        return len(_norm_name(name).replace(" ", ""))

    name_len_counts: dict[int, dict] = defaultdict(
        lambda: {"entrants": 0, "finalists": 0, "champions": 0, "finalCombis": [], "championCombis": []}
    )
    for rec in records:
        name_len_counts[_name_len(rec["name"])]["entrants"] += 1
    for slot in sorted(fa_ranked, key=lambda s: s["years"][0]):  # 一覧は初めて決勝に出た年の順
        ln = name_len_counts[_name_len(slot["name"])]
        combi = {"name": slot["name"], "combiId": slot["id"]}
        ln["finalists"] += 1
        ln["finalCombis"].append(combi)
        ln["champions"] += slot["wins"] > 0
        if slot["wins"] > 0:
            ln["championCombis"].append(combi)
    name_length_rows = [{"length": ln, **name_len_counts[ln]} for ln in sorted(name_len_counts)]

    # --- B12: 1本目の1位と2位の点差(大接戦/大差の年) ---
    margins = []
    for finals in finals_sorted:
        rows = sorted(
            (r for r in finals.get("firstRound", []) if r.get("total") is not None),
            key=lambda r: -r["total"],
        )
        if len(rows) < 2:
            continue
        margins.append(
            {
                "year": finals["year"],
                "first": {
                    "name": rows[0]["name"],
                    "combiId": rows[0].get("combiId"),
                    "total": rows[0]["total"],
                },
                "second": {
                    "name": rows[1]["name"],
                    "combiId": rows[1].get("combiId"),
                    "total": rows[1]["total"],
                },
                "margin": rows[0]["total"] - rows[1]["total"],
            }
        )

    # --- B14: 決勝の連続進出(大会連続)と、次の大会でも決勝に来た割合 ---
    # 開かれた大会の並びで数える(2011〜2014は大会が無いので 2010→2015 は続けて数える)。
    # 名寄せは B8 と同じ identity。1組に連続区間が複数あれば最長の1つだけ出す
    held = [f["year"] for f in finals_sorted]
    held_pos = {y: i for i, y in enumerate(held)}
    streak_rows = []
    for key, slot in fa_count.items():
        length, s, e = _longest_streak(sorted({held_pos[y] for y in slot["years"]}))
        if length < 2:
            continue
        streak_rows.append(
            {
                "id": slot["id"],
                "name": slot["name"],
                "value": length,
                "start": held[s],
                "end": held[e],
                "ongoing": held[e] == held[-1],
            }
        )
    streak_rows.sort(key=lambda r: (-r["value"], r["start"], r["name"]))
    keys_by_year = [{identity(r) for r in f.get("firstRound", [])} for f in finals_sorted]
    repeat = {
        "pairs": sum(len(a) for a in keys_by_year[:-1]),
        "back": sum(len(a & b) for a, b in zip(keys_by_year, keys_by_year[1:])),
        # 次の大会でも決勝に来た組の、次の大会の行(roster の添字)
        "rows": [
            ridx[id(r)]
            for prev, f in zip(keys_by_year, finals_sorted[1:])
            for r in f.get("firstRound", [])
            if identity(r) in prev
        ],
    }

    # --- B15: ラストイヤー(結成年数 = その年の上限)で決勝に進んだ組 ---
    # 比べる相手として、決勝進出の延べ組数と優勝数(全体)も一緒に出す
    last_rows = []
    total_finalists = 0
    total_champions = 0
    unknown_formed_finalists = 0
    for finals in finals_sorted:
        year = finals["year"]
        final_keys = {identity(r) for r in finals.get("finalRound", [])}
        champ = next((r for r in finals.get("finalRound", []) if r.get("champion")), None)
        champ_key = identity(champ) if champ is not None else None
        total_champions += champ is not None
        for row in finals.get("firstRound", []):
            total_finalists += 1
            rec = by_id.get(row.get("combiId"))
            formed = rec.get("formed") if rec else None
            if formed is None:
                unknown_formed_finalists += 1
                continue
            if year - formed != _m1_limit_years(year):
                continue
            key = identity(row)
            # 1本目の順位。rank は build() が normalize_first_round_ranks で1本目の順位にそろえ済み
            # (同点の公式の決着も残る)。rank が無いデータだけ合計点から数える(同点は同順位)
            first_rank = row.get("rank") or 1 + sum(
                1
                for r in finals.get("firstRound", [])
                if (r.get("total") or 0) > (row.get("total") or 0)
            )
            last_rows.append(
                {
                    "year": year,
                    "name": row["name"],
                    "combiId": row.get("combiId"),
                    "formed": formed,
                    "rank": first_rank,
                    "finalRound": key in final_keys,
                    "champion": key == champ_key,
                }
            )

    # --- B16: 1人あたり平均点(審査員の人数が年で5〜9人と違うので合計点ではなくこちらで比べる) ---
    venue_map = venues or {}
    per_judge = []
    for finals in finals_sorted:
        year = finals["year"]
        venue_set = set(venue_map.get(str(year), []))
        cols = [i for i, j in enumerate(finals.get("judges", [])) if j not in venue_set]
        for row in finals.get("firstRound", []):
            scores = row.get("scores") or []
            vals = [scores[i] for i in cols if i < len(scores) and scores[i] is not None]
            if not vals:
                continue
            per_judge.append(
                {
                    "year": year,
                    "name": row["name"],
                    "combiId": row.get("combiId"),
                    "total": row.get("total"),
                    "judges": len(vals),
                    "perJudge": round(statistics.fmean(vals), 2),
                }
            )
    per_judge.sort(key=lambda r: (-r["perJudge"], r["year"], r["name"]))
    for i, r in enumerate(per_judge):
        r["rank"] = (
            per_judge[i - 1]["rank"]
            if i and r["perJudge"] == per_judge[i - 1]["perJudge"]
            else i + 1
        )
    per_judge_top = _top_with_ties(per_judge, 20, key=lambda r: r["perJudge"])

    # --- B17: 決勝進出者の年齢・結成年数・関西出身・吉本の年ごとの推移 ---
    # 年齢はメンバー1人ずつの決勝開催日時点の満年齢(10〜90歳の範囲外は自己申告の誤りとして外す)。
    # 吉本は B7 と同じく公式DBの「現在の」所属で判定する(当時と違う組がある。フロントで注記)
    dates = finals_dates or {}
    finalists_by_year = []
    for finals in finals_sorted:
        year = finals["year"]
        on = dates.get(year, (year, 12, 31))
        ages: list[int] = []
        formed_years: list[int] = []
        kansai = {"all": 0, "some": 0, "none": 0, "unknown": 0}
        yoshimoto = {"yes": 0, "no": 0, "unknown": 0}
        kansai_rows: dict[str, list[int]] = {k: [] for k in kansai}
        yoshimoto_rows: dict[str, list[int]] = {k: [] for k in yoshimoto}
        rows = finals.get("firstRound", [])
        for row in rows:
            rec = by_id.get(row.get("combiId")) or {}
            members = rec.get("members") or []
            for m in members:
                b = _parse_birth(m.get("birth"))
                if b is None:
                    continue
                age = _age_at(b, on)
                if 10 <= age <= 90:
                    ages.append(age)
            formed = rec.get("formed")
            if formed is not None and year >= formed:
                formed_years.append(year - formed)
            origins = [m.get("from") for m in members]
            if not origins or any(o is None for o in origins):
                k = "unknown"
            else:
                hits = sum(o in KANSAI_PREFECTURES for o in origins)
                k = "all" if hits == len(origins) else "some" if hits else "none"
            kansai[k] += 1
            kansai_rows[k].append(ridx[id(row)])
            agency_name = _agency_name(rec.get("belong"))
            if agency_name is None:
                k = "unknown"
            else:
                k = "yes" if agency_name.startswith("吉本興業") else "no"
            yoshimoto[k] += 1
            yoshimoto_rows[k].append(ridx[id(row)])
        finalists_by_year.append(
            {
                "year": year,
                "n": len(rows),
                "meanAge": round(statistics.fmean(ages), 1) if ages else None,
                "ageN": len(ages),
                "meanFormedYears": round(statistics.fmean(formed_years), 1) if formed_years else None,
                "formedN": len(formed_years),
                "kansai": kansai,
                "yoshimoto": yoshimoto,
                "kansaiRows": kansai_rows,
                "yoshimotoRows": yoshimoto_rows,
            }
        )

    # --- B18: 何度目の準決勝で初めて決勝に届いたか(決勝の得点表がある年だけ数える) ---
    # n = 初めて決勝に進んだ年までに準決勝に出た年の数(その年を含む。敗者復活から決勝へ進んだ組も
    # その年の準決勝に出ている)。attempts = まだ決勝経験の無い組の n 回目の準決勝の数、
    # count = そのうちその年に決勝へ進んだ数。進行中のシーズン(得点表がまだ無い年)は数えない
    held = {f["year"] for f in finals_sorted}
    semi_dist: dict[int, dict] = defaultdict(lambda: {"attempts": 0, "count": 0, "combis": []})
    semi_reached = 0
    for rec in records:
        n = 0
        for y, hist in sorted((int(k), v) for k, v in (rec.get("history") or {}).items()):
            if y not in held:
                continue
            res = hist.get("results") or {}
            if "semifinal" not in res:
                if "final" in res:
                    print(f"[build] finals_stats整合性警告: {y} {rec['name']}: 準決勝の記録が無いのに決勝に居る(B18から外す)")
                    break
                continue
            n += 1
            slot = semi_dist[n]
            slot["attempts"] += 1
            if "final" in res:
                slot["count"] += 1
                slot["combis"].append({"year": y, "name": rec["name"], "combiId": rec["id"]})
                semi_reached += 1
                break
    for slot in semi_dist.values():
        slot["combis"].sort(key=lambda c: (c["year"], c["name"]))
    print(
        f"[build] 何度目の準決勝で初決勝: {semi_reached}組 / "
        + " ".join(f"{n}回目:{semi_dist[n]['count']}/{semi_dist[n]['attempts']}" for n in sorted(semi_dist))
    )

    def _slots(counter: dict[int, dict]) -> list[dict]:
        return [{"order": o, **counter[o]} for o in sorted(counter)]

    # 画面の数字と、押すと出る名前の一覧の件数が合わなければ配信しない
    named: list[tuple[str, int, list]] = []
    for o, slot in first_order.items():
        named += [(f"B1 {o}番の出場", slot["appearances"], slot["rows"]),
                  (f"B1 {o}番の最終決戦", slot["finalists"], slot["finalRoundRows"])]
    for o, slot in final_order.items():
        named.append((f"B2 最終決戦{o}番", slot["appearances"], slot["rows"]))
    for side, b in (("敗者復活", revival_bucket), ("ストレート", straight_bucket)):
        named += [(f"B9 {side}の出場", b["appearances"], b["rows"]),
                  (f"B9 {side}の最終決戦", b["finalists"], b["finalRoundRows"]),
                  (f"B9 {side}の優勝", b["wins"], b["winRows"])]
    for y, c in formation["final"].items():
        named.append((f"B4 結成{y}年の決勝", c, formation_final_rows[y]))
    named.append(("B14 次の大会でも決勝", repeat["back"], repeat["rows"]))
    for fy in finalists_by_year:
        for key in ("kansai", "yoshimoto"):
            for k, n in fy[key].items():
                named.append((f"B17 {fy['year']} {key}.{k}", n, fy[f"{key}Rows"][k]))
    _check_named_counts("finals_stats", named, len(roster))
    for a in agency_rows:
        if a["combis"] != len(a["names"]) or a["value"] != sum(c["n"] for c in a["names"]):
            raise SystemExit(f"[build] finals_stats: B7 {a['agency']} の組数・回数と名前の一覧が合わない")
    for ln in name_length_rows:
        if ln["finalists"] != len(ln["finalCombis"]) or ln["champions"] != len(ln["championCombis"]):
            raise SystemExit(f"[build] finals_stats: B13 {ln['length']}文字の数と名前の一覧が合わない")

    return {
        "roster": roster,
        "firstRoundOrderStats": _slots(first_order),
        "finalOrderStats": _slots(final_order),
        "championFirstRoundRank": [
            {"rank": r, **champ_rank[r]} for r in sorted(champ_rank)
        ],
        "formationYears": {
            "champion": [
                {"years": y, **champion_formation[y]} for y in sorted(champion_formation)
            ],
            **{
                round_key: [
                    {
                        "years": y,
                        "count": c,
                        **({"rows": sorted(formation_final_rows[y])} if round_key == "final" else {}),
                    }
                    for y, c in sorted(formation[round_key].items())
                ]
                for round_key in ("final", "semifinal", "quarterfinal")
            },
            "unknownFormed": unknown_formed,
        },
        "deviationScores": deviations,
        "mostFinalRoundAppearances": most_final_rounds,
        "mostFinalAppearances": most_finals_all,
        "uncrownedKings": uncrowned,
        "championNthFinal": [{"n": n, **champ_nth[n]} for n in sorted(champ_nth)],
        "semifinalsBeforeFirstFinal": {
            "sinceYear": min(held) if held else None,
            "combis": semi_reached,
            "dist": [{"n": n, **semi_dist[n]} for n in sorted(semi_dist)],
        },
        "revivalStats": {
            "sinceYear": 2002,
            "winners": revival_winners,
            "revival": revival_bucket,
            "straight": straight_bucket,
        },
        "firstRoundMargins": margins,
        "nameLengthStats": name_length_rows,
        "agencyFinals": agency_rows,
        "agencyFinalsExcluded": agency_excluded,
        "finalStreaks": _top_with_ties(streak_rows, 15),
        "repeatFinalists": repeat,
        "lastYearFinalists": {
            "rows": last_rows,
            "finalists": total_finalists,
            "champions": total_champions,
            "unknownFormed": unknown_formed_finalists,
        },
        "perJudgeTop": per_judge_top,
        "finalistsByYear": finalists_by_year,
    }


def _parse_birth(s: str | None) -> tuple[int, int, int] | None:
    """和式の生年月日 "1970年12月04日" を (年, 月, 日) にパースする。不正は None。"""
    if not s:
        return None
    m = re.fullmatch(r"(\d{4})年(\d{1,2})月(\d{1,2})日", s.strip())
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return (y, mo, d)


def _age_at(birth: tuple[int, int, int], on: tuple[int, int, int]) -> int:
    """on 時点の満年齢(誕生日前なら1引く)。"""
    age = on[0] - birth[0]
    if (on[1], on[2]) < (birth[1], birth[2]):
        age -= 1
    return age


def _load_finals_dates() -> dict[int, tuple[int, int, int]]:
    """overrides/finals_dates.json(年→決勝開催日、出典=Wikipedia)を読む。

    検証: キー年と日付の年が一致し、月が11または12であること。不整合は警告してスキップ。
    """
    path = OVERRIDES_DIR / "finals_dates.json"
    if not path.exists():
        return {}
    out = {}
    problems = []
    for year_str, date_str in json.loads(path.read_text(encoding="utf-8")).items():
        if year_str.startswith("_"):  # _comment 等
            continue
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(date_str))
        if not m:
            problems.append(f"{year_str}: 日付形式が不正: {date_str}")
            continue
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y != int(year_str) or mo not in (11, 12) or not (1 <= d <= 31):
            problems.append(f"{year_str}: 開催日 {date_str} が年と不整合")
            continue
        out[int(year_str)] = (y, mo, d)
    for p in problems:
        print(f"[build] finals_dates整合性警告: {p}")
    return out


def _best_round_key(rec: dict) -> str | None:
    """history 全年での最高到達ラウンド(キー表記)。到達なしは None。

    判定は best_round() に一本化してある。以前はここに同じロジックの写しがあったが、
    索引(combi/index.json の5要素目)と人物統計で定義が食い違う余地があったため統合した。
    """
    best = best_round(rec)
    return MAIN_ROUNDS[best - 1] if best else None


def build_people_stats(
    records: list[dict],
    all_finals: list[dict],
    champ_overrides: dict[str, dict],
    finals_dates: dict[int, tuple[int, int, int]],
) -> dict:
    """人物・キャリア統計(data/people_stats.json)を集計する。

    年齢は公式コンビDBの生年月日(自己申告・和式表記)から。決勝・優勝時の年齢は
    overrides/finals_dates.json の開催日基準で誕生日込みの厳密な満年齢。
    10〜90歳のサニティ範囲外(冗談登録など)は除外し ageExcluded で件数を報告。
    最年少/最年長は人物単位で極値1件に集約(同一人物が複数年で並ばないように)。
    ageGap(コンビ内年齢差)は自己申告ノイズを避けるため準々決勝以上到達組のみ。
    records は merge_archive_history 後を渡すこと(2001〜2010の決勝も対象になる)。
    """
    by_id = {r["id"]: r for r in records}
    excluded_keys: set = set()
    AGE_MIN, AGE_MAX = 10, 90

    def sane(age: int, key) -> bool:
        if AGE_MIN <= age <= AGE_MAX:
            return True
        excluded_keys.add(key)
        return False

    def keep(store: dict, key, row: dict, smaller: bool):
        cur = store.get(key)
        if cur is None or (row["age"] < cur["age"] if smaller else row["age"] > cur["age"]):
            store[key] = row

    # --- 決勝進出時・優勝時の最年少/最年長(開催日基準の厳密な満年齢) ---
    fin_min: dict = {}
    fin_max: dict = {}
    ch_min: dict = {}
    ch_max: dict = {}
    for finals in sorted(all_finals, key=lambda f: f["year"]):
        year = finals["year"]
        on = finals_dates.get(year, (year, 12, 31))
        champ = next((r for r in finals.get("finalRound", []) if r.get("champion")), None)
        for row in finals.get("firstRound", []):
            rec = by_id.get(row.get("combiId"))
            is_champ = champ is not None and (
                (row.get("combiId") is not None and row.get("combiId") == champ.get("combiId"))
                or _norm_name(row["name"]) == _norm_name(champ["name"])
            )
            members = rec.get("members") if rec else None
            if not members and is_champ:
                # 2001〜2010の王者で公式DB未収録の組は champions_meta.json で補完
                members = (champ_overrides.get(str(year)) or {}).get("members")
            for m in members or []:
                b = _parse_birth(m.get("birth"))
                if b is None:
                    continue
                age = _age_at(b, on)
                key = (m.get("name"), m.get("birth"))
                if not sane(age, (key, year)):
                    continue
                age_row = {
                    "age": age,
                    "member": m.get("name"),
                    "combi": row["name"],
                    "combiId": row.get("combiId"),
                    "year": year,
                }
                keep(fin_min, key, age_row, True)
                keep(fin_max, key, age_row, False)
                if is_champ:
                    keep(ch_min, key, age_row, True)
                    keep(ch_max, key, age_row, False)

    def _tops(store: dict, smaller: bool) -> list[dict]:
        rows = sorted(
            store.values(),
            key=lambda r: (r["age"] if smaller else -r["age"], r["year"], r["member"] or ""),
        )
        return _top_with_ties(rows, 10, key=lambda r: r["age"])

    # --- コンビ内の年齢差(準々決勝以上到達組のみ) ---
    gaps = []
    for rec in records:
        best = _best_round_key(rec)
        if best not in ("quarterfinal", "semifinal", "final"):
            continue
        births = [(m, _parse_birth(m.get("birth"))) for m in rec.get("members", [])]
        births = [(m, b) for m, b in births if b is not None]
        if len(births) < 2:
            continue
        births.sort(key=lambda mb: mb[1])
        first_year = min(int(y) for y in rec["history"])
        if not all(
            AGE_MIN <= first_year - b[0] <= AGE_MAX for _, b in (births[0], births[-1])
        ):
            continue
        gaps.append(
            {
                "id": rec["id"],
                "name": rec["name"],
                # 年下メンバーが生まれた時点での年上メンバーの満年齢
                "gapYears": _age_at(births[0][1], births[-1][1]),
                "older": births[0][0].get("name"),
                "younger": births[-1][0].get("name"),
                "bestRound": best,
            }
        )
    gaps.sort(key=lambda g: (-g["gapYears"], g["name"]))
    gaps = _top_with_ties(gaps, 10, key=lambda g: g["gapYears"])

    def _reach_years(rec: dict, round_key: str) -> list[int]:
        return sorted(
            {int(y) for y, e in rec["history"].items() if round_key in e.get("results", {})}
        )

    # --- アマチュアの最高到達(準々決勝以上) ---
    amateurs = []
    for rec in records:
        if rec.get("belong") != "アマチュア":
            continue
        best = _best_round_key(rec)
        if best not in ("quarterfinal", "semifinal", "final"):
            continue
        amateurs.append(
            {
                "id": rec["id"],
                "name": rec["name"],
                "bestRound": best,
                "years": _reach_years(rec, best),
            }
        )
    amateurs.sort(
        key=lambda a: (-MAIN_ROUNDS.index(a["bestRound"]), a["years"][0], a["name"])
    )

    # --- 職業別の最高到達(メンバーの job 単位。コンビは各メンバーの職業すべてに計上) ---
    jobs: dict[str, dict] = {}
    for rec in records:
        rec_jobs = {m.get("job") for m in rec.get("members", []) if m.get("job")}
        if not rec_jobs:
            continue
        best = _best_round_key(rec)
        if best is None:
            continue
        bi = MAIN_ROUNDS.index(best)
        for job in rec_jobs:
            slot = jobs.setdefault(job, {"job": job, "bestRound": best, "combis": []})
            cur = MAIN_ROUNDS.index(slot["bestRound"])
            if bi > cur:
                slot["bestRound"] = best
                slot["combis"] = []
            if bi >= cur:
                slot["combis"].append(
                    {"id": rec["id"], "name": rec["name"], "year": _reach_years(rec, best)[0]}
                )
    jobs_rows = []
    for slot in jobs.values():
        slot["combis"].sort(key=lambda c: (c["year"], c["name"]))
        slot["count"] = len(slot["combis"])  # 画面は10組まで並べ、残りは押すと開く
        jobs_rows.append(slot)
    jobs_rows.sort(key=lambda s: (-MAIN_ROUNDS.index(s["bestRound"]), s["job"]))

    # --- トリオ(3人組)の最高成績(3回戦以上到達のみ、4人以上のユニットは対象外) ---
    trios = []
    for rec in records:
        if len(rec.get("members", [])) != 3:
            continue
        best = _best_round_key(rec)
        if best is None or MAIN_ROUNDS.index(best) < MAIN_ROUNDS.index("third"):
            continue
        trios.append(
            {
                "id": rec["id"],
                "name": rec["name"],
                "bestRound": best,
                "years": _reach_years(rec, best),
            }
        )
    trios.sort(key=lambda t: (-MAIN_ROUNDS.index(t["bestRound"]), t["years"][0], t["name"]))
    trios = _top_with_ties(trios, 30, key=lambda t: MAIN_ROUNDS.index(t["bestRound"]))

    return {
        "ageRecords": {
            "final": {"youngest": _tops(fin_min, True), "oldest": _tops(fin_max, False)},
            "champion": {"youngest": _tops(ch_min, True), "oldest": _tops(ch_max, False)},
        },
        "ageExcluded": len(excluded_keys),
        "ageGap": gaps,
        "amateur": amateurs,
        "jobs": jobs_rows,
        "trio": trios,
    }


def _load_judges_overrides() -> dict:
    """overrides/judges.json(審査員名の名寄せ・会場票列。出典=各年Wikipedia等)を読む。"""
    path = OVERRIDES_DIR / "judges.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _load_announced_judges() -> dict:
    """overrides/announced_judges.json(得点表が出る前に発表された決勝・敗者復活戦の審査員)を読む。
    {年(文字列): {final: [正規名…], playoff: [表記…], source: [...]}}。"""
    path = OVERRIDES_DIR / "announced_judges.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, dict] = {}
    for year, entry in raw.items():
        if year.startswith("_"):
            continue
        ok = True
        for rk in ("final", "playoff"):
            names = entry.get(rk) or []
            if len(set(names)) != len(names):
                print(f"[build] 発表済みの審査員 {year} {rk}: 同じ名前が2回あるので使わない")
                ok = False
        if ok:
            out[year] = entry
    return out


def attach_announced_judges(schedule_head: dict, announced: dict) -> None:
    """data/schedule.json の決勝・敗者復活戦の会場に、発表済みの審査員(judges)を足す。
    公式の会場JSONには審査員が無いので overrides から。schedule はその時のシーズン1年分なので、その年の分だけ。
    会場が1つの回戦だけに足す(決勝・敗者復活戦は毎年1会場。2つ以上ならどこの審査員か決められない)。"""
    entry = announced.get(str(schedule_head.get("year")))
    if not entry:
        return
    for rk in ("final", "playoff"):
        names = entry.get(rk) or []
        venues = (schedule_head.get("rounds") or {}).get(rk) or []
        if not names:
            continue
        if len(venues) != 1:
            print(f"[build] 発表済みの審査員 {schedule_head.get('year')} {rk}: 会場が{len(venues)}つあるので載せない")
            continue
        venues[0]["judges"] = list(names)


def _load_playoff_blocks() -> dict:
    """overrides/playoff_blocks.json(公式の会場JSONに group が入る前の敗者復活戦のブロック分け)を読む。
    {年(文字列): {ブロック名: [{id, name}…]}}(source は除く)。"""
    path = OVERRIDES_DIR / "playoff_blocks.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {
        year: {
            name: [{"id": int(m["id"]), "name": m.get("name")} for m in members]
            for name, members in entry.items()
            if name != "source"
        }
        for year, entry in raw.items()
        if not year.startswith("_") and isinstance(entry, dict)
    }


def attach_playoff_blocks(
    schedule_head: dict, round_files: dict, overrides: dict, year_files: dict[int, dict]
) -> None:
    """data/schedule.json の敗者復活戦の会場に、ブロック分け(blocks)を足す。
    公式の会場JSONの group から作れていれば(public_schedule が付ける)公式を使い、overrides と違えば警告だけする。
    公式に無ければ overrides から。会場が1つで、出場者がちょうど1つずつのブロックに入るときだけ載せる
    (合わなければ警告して載せない。年度ページは日付と地域だけのチップになる)。"""
    from .official_schedule import check_blocks, ordered_blocks

    year = schedule_head.get("year")
    entry = overrides.get(str(year))
    if not entry:
        return
    venues = (schedule_head.get("rounds") or {}).get("playoff") or []
    if len(venues) != 1:
        print(f"[build] 敗者復活戦のブロック {year}: 会場が{len(venues)}つあるので載せない")
        return
    venue = venues[0]
    entrants = (round_files.get("playoff") or {}).get(venue["id"]) or []
    names = {e["id"]: e["name"] for e in (year_files.get(year) or {}).get("entries", []) if e.get("id") is not None}
    for members in entry.values():
        for m in members:
            if m["name"] and m["id"] in names and names[m["id"]] != m["name"]:
                print(f"[build] 敗者復活戦のブロック {year}: {m['id']} は年度データでは「{names[m['id']]}」(overrides は「{m['name']}」)")
    blocks = {name: [m["id"] for m in members] for name, members in entry.items()}
    problem = check_blocks(blocks, entrants)
    if problem:
        print(f"[build] 敗者復活戦のブロック {year}(overrides): {problem}。載せない")
        return
    blocks = ordered_blocks(blocks, entrants)
    if "blocks" in venue:
        if venue["blocks"] != blocks:
            print(f"[build] 敗者復活戦のブロック {year}: 公式の group と overrides が違う。公式を使う")
        return
    venue["blocks"] = blocks
    print(f"[build] 敗者復活戦のブロック {year}: overrides から " + " / ".join(f"{k} {len(x)}組" for k, x in blocks.items()))


def upcoming_judges(announced: dict, judges_stats: dict, judges_ov: dict) -> dict | None:
    """得点表がまだ無い年の、発表済みの決勝の審査員(judges_stats.json の upcoming)。

    発表のある最も新しい年が、得点表の最後の年より後のときだけ返す(決勝が終わって得点表が入れば byYear に載るので消える)。
    nth = その年で何回目の決勝の審査か(得点表のある年の担当年数 + 1。通算記録の「担当」と同じ数え方)。
    judges.json の正規名に無い名前は、初めての審査員か書き間違いなので警告して1回目として扱う。
    samePrev = 前の大会と同じ顔ぶれか(並びは問わない)。"""
    finals_years = [y["year"] for y in judges_stats.get("byYear", [])]
    future = sorted(int(y) for y in announced if not finals_years or int(y) > max(finals_years))
    if not future:
        return None
    year = future[-1]
    entry = announced[str(year)]
    final = entry.get("final") or []
    if not final:
        return None
    known = set((judges_ov.get("names") or {}).values())
    count = {c["name"]: c["yearCount"] for c in judges_stats.get("career", [])}
    for name in final:
        if name not in known:
            print(f"[build] 発表済みの審査員 {year}: {name} は judges.json の正規名に無い(新しい審査員なら names に足す)")
    prev = judges_stats["byYear"][-1] if judges_stats.get("byYear") else None
    prev_set = {j["canonical"] for j in prev["judges"]} if prev else set()
    return {
        "year": year,
        "final": [{"name": n, "nth": count.get(n, 0) + 1} for n in final],
        "playoff": list(entry.get("playoff") or []),
        "prevYear": prev["year"] if prev else None,
        "samePrev": bool(prev) and set(final) == prev_set,
    }


def _pair_agreement(a: list, b: list) -> tuple[int, int] | None:
    """2人の採点の一致率の素(web/src/lib/agreement.ts の pairAgreement と同じ定義。変えるときは両方)。

    両方が点を持つ組から2組ずつ取り出し、上下の向きが同じ(両方同点も含む)=2・片方だけ同点=1・逆=0 を
    足した score2 と、組み合わせの数 pairs を返す(0.5 を整数で数えるため2倍)。一致率 = score2 / (2×pairs)。
    点の高さ・幅に左右されない(Kendall の順位相関を「上下の一致の割合」として読む形)。2組未満なら None。
    """
    idx = [i for i in range(min(len(a), len(b))) if a[i] is not None and b[i] is not None]
    score2 = pairs = 0
    for x, i in enumerate(idx):
        for j in idx[x + 1 :]:
            da = (a[i] > a[j]) - (a[i] < a[j])
            db = (b[i] > b[j]) - (b[i] < b[j])
            pairs += 1
            if da == db:
                score2 += 2
            elif da == 0 or db == 0:
                score2 += 1
    return (score2, pairs) if pairs else None


def _agreement_pct(score2: int, pairs: int) -> int:
    """一致率の整数%。JS の Math.round(score2*50/pairs) と同じ丸め(.5 は切り上げ)を整数だけで行う。"""
    return (score2 * 100 + pairs) // (2 * pairs)


def _competition_ranks(vals: list) -> list[int]:
    """大きいほど上位・同点は同順位(1,1,3)。決勝の得点表の (N) と同じ数え方。"""
    return [1 + sum(1 for w in vals if w > v) for v in vals]


def _trimmed_top(finals: dict) -> dict | None:
    """各組の最高点と最低点を1つずつ外した合計(フィギュアスケートの方式)で、最終決戦の組を選び直したら変わるか。

    合計点を作る全列を使う(2001年の会場票も含む。_leave_one_out と同じ)。全員の合計の上位N組が実際の
    finalRound と一致しない年・点の欠けがある年は None。選び直して N位と N+1位が同点なら tie(入れ替わりに
    数えない)。orderChanged = 実際の最終決戦の組(1本目の合計の順)の中で、外した合計だと上下が逆になる2組が
    ある(同点は逆に数えない)。
    """
    first = finals.get("firstRound", [])
    judges = finals.get("judges", [])
    n = len(finals.get("finalRound", []))
    if n == 0 or len(first) <= n or len(judges) < 3:
        return None
    if any(len(r.get("scores") or []) != len(judges) or any(v is None for v in r["scores"]) for r in first):
        return None
    full = [sum(r["scores"]) for r in first]
    advanced = _finalist_matcher(finals["finalRound"])
    actual = [i for i, r in enumerate(first) if advanced(r)]
    line_full = sorted(full, reverse=True)[n - 1]
    if {i for i, t in enumerate(full) if t >= line_full} != set(actual):
        return None
    trimmed = [sum(sorted(r["scores"])[1:-1]) for r in first]
    line = sorted(trimmed, reverse=True)[n - 1]
    above = {i for i, t in enumerate(trimmed) if t > line}
    at_line = {i for i, t in enumerate(trimmed) if t == line}
    tie = len(above) + len(at_line) > n
    chosen = above if tie else above | at_line
    actual_order = sorted(actual, key=lambda i: (-full[i], first[i].get("rank") or 99))
    order_changed = any(
        trimmed[a] < trimmed[b] for x, a in enumerate(actual_order) for b in actual_order[x + 1 :]
    )

    def rows(idx) -> list[dict]:
        return [_pick_combi(first[i]) for i in sorted(idx, key=lambda i: (-trimmed[i], i))]

    return {
        "year": finals["year"],
        "n": n,
        "tie": tie,
        "added": rows(chosen - set(actual)),
        "dropped": rows(set(actual) - (above | at_line)),
        "tied": rows(at_line) if tie else [],
        "orderChanged": order_changed,
        # 外した合計での上位(実際の最終決戦の組の並び替えを見るため)。同点の年は境目の組も含む
        "top": rows(above | at_line),
    }


# 通算で「好みが似ている2人」に載せる条件(同じ年に審査した回数)。1〜2年だと9〜10組の1回で決まる
PAIR_CAREER_MIN_YEARS = 3


def build_judges_stats(all_finals: list[dict], judges_ov: dict | None = None) -> dict:
    """審査員統計(data/judges_stats.json)を集計する。

    年またぎの通算(career)は overrides/judges.json の正規名で名寄せする。未収録の
    表記は警告して生表記のまま扱う(ビルドは止めない。新シーズンの新審査員検知を
    兼ねる)。2001年の会場票(大阪/札幌/福岡)は venues 指定で個人審査員の統計から
    除外する。辛口/甘口(diff)は「自分の点 − その組への個人審査員平均」の平均で、
    満点や採点の甘さが違う年をまたいでも比較できる相対値。行内の最高点/最低点は
    タイなら全員に計上。byYear の maxCombis/minCombis はその審査員自身がその年に
    最も高く/低く評価した組(同点は全件。combiId は名寄せできない年は None)で、
    maxCombis には1本目の順位 rank も付く。byYear の vote はその審査員が最終決戦で
    票を入れた組(voters が無い年は None)。最終決戦の投票集計(votes/champVotes)は voters がマージ
    されている年のみが分母(finalVotes の満場一致/票差は votes から全年分)。
    """
    ov = judges_ov if judges_ov is not None else _load_judges_overrides()
    names_map = ov.get("names", {})
    by_year_map = ov.get("byYear", {})
    venues = ov.get("venues", {})
    problems: list[str] = []
    unresolved: set[str] = set()

    def canonical(year: int, raw: str) -> str:
        hit = by_year_map.get(f"{year}:{raw}")
        if hit is None:
            hit = names_map.get(raw) or names_map.get(_norm_name(raw))
        if hit is not None:
            return hit
        if raw not in unresolved:
            unresolved.add(raw)
            problems.append(f"{year}: 審査員名寄せ未収録: {raw} (生表記のまま集計)")
        return raw

    finals_sorted = sorted(all_finals, key=lambda f: f["year"])
    # 押すと出る名前の一覧(最高点・最低点を付けた組など)は finals_stats と同じ名簿の添字で持つ
    roster, ridx = _finals_roster(finals_sorted)

    def first_row_index(finals: dict, fr: dict) -> int:
        """最終決戦の行 → 同じ組の1本目の行の添字(見つからなければ名簿に足す)"""
        match = _finalist_matcher([fr])
        hit = next((r for r in finals.get("firstRound", []) if match(r)), None)
        if hit is not None:
            return ridx[id(hit)]
        roster.append({"year": finals["year"], "name": fr["name"], "combiId": fr.get("combiId")})
        return len(roster) - 1

    career: dict[str, dict] = defaultdict(
        lambda: {
            "years": set(),
            "scored": 0,
            "diff_sum": 0.0,
            "topCount": 0,
            "lowCount": 0,
            "votes": 0,
            "champVotes": 0,
            "topRows": [],
            "lowRows": [],
            "champVoteRows": [],
            # 残りの審査員の合計との一致(②)。年をまたいで score2 と pairs を足す
            "consScore2": 0,
            "consPairs": 0,
        }
    )
    by_year_rows = []
    final_votes_rows = []
    standardized_rows = []
    single_scores: list[dict] = []  # 個人審査員の1点ずつ(会場票は含まない)
    loo_rows: list[dict] = []
    loo_skipped: list[int] = []
    split_rows: list[dict] = []
    first_perf: dict[str, list[float]] = defaultdict(list)
    first_perf_rows: dict[str, list[int]] = defaultdict(list)
    # 審査員どうしの一致率(①③⑤⑦⑧)。定義は _pair_agreement(= web/src/lib/agreement.ts)
    pair_career: dict[tuple[str, str], dict] = defaultdict(lambda: {"score2": 0, "pairs": 0, "years": []})
    agreement_years: list[dict] = []
    adjacent: dict[int, list[dict]] = defaultdict(list)
    adjacent_tied_totals = 0
    trimmed_rows: list[dict] = []
    trimmed_skipped: list[int] = []

    for finals in finals_sorted:
        year = finals["year"]
        venue_set = set(venues.get(str(year), []))
        cols = [
            (i, raw, canonical(year, raw))
            for i, raw in enumerate(finals.get("judges", []))
            if raw not in venue_set
        ]
        per_col: dict[int, dict] = {
            i: {"scores": [], "combis": [], "ranks": [], "diffs": [], "top": 0, "low": 0, "topRows": [], "lowRows": []}
            for i, _, _ in cols
        }
        for row in finals.get("firstRound", []):
            scores = row.get("scores") or []
            vals = [
                (i, scores[i]) for i, _, _ in cols if i < len(scores) and scores[i] is not None
            ]
            if len(vals) < 2:
                continue
            row_mean = statistics.fmean(v for _, v in vals)
            mx = max(v for _, v in vals)
            mn = min(v for _, v in vals)
            combi = {"name": row["name"], "combiId": row.get("combiId")}
            for i, v in vals:
                pc = per_col[i]
                pc["scores"].append(v)
                pc["combis"].append(combi)
                pc["ranks"].append(row.get("rank"))
                pc["diffs"].append(v - row_mean)
                pc["top"] += v == mx
                pc["low"] += v == mn
                if v == mx:
                    pc["topRows"].append(ridx[id(row)])
                if v == mn:
                    pc["lowRows"].append(ridx[id(row)])
        year_judges = []
        all_scores = [v for pc in per_col.values() for v in pc["scores"]]
        final_round = finals.get("finalRound", [])
        # 最終決戦でその審査員が票を入れた組(voters は judges 配列と同じ生表記)。
        # voters が全行にマージされた年だけ。マージされていない年は全員 None
        voters_merged = bool(final_round) and all("voters" in r for r in final_round)
        vote_of = (
            {v: _pick_combi(r) for r in final_round for v in r["voters"]} if voters_merged else {}
        )
        for i, raw, canon in cols:
            pc = per_col[i]
            if not pc["scores"]:
                continue
            mx_val, mn_val = max(pc["scores"]), min(pc["scores"])
            year_judges.append(
                {
                    "name": raw,
                    "canonical": canon,
                    "mean": round(statistics.fmean(pc["scores"]), 1),
                    "diff": round(statistics.fmean(pc["diffs"]), 1),
                    "top": pc["top"],
                    "low": pc["low"],
                    # 行内の最高点・最低点を付けた組(roster の添字)
                    "topRows": pc["topRows"],
                    "lowRows": pc["lowRows"],
                    "max": mx_val,
                    "min": mn_val,
                    # 残りの審査員の合計との一致率(②)と、合計点のばらつきへの寄与(⑥)。下の一致率の節で入れる
                    "consensus": None,
                    "influence": None,
                    # その審査員がその年に最も高く/低く評価した組(同点は全件、出番順)。
                    # 最高点の組には1本目の順位も付ける(みんなも1位にした組か、その人だけが推した組かが分かる)
                    "maxCombis": [
                        {**c, "rank": r}
                        for v, c, r in zip(pc["scores"], pc["combis"], pc["ranks"])
                        if v == mx_val
                    ],
                    "minCombis": [c for v, c in zip(pc["scores"], pc["combis"]) if v == mn_val],
                    "vote": vote_of.get(raw),
                }
            )
            c = career[canon]
            c["years"].add(year)
            c["scored"] += len(pc["scores"])
            c["diff_sum"] += sum(pc["diffs"])
            c["topCount"] += pc["top"]
            c["lowCount"] += pc["low"]
            c["topRows"] += pc["topRows"]
            c["lowRows"] += pc["lowRows"]
            for v, combi in zip(pc["scores"], pc["combis"]):
                single_scores.append(
                    {"year": year, "judge": canon, "score": v, **combi}
                )
        std = _standardized_top(finals)
        if std is not None:
            standardized_rows.append(std)
        loo = _leave_one_out(finals, venue_set, canonical, problems)
        if loo is None:
            loo_skipped.append(year)
        else:
            loo_rows.append(loo)
        first_rows = finals.get("firstRound", [])
        # 欠けの無い個人審査員の列(会場票は除く)。E・トップバッターで使う
        full_cols = [
            (i, canon)
            for i, _, canon in cols
            if all(i < len(r.get("scores") or []) and r["scores"][i] is not None for r in first_rows)
        ] if len(first_rows) >= 2 else []
        col_stats = {}
        for i, _ in full_cols:
            vals = [r["scores"][i] for r in first_rows]
            col_stats[i] = (statistics.fmean(vals), statistics.pstdev(vals))
        # --- 一致率(①②③⑤⑥⑦)。欠けの無い個人審査員の列だけで数える(会場票は除く) ---
        col_vals = {i: [r["scores"][i] for r in first_rows] for i, _ in full_cols}
        raw_of = {i: raw for i, raw, _ in cols}
        jpos = {j["name"]: k for k, j in enumerate(year_judges)}
        year_pairs: list[tuple[int, int, int, int]] = []  # (score2, pairs, 列a, 列b)
        for x, (i, ca) in enumerate(full_cols):
            for j, cb in full_cols[x + 1 :]:
                ag = _pair_agreement(col_vals[i], col_vals[j])
                if ag is None:
                    continue
                year_pairs.append((ag[0], ag[1], i, j))
                pc_ = pair_career[tuple(sorted((ca, cb)))]
                pc_["score2"] += ag[0]
                pc_["pairs"] += ag[1]
                pc_["years"].append(year)
        # ② 残りの審査員の合計(多数派)との一致
        for i, canon in full_cols:
            rest = [sum(col_vals[k][r] for k, _ in full_cols if k != i) for r in range(len(first_rows))]
            ag = _pair_agreement(col_vals[i], rest) if len(full_cols) >= 2 else None
            if ag is not None:
                year_judges[jpos[raw_of[i]]]["consensus"] = _agreement_pct(*ag)
                career[canon]["consScore2"] += ag[0]
                career[canon]["consPairs"] += ag[1]
        # ⑥ 合計点の分散への寄与 = cov(その列, 合計) ÷ var(合計)。全列を足すと100%(2001年は会場票の分が残る)
        all_full = bool(first_rows) and all(
            len(r.get("scores") or []) == len(finals.get("judges", [])) and None not in r["scores"]
            for r in first_rows
        )
        venue_influence = None
        if all_full and len(first_rows) >= 2:
            tot = [sum(r["scores"]) for r in first_rows]
            mt = statistics.fmean(tot)
            vt = statistics.pvariance(tot)
            if vt > 0:
                def share(vals: list) -> float:
                    mv = statistics.fmean(vals)
                    return sum((v - mv) * (t - mt) for v, t in zip(vals, tot)) / len(vals) / vt * 100

                for i, _ in full_cols:
                    year_judges[jpos[raw_of[i]]]["influence"] = round(share(col_vals[i]), 1)
                venue_cols = [k for k, raw in enumerate(finals.get("judges", [])) if raw in venue_set]
                if venue_cols:
                    venue_influence = round(
                        sum(share([r["scores"][k] for r in first_rows]) for k in venue_cols), 1
                    )
        # ①⑤ その年の審査員どうしの一致(平均・最も似た2人・似ていない2人)と、各審査員の1位の組
        if year_pairs:
            s2 = sum(p[0] for p in year_pairs)
            pp = sum(p[1] for p in year_pairs)
            fr = [Fraction(p[0], p[1]) for p in year_pairs]

            def pair_list(target: Fraction) -> list[list[int]]:
                return [
                    [jpos[raw_of[p[2]]], jpos[raw_of[p[3]]]] for p, f in zip(year_pairs, fr) if f == target
                ]

            hi_f, lo_f = max(fr), min(fr)
            picks: dict[int, list[int]] = defaultdict(list)
            for i, _ in full_cols:
                mx = max(col_vals[i])
                for r_i, v in enumerate(col_vals[i]):
                    if v == mx:
                        picks[r_i].append(jpos[raw_of[i]])
            agreement_years.append(
                {
                    "year": year,
                    "judges": len(full_cols),
                    "mean": _agreement_pct(s2, pp),
                    # 最も似た2人・似ていない2人(同率はすべて。その年の judges の添字の組)
                    "most": {"pct": _agreement_pct(hi_f.numerator, hi_f.denominator), "pairs": pair_list(hi_f)},
                    "least": {"pct": _agreement_pct(lo_f.numerator, lo_f.denominator), "pairs": pair_list(lo_f)},
                    # 各審査員が1位(自己最高点)にした組と、そうした審査員(その年の judges の添字)。人数の多い順
                    "topPicks": [
                        {"row": ridx[id(first_rows[r_i])], "judges": js_}
                        for r_i, js_ in sorted(
                            picks.items(),
                            key=lambda kv: (-len(kv[1]), -(first_rows[kv[0]].get("total") or 0), kv[0]),
                        )
                    ],
                }
            )
        # ⑦ 1本目の合計で隣り合う2組を、逆の順にした審査員(同点にした審査員は半分に数える)
        if len(full_cols) >= 2:

            def tot_of(k: int) -> int:
                r = first_rows[k]
                return r.get("total") or sum(v for v in (r.get("scores") or []) if v is not None)

            order_idx = sorted(range(len(first_rows)), key=lambda k: (-tot_of(k), first_rows[k].get("rank") or 99))
            for pos in range(len(order_idx) - 1):
                u, lo_ = order_idx[pos], order_idx[pos + 1]
                if tot_of(u) == tot_of(lo_):
                    adjacent_tied_totals += 1
                    continue
                adjacent[pos + 1].append(
                    {
                        "year": year,
                        "upper": ridx[id(first_rows[u])],
                        "lower": ridx[id(first_rows[lo_])],
                        "judges": len(full_cols),
                        "reversed": [jpos[raw_of[i]] for i, _ in full_cols if col_vals[i][u] < col_vals[i][lo_]],
                        "tied": [jpos[raw_of[i]] for i, _ in full_cols if col_vals[i][u] == col_vals[i][lo_]],
                    }
                )
        # ⑧ 最高点と最低点を外したら
        tr = _trimmed_top(finals)
        if tr is None:
            trimmed_skipped.append(year)
        else:
            trimmed_rows.append(tr)
        # --- E: 評価が割れたネタ。列ごとに平均0・幅1にそろえ、組ごとに審査員の間のばらつきを測る ---
        z_cols = [(i, canon) for i, canon in full_cols if col_stats[i][1] > 0]
        # ④ 各審査員の列の中での順位(同点は同順位)。組ごとに審査員の間でいちばん良い/悪い順位を出す
        col_ranks = {i: _competition_ranks(col_vals[i]) for i, _ in z_cols}
        if len(z_cols) >= 3:
            for r_i, r in enumerate(first_rows):
                zs = [(r["scores"][i] - col_stats[i][0]) / col_stats[i][1] for i, _ in z_cols]
                raw = [(r["scores"][i], canon) for i, canon in z_cols]
                hi = max(v for v, _ in raw)
                lo = min(v for v, _ in raw)
                split_rows.append(
                    {
                        "year": year,
                        **_pick_combi(r),
                        "rank": r.get("rank"),
                        "spread": round(statistics.pstdev(zs), 2),
                        "maxScore": hi,
                        "maxJudges": [c for v, c in raw if v == hi],
                        "minScore": lo,
                        "minJudges": [c for v, c in raw if v == lo],
                        "rankBest": min(col_ranks[i][r_i] for i, _ in z_cols),
                        "rankWorst": max(col_ranks[i][r_i] for i, _ in z_cols),
                        "rows": len(first_rows),
                    }
                )
        # --- トップバッター(出番1番)への点 − その審査員のその年の平均点 ---
        opener = next((r for r in first_rows if r.get("order") == 1), None)
        if opener is not None:
            for i, canon in full_cols:
                first_perf[canon].append(opener["scores"][i] - col_stats[i][0])
                first_perf_rows[canon].append(ridx[id(opener)])
        if voters_merged:
            # 票を入れた人が全員、採点の列のある審査員として拾えているか(落ちると「—」で黙って出る)
            got = {j["name"] for j in year_judges if j["vote"] is not None}
            lost = [v for v in vote_of if v not in got]
            if lost:
                problems.append(f"{year}: 最終決戦の票の行き先を審査員の行に付けられない: {lost}")
        if year_judges:
            by_year_rows.append(
                {
                    "year": year,
                    "judgeMean": round(statistics.fmean(all_scores), 1),
                    "judges": year_judges,
                    # ③ 審査員どうしの一致率 [judges の添字a, 添字b, 整数%]
                    "pairs": [
                        [jpos[raw_of[a]], jpos[raw_of[b]], _agreement_pct(s2_, p_)]
                        for s2_, p_, a, b in year_pairs
                    ],
                    # ⑥ 会場票の列の寄与の合計(2001年だけ。個人審査員の influence と足すと100%)
                    **({"venueInfluence": venue_influence} if venue_influence is not None else {}),
                }
            )
        champ = next((r for r in final_round if r.get("champion")), None)
        voted = sorted((r for r in final_round if r.get("votes") is not None), key=lambda r: -r["votes"])
        votes_list = [r["votes"] for r in voted]
        if champ is not None and votes_list:
            final_votes_rows.append(
                {
                    "year": year,
                    "champion": champ["name"],
                    "championCombiId": champ.get("combiId"),
                    "votes": votes_list,
                    # votes と同じ並びの組(優勝以外の組も名前で出すため)
                    "names": [_pick_combi(r) for r in voted],
                    "unanimous": votes_list[0] == sum(votes_list),
                    "margin": votes_list[0] - (votes_list[1] if len(votes_list) > 1 else 0),
                }
            )
        if final_round and all("voters" in r for r in final_round):
            for r in final_round:
                for v in r["voters"]:
                    c = career[canonical(year, v)]
                    c["votes"] += 1
                    c["champVotes"] += bool(r.get("champion"))
                    if r.get("champion"):
                        c["champVoteRows"].append(first_row_index(finals, r))

    career_rows = []
    for name, c in sorted(career.items()):
        career_rows.append(
            {
                "name": name,
                "years": sorted(c["years"]),
                "yearCount": len(c["years"]),
                "scored": c["scored"],
                "avgDiff": round(c["diff_sum"] / c["scored"], 2) if c["scored"] else None,
                "topCount": c["topCount"],
                "lowCount": c["lowCount"],
                "votes": c["votes"],
                "champVotes": c["champVotes"],
                "topRows": c["topRows"],
                "lowRows": c["lowRows"],
                "champVoteRows": c["champVoteRows"],
                # ② 通算の、残りの審査員の合計との一致率(各年の score2・pairs を足して割る)
                "consensus": _agreement_pct(c["consScore2"], c["consPairs"]) if c["consPairs"] else None,
            }
        )
    career_rows.sort(key=lambda r: (-r["yearCount"], r["name"]))

    for p in problems:
        print(f"[build] judges整合性警告: {p}")

    highest = sorted(single_scores, key=lambda s: (-s["score"], s["year"], s["judge"]))
    lowest = sorted(single_scores, key=lambda s: (s["score"], s["year"], s["judge"]))
    split_hi = sorted(split_rows, key=lambda r: (-r["spread"], r["year"], r["name"]))
    split_lo = sorted(split_rows, key=lambda r: (r["spread"], r["year"], r["name"]))
    # 全員を載せる(回数の少ない人は1組の出来で決まるので、フロントは5回以上とそれ以外で表を分ける)。
    # 並びは回数の多い順 → 平均との差の順
    first_perf_table = sorted(
        (
            {
                "name": name,
                "n": len(diffs),
                "meanDiff": round(statistics.fmean(diffs), 1),
                "rows": first_perf_rows[name],
            }
            for name, diffs in first_perf.items()
        ),
        key=lambda r: (-r["n"], r["meanDiff"], r["name"]),
    )
    # 画面の数字と、押すと出る名前の一覧の件数が合わなければ配信しない
    named: list[tuple[str, int, list]] = []
    for c in career_rows:
        named += [(f"通算 {c['name']} 最高点", c["topCount"], c["topRows"]),
                  (f"通算 {c['name']} 最低点", c["lowCount"], c["lowRows"]),
                  (f"通算 {c['name']} 優勝者への票", c["champVotes"], c["champVoteRows"])]
    for y in by_year_rows:
        for j in y["judges"]:
            named += [(f"{y['year']} {j['name']} 最高点", j["top"], j["topRows"]),
                      (f"{y['year']} {j['name']} 最低点", j["low"], j["lowRows"])]
    named += [(f"トップバッター {r['name']}", r["n"], r["rows"]) for r in first_perf_table]
    # ⑦ 隣り合う順位ごと。逆にした審査員の割合(同点は半分)は延べの審査員で数える
    adjacent_rows = []
    for pos in sorted(adjacent):
        rows_ = adjacent[pos]
        rev2 = sum(2 * len(r["reversed"]) + len(r["tied"]) for r in rows_)
        total_j = sum(r["judges"] for r in rows_)
        adjacent_rows.append(
            {"pos": pos, "n": len(rows_), "judges": total_j, "pct": _agreement_pct(rev2, total_j), "rows": rows_}
        )
        named.append((f"隣り合う {pos}位と{pos + 1}位", len(rows_), [r["upper"] for r in rows_]))
    _check_named_counts("judges_stats", named, len(roster))
    # ③ 通算: 3年以上同じ年に審査した2人。並びは一致率(厳密な値)の順、境目の同点は表示する整数%で決める
    pair_rows = sorted(
        (
            {
                "a": a,
                "b": b,
                "years": v["years"],
                "pct": _agreement_pct(v["score2"], v["pairs"]),
                "_f": Fraction(v["score2"], v["pairs"]),
            }
            for (a, b), v in pair_career.items()
            if len(v["years"]) >= PAIR_CAREER_MIN_YEARS
        ),
        key=lambda r: (-r["_f"], r["a"], r["b"]),
    )
    pair_hi = _top_with_ties(pair_rows, 5, key=lambda r: r["pct"])
    pair_lo = _top_with_ties(pair_rows[::-1], 5, key=lambda r: r["pct"])
    for r in pair_rows:
        del r["_f"]
    print(
        "[build] 審査員どうしの一致率: "
        + " / ".join(f"{y['year']} {y['mean']}%" for y in agreement_years)
        + f" / 隣り合う順位: " + " ".join(f"{a['pos']}-{a['pos'] + 1}:{a['pct']}%" for a in adjacent_rows)
        + f"(合計点が同点で数えない {adjacent_tied_totals}組)"
    )
    trim_flip = [r["year"] for r in trimmed_rows if r["added"] or r["dropped"]]
    print(
        f"[build] 最高点と最低点を外す: {len(trimmed_rows)}大会 / 顔ぶれが変わる {trim_flip} "
        f"/ 境目が同点 {[r['year'] for r in trimmed_rows if r['tie']]} "
        f"/ 並びが変わる {[r['year'] for r in trimmed_rows if r['orderChanged']]} / 外した年 {trimmed_skipped}"
    )
    flip_years = [r["year"] for r in loo_rows if any(not c["tie"] for c in r["changes"])]
    tie_cols = sum(1 for r in loo_rows for c in r["changes"] if c["tie"])
    print(
        f"[build] 審査員を1人外す: {len(loo_rows)}大会 / 顔ぶれが変わる {len(flip_years)}大会 {flip_years} "
        f"/ 同点 {tie_cols}列 / 外した年 {loo_skipped}"
    )
    return {
        "roster": roster,
        "career": career_rows,
        "byYear": by_year_rows,
        "finalVotes": final_votes_rows,
        "venueColumns": venues,
        "standardized": standardized_rows,
        "leaveOneOut": {"skipped": loo_skipped, "rows": loo_rows},
        "splitScores": {
            # 比べる目安: 全組の割れ具合の平均と組数
            "mean": round(statistics.fmean(r["spread"] for r in split_rows), 2) if split_rows else None,
            "count": len(split_rows),
            "highest": _top_with_ties(split_hi, 10, key=lambda r: r["spread"]),
            "lowest": _top_with_ties(split_lo, 5, key=lambda r: r["spread"]),
        },
        "firstPerformer": first_perf_table,
        "agreement": {
            "years": agreement_years,
            "adjacent": adjacent_rows,
            "tiedTotals": adjacent_tied_totals,
        },
        "pairCareer": {
            "minYears": PAIR_CAREER_MIN_YEARS,
            "count": len(pair_rows),
            "highest": pair_hi,
            "lowest": pair_lo,
        },
        "trimmed": {"skipped": trimmed_skipped, "rows": trimmed_rows},
        # 5件+境界の同点。10件にすると98点の組が20件並んで読めなくなる
        "scoreExtremes": {
            "highest": _top_with_ties(highest, 5, key=lambda s: s["score"]),
            "lowest": _top_with_ties(lowest, 5, key=lambda s: s["score"]),
        },
    }


def _finalist_matcher(final_round: list[dict]):
    """1本目の行が最終決戦へ進んだ組か(combiId 優先、無ければ NFKC 名で照合)。"""
    ids = {r["combiId"] for r in final_round if r.get("combiId") is not None}
    names = {_norm_name(r["name"]) for r in final_round}
    return lambda row: row.get("combiId") in ids or _norm_name(row["name"]) in names


def _pick_combi(row: dict) -> dict:
    return {"name": row["name"], "combiId": row.get("combiId")}


def _leave_one_out(finals: dict, venue_set: set[str], canonical, problems: list[str]) -> dict | None:
    """審査員(列)を1人ずつ外し、残りの列の合計で上位N組を選び直したら最終決戦の顔ぶれは変わるか。

    「その人がいなかったら」ではない(代わりの人がいれば別の点を付けたはず)。境目がどれだけ僅差だったかを
    示すもの。2001年の会場票も合計に入っていたので外す対象に含める(venue=True、名寄せはしない)。
    選び直してN位とN+1位が同点になる列は tie(どちらが残るか決まらない。実際の大会の同点の決め方は入れない)。
    全列の合計の上位N組が実際の finalRound と一致しない年・境目が同点の年・点の欠けがある年は None
    (problems に理由を足す。呼び出し側が skipped に入れる)。
    """
    year = finals["year"]
    first = finals.get("firstRound", [])
    judges = finals.get("judges", [])
    n = len(finals.get("finalRound", []))
    if n == 0 or len(first) <= n:
        problems.append(f"{year}: 最終決戦の組数が不正(1人外す計算から外す)")
        return None
    if any(
        len(r.get("scores") or []) != len(judges) or any(v is None for v in r["scores"]) for r in first
    ):
        problems.append(f"{year}: 得点の列が審査員の数と合わない・欠けがある(1人外す計算から外す)")
        return None

    def cut(excluded: int | None):
        totals = [sum(v for j, v in enumerate(r["scores"]) if j != excluded) for r in first]
        line_total = sorted(totals, reverse=True)[n - 1]
        above = {i for i, t in enumerate(totals) if t > line_total}
        line = {i for i, t in enumerate(totals) if t == line_total}
        return totals, line_total, above, line

    totals, line_total, above, line = cut(None)
    advanced = _finalist_matcher(finals["finalRound"])
    actual = {i for i, r in enumerate(first) if advanced(r)}
    if len(above) + len(line) > n or above | line != actual:
        problems.append(f"{year}: 全員の合計の上位{n}組が実際の最終決戦と一致しない(1人外す計算から外す)")
        return None
    baseline = above | line
    below = [t for t in totals if t < line_total]
    changes = []
    for j, raw in enumerate(judges):
        t_j, _, ab, ln = cut(j)
        tie = len(ab) + len(ln) > n
        added = (ab if tie else ab | ln) - baseline
        dropped = baseline - (ab | ln)
        if not (added or dropped or tie):
            continue
        venue = raw in venue_set

        def rows(idx: set[int]) -> list[dict]:
            return [_pick_combi(first[i]) for i in sorted(idx, key=lambda i: (-t_j[i], i))]

        changes.append(
            {
                "judge": raw,
                "canonical": raw if venue else canonical(year, raw),
                "venue": venue,
                "added": rows(added),
                "dropped": rows(dropped),
                "tie": tie,
                "tied": rows(ln) if tie else [],
            }
        )
    return {
        "year": year,
        "n": n,
        "cutMargin": line_total - max(below) if below else None,
        "changes": changes,
    }


def _standardized_top(finals: dict) -> dict | None:
    """審査員ごとに点数を標準化して足したら、最終決戦に進む組(上位N組)は変わったか。

    標準化 = 列ごとに (点 − その列の平均) ÷ その列の母標準偏差。幅の広い審査員ほど単純合計の
    順位を動かす力が大きいので、全員の幅をそろえた場合と比べる。合計点を作る全列を使う
    (2001年の会場票も合計に入っていたので含める)。欠けた点がある列・標準偏差0の列は外す。
    比べる相手は実際に finalRound へ進んだ組(同点の扱いを含めた本物の結果)を1本目の順位順に並べたもの。
    """
    first = finals.get("firstRound", [])
    final_round = finals.get("finalRound", [])
    n = len(final_round)
    if len(first) < 2 or n == 0:
        return None
    z = [0.0] * len(first)
    used = 0
    for col in range(len(finals.get("judges", []))):
        vals = [
            (r.get("scores") or [])[col] if col < len(r.get("scores") or []) else None
            for r in first
        ]
        if any(v is None for v in vals):
            continue
        mean = statistics.fmean(vals)
        sd = statistics.pstdev(vals)
        if sd == 0:
            continue
        used += 1
        for i, v in enumerate(vals):
            z[i] += (v - mean) / sd
    if used == 0:
        return None

    advanced = _finalist_matcher(final_round)
    pick = _pick_combi

    # 並びは1本目の合計点順(同点だけ rank=公式の決着で決める)。比べるのは「合計点で決まった順」なので
    # 合計点を先に使う(rank は build() で1本目の順位にそろえてあるが、この関数単体でも正しく動くように)
    big = len(first) + 1

    def first_round_order(r: dict) -> tuple:
        return (-(r.get("total") or 0), r.get("rank") or big)

    actual = sorted((r for r in first if advanced(r)), key=first_round_order)
    by_z = sorted(range(len(first)), key=lambda i: (-z[i], first_round_order(first[i])))
    std = [first[i] for i in by_z[:n]]
    actual_names = [r["name"] for r in actual]
    std_names = [r["name"] for r in std]
    return {
        "year": finals["year"],
        "n": n,
        "actual": [pick(r) for r in actual],
        "standardized": [pick(r) for r in std],
        "setChanged": set(actual_names) != set(std_names),
        "orderChanged": actual_names != std_names,
    }


def _make_linker(records: list[dict]):
    """コンビ名 → ID の紐付け。一意に決まる場合のみ返す(誤リンクより未リンクを優先)。"""
    by_name: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        by_name[rec["name"]].append(rec)

    overrides_path = OVERRIDES_DIR / "name_links.json"
    overrides: dict[str, int | None] = {}
    if overrides_path.exists():
        overrides = json.loads(overrides_path.read_text(encoding="utf-8"))

    def link(name: str, year: int | None = None) -> int | None:
        nm = _norm_name(name)
        # 手動リンク(name_links.json)は生名・正規化名の両方で照合(全半角/改名の吸収)
        for key in (f"{year}:{name}", name, f"{year}:{nm}", nm):
            if key in overrides:
                return overrides[key]
        cands = by_name.get(name, [])
        if year is not None:
            cands = [r for r in cands if not r.get("formed") or r["formed"] <= year]
        return cands[0]["id"] if len(cands) == 1 else None

    return link


def build():
    records = _load_combi_records()
    print(f"[build] コンビ {len(records)}件")
    # 放送の夜〜公式DBの更新までの間だけ、決勝・敗者復活戦の結果を先に埋める(公式の結果があれば公式を使う)
    apply_season_results(records, _load_season_results())

    # 2001〜2010の著名コンビ(公式DB未収録)を合成レコードとして投入。
    # _make_linker より前に追加することで、アーカイブ参加が名前で紐付き、
    # merge_archive_history で history が満たされ、シャード/索引に詳細ページが生成される。
    legacy_records = _load_legacy_combis()
    records.extend(legacy_records)
    legacy_by_norm = {_norm_name(r["name"]): r for r in legacy_records}
    for r in legacy_records:
        for alias in r.get("aliases", []):
            legacy_by_norm.setdefault(_norm_name(alias), r)
    if legacy_records:
        print(f"[build] 合成コンビ(2001〜2010) {len(legacy_records)}件を投入")

    year_files = build_years(records)
    link = _make_linker(records)

    # 旧アーカイブ年度(work/archive_years.json)をマージし、名前でコンビIDを紐付け
    archive_path = WORK_DIR / "archive_years.json"
    if archive_path.exists():
        photo_by_id = {r["id"]: r["photo"] for r in records if r.get("photo")}
        formed_by_id = {r["id"]: r["formed"] for r in records if r.get("formed") is not None}
        archive_years = json.loads(archive_path.read_text(encoding="utf-8"))
        for year_str, yf in archive_years.items():
            linked = 0
            for e in yf["entries"]:
                e["id"] = link(e["name"], int(year_str))
                # 名前が全半角違いで link() が外した場合、合成コンビには正規化名で紐付ける
                # (結成年より前の年=同名別コンビ/アーカイブのノイズは弾く)
                if e["id"] is None:
                    lr = legacy_by_norm.get(_norm_name(e["name"]))
                    if lr is not None and (not lr.get("formed") or lr["formed"] <= int(year_str)):
                        e["id"] = lr["id"]
                linked += e["id"] is not None
                if e["id"] in photo_by_id:
                    e["photo"] = photo_by_id[e["id"]]
                if e["id"] in formed_by_id:
                    e["formed"] = formed_by_id[e["id"]]
            year_files[int(year_str)] = yf
            print(f"[build] {year_str}: アーカイブ {len(yf['entries'])}組 (ID紐付け {linked}組)")

    # ワイルドカードの勝者(公式DB由来の年だけ。2015年以降)。人数の検証で準決勝の+1を許すので先に付ける
    db_years = {y: yf for y, yf in year_files.items() if yf["source"] == "official-db"}
    wildcards, _ = annotate_wildcards(db_years, records, _load_wildcards())
    print(f"[build] ワイルドカードの勝者 {len(wildcards)}年分に印")
    validate_years(db_years, wildcards)

    # ランキングはアーカイブ統合前に集計(「2015年以降の通算記録」の意味を維持)。
    # 継続中の判定は「その回戦へ進む組が出そろった最新の年」まで続いているか
    reach_known = {
        rk: max((y for y, yf in db_years.items() if _reach_known(yf, rk)), default=None)
        for rk in ("third", "quarterfinal", "semifinal")
    }
    rankings = build_rankings(records, reach_known)
    # 返り咲き(準決勝)は2001年から。年度ファイル(アーカイブ含む)で数える
    names_by_id = {r["id"]: r["name"] for r in records}
    rankings["semifinalComebacks"] = _comebacks(_reach_sets(year_files, "semifinal", 2001, names_by_id), 30)
    print(
        "[build] 準決勝の返り咲き 上位: "
        + "・".join(f"{r['name']} {r['value']}大会({r['from']}→{r['to']})" for r in rankings["semifinalComebacks"][:5])
    )
    # 2001〜2010のアーカイブ参加を該当コンビの history に逆マージ(詳細ページで pre-2015 を表示)
    merged = merge_archive_history(records, year_files)
    print(f"[build] アーカイブ参加を {merged} 行 combi履歴へ統合")
    # 年度一覧のバッジ用に「その年までの最高戦績」を各エントリーへ(アーカイブ統合後に数える)
    best_count = annotate_best_results(year_files, records)
    print(f"[build] 最高戦績 best を {best_count} 行へ付与")

    # 準々決勝以上の進出コンビを最高到達ラウンド別に集計(2001〜2010のマージ済み history を含める)
    advancers = build_advancers(records)

    if DATA_DIR.exists():
        shutil.rmtree(DATA_DIR)

    for year, yf in year_files.items():
        _write(DATA_DIR / "years" / f"{year}.json", yf)

    # 検索用索引と詳細シャード
    sorted_records = sorted(records, key=lambda r: r["id"])
    index = []
    shards: dict[int, dict] = defaultdict(dict)
    for rec in sorted_records:
        entered_years = sorted(int(y) for y in rec["history"])
        index.append([rec["id"], rec["name"], rec["kana"], entered_years, best_round(rec)])
        shard = {
            "name": rec["name"],
            "kana": rec["kana"],
            "formed": rec.get("formed"),
            "formedRaw": rec.get("formedRaw"),
            "belong": rec.get("belong"),
            "members": rec.get("members", []),
            "photo": rec.get("photo"),
            "history": rec["history"],
        }
        if rec.get("legacy"):
            # 合成コンビ(2001〜2010)は公式コンビページが無いのでWikipediaへ誘導
            shard["legacy"] = True
            shard["wikipedia"] = rec.get("wikipedia")
        else:
            shard["officialUrl"] = f"https://www.m-1gp.com/combi/{rec['id']}.html"
        shards[rec["id"] % SHARD_COUNT][str(rec["id"])] = shard
    _write(DATA_DIR / "combi" / "index.json", index)

    # 芸人名検索用のメンバー索引。index.json と位置対応なので行数がずれたら致命的
    member_index, dropped_members = build_member_index(sorted_records)
    if len(member_index) != len(index):
        raise SystemExit(
            f"[build] members.json と index.json の行数がずれています "
            f"({len(member_index)} != {len(index)})"
        )
    _write(DATA_DIR / "combi" / "members.json", member_index)

    # best_round と build_advancers は「準々決勝以上」の判定を独立に持つので、
    # 定義がずれたら気付けるよう組数の一致を検証する(どちらも 578 組のはず)
    adv_count = sum(len(t["combis"]) for t in advancers["tiers"])
    idx_count = sum(1 for row in index if row[4] >= 4)
    if adv_count != idx_count:
        raise SystemExit(
            f"[build] 準々決勝以上の組数が advancers.json({adv_count})と "
            f"index.json の最高到達({idx_count})で食い違っています"
        )
    print(
        f"[build] メンバー索引 {sum(len(r) // 2 for r in member_index):,}人 / "
        f"{len(member_index):,}組 (名前なしで除外 {dropped_members}人)"
    )

    for nn, shard in shards.items():
        _write(DATA_DIR / "combi" / f"{nn}.json", shard)

    _write(DATA_DIR / "rankings.json", rankings)
    stats = build_stats(year_files)
    _write(DATA_DIR / "stats.json", stats)
    # 回戦の到達(初・連続・返り咲き、エントリーNo.)。名前の一覧が多いので stats.json とは分ける
    from .official_schedule import load_seasons

    round_stats = build_round_stats(year_files, names_by_id, load_seasons(), wildcards)
    _write(DATA_DIR / "round_stats.json", round_stats)
    # 内訳の進出数と年度別の出場数は数え方(組の同定・「その回戦かそれより先」)が違うが、今は全年一致する。
    # ずれたらアーカイブの表記揺れか結果の抜けなので知らせる(止めない)
    appeared = {y["year"]: y["byRound"] for y in stats["byYear"]}
    for rk, bd in round_stats["breakdown"].items():
        for row in bd["rows"]:
            n = appeared.get(row["year"], {}).get(rk, {}).get("appeared")
            if n != row["n"]:
                print(f"[build] round_stats整合性警告: {row['year']}年 {rk} 内訳の進出 {row['n']}組 / 年度別の出場 {n}組")

    pop_path = WORK_DIR / "popularity.json"
    if pop_path.exists():
        pop = json.loads(pop_path.read_text(encoding="utf-8"))
        # ids(再集計用の候補動画)と q(クエリ版)は作業データなので配信には含めない。m(メンバー名義の内訳)は配信する
        for hit in pop.get("hits", {}).values():
            hit.pop("ids", None)
            hit.pop("q", None)
        _write(DATA_DIR / "popularity.json", pop)

    # M-1公式YouTubeの回戦別動画。work は「いま公開中のもの」を毎日取り直したもの(youtube_official.py)。
    # 紐付けは年度データの出場組が相手なので、シーズン更新で結果が増えると紐付けも追随する
    ov_path = WORK_DIR / "official_videos.json"
    official = None
    if ov_path.exists():
        from .youtube_official import load_overrides, match_official_videos, print_report

        official, ov_report = match_official_videos(
            json.loads(ov_path.read_text(encoding="utf-8")), year_files, load_overrides()
        )
        print_report(ov_report)
        _write(DATA_DIR / "official_videos.json", official)

    # 公式の大会日程(1回戦〜決勝)。work は update-popularity.yml が毎日取り直す(official_schedule.py)。
    # data/ は上で消して作り直しているので、work があれば毎回ここで書く。
    # schedule.json = 会場の一覧と人数(年度ページが到着を待つので小さく)、schedule/{回戦}.json = 会場ごとの出番順
    sch_path = WORK_DIR / "schedule.json"
    if sch_path.exists():
        from .official_schedule import check_against_years, check_order_against_videos, public_schedule

        schedule = json.loads(sch_path.read_text(encoding="utf-8"))
        check_against_years(schedule, year_files)
        if official is not None:
            check_order_against_videos(schedule, official)
        head, round_files = public_schedule(schedule)
        # 決勝・敗者復活戦の審査員は公式の会場JSONに無いので、発表されたら overrides から足す
        attach_announced_judges(head, _load_announced_judges())
        # 敗者復活戦のブロック分けは、公式の会場JSONの group が空のうちは overrides から
        attach_playoff_blocks(head, round_files, _load_playoff_blocks(), year_files)
        _write(DATA_DIR / "schedule.json", head)
        for rk, venues in round_files.items():
            _write(DATA_DIR / "schedule" / f"{rk}.json", venues)

    # TVer の準々決勝敗退組の動画のいいね数(ワイルドカード争いの参考値。投票数ではない)。
    # work は update-tver-likes.yml が投票期間中に毎時足していく履歴(tver_likes.py)
    tv_path = WORK_DIR / "tver_likes.json"
    if tv_path.exists():
        from .tver_likes import build_tver_likes
        from .tver_likes import print_report as print_tver_report

        tver, tv_report = build_tver_likes(json.loads(tv_path.read_text(encoding="utf-8")), year_files)
        print_tver_report(tv_report)
        if tver is not None:
            _write(DATA_DIR / "tver_likes.json", tver)

    finals_dir = WORK_DIR / "finals"
    finals_years = []
    all_finals = []
    if finals_dir.exists():
        for f in sorted(finals_dir.glob("*.json")):
            override = OVERRIDES_DIR / "finals" / f.name
            src = override if override.exists() else f
            finals = json.loads(src.read_text(encoding="utf-8"))
            for row in finals.get("firstRound", []) + finals.get("finalRound", []):
                row["combiId"] = link(row["name"], finals["year"])
            finals_years.append(int(f.stem))
            all_finals.append(finals)
        # rank を1本目の順位にそろえる(2007・2008年の公式アーカイブは最終順位が入っている)。
        # 王者の1本目順位(B3)・偏差値表の firstRoundRank(B5)・ラストイヤーの1本目順位(B15)がこれを使う
        for note in normalize_first_round_ranks(all_finals):
            print(f"[build] finals整合性警告: {note}")
        # 全年ロード後の注釈(通算進出回数は年横断の情報が必要)
        annotate_final_appearances(all_finals)
        merge_final_votes(all_finals, _load_final_votes())
        finals_extra = _load_finals_extra()
        merge_finals_extra(all_finals, finals_extra)
        annotate_revivals(all_finals, year_files, finals_extra)
        for finals in all_finals:
            _write(DATA_DIR / "finals" / f"{finals['year']}.json", finals)

    # 歴代王者(優勝者)の集計。出身地/結成年/生年月日は公式コンビDB(2015年以降)由来のため、
    # 2001〜2010は overrides/champions_meta.json で補完する
    combi_by_id = {r["id"]: r for r in records}
    champ_meta_path = OVERRIDES_DIR / "champions_meta.json"
    champ_overrides = (
        json.loads(champ_meta_path.read_text(encoding="utf-8")) if champ_meta_path.exists() else {}
    )
    champions_data = build_champions(all_finals, combi_by_id, champ_overrides)
    _write(DATA_DIR / "champions.json", champions_data)
    _write(DATA_DIR / "advancers.json", advancers)

    # 決勝開催日と審査員の名寄せ・会場票列は複数の統計で使うので1回だけ読む
    finals_dates = _load_finals_dates()
    judges_ov = _load_judges_overrides()

    # 人物・キャリア統計(年齢記録・コンビ内年齢差・アマチュア・職業別・トリオ)
    _write(
        DATA_DIR / "people_stats.json",
        build_people_stats(records, all_finals, champ_overrides, finals_dates),
    )

    # 決勝データ横断の統計(出番順・順位・偏差値・最終決戦進出・事務所別・連続進出・ラストイヤー・
    # 1人あたり平均点・決勝進出者の顔ぶれの推移)
    if all_finals:
        finals_stats = build_finals_stats(
            all_finals,
            records,
            champions_data,
            venues=judges_ov.get("venues", {}),
            finals_dates=finals_dates,
        )
        # 決勝の返り咲き。得点表がまだ無い年(シーズン中)も決勝進出が決まった組まで数えるので年度ファイルから
        final_sets = _reach_sets(year_files, "final", 2001, names_by_id)
        for note in _check_final_reach(final_sets, all_finals):
            print(f"[build] 決勝の返り咲き整合性警告: {note}")
        pending = max((y for y in final_sets if not _season_done(year_files[y])), default=None)
        finals_stats["finalComebacks"] = {"rows": _comebacks(final_sets, 30), "pendingYear": pending}
        _write(DATA_DIR / "finals_stats.json", finals_stats)
        # 審査員統計(名寄せ・採点傾向と幅・標準化との比較・個人の最高/最低点・最終決戦の投票)
        judges_stats = build_judges_stats(all_finals, judges_ov)
        # 得点表がまだ無い年の発表済みの審査員(決勝の前だけ。審査員タブの先頭に出る)
        upcoming = upcoming_judges(_load_announced_judges(), judges_stats, judges_ov)
        if upcoming:
            judges_stats["upcoming"] = upcoming
            print(
                f"[build] 発表済みの審査員 {upcoming['year']}: "
                + "・".join(f"{j['name']}({j['nth']}回目)" for j in upcoming["final"])
                + f" / {upcoming['prevYear']}年と同じ顔ぶれ: {upcoming['samePrev']}"
            )
        _write(DATA_DIR / "judges_stats.json", judges_stats)

    _write(
        DATA_DIR / "meta.json",
        {
            "schemaVersion": SCHEMA_VERSION,
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "years": sorted(year_files),
            "latestYear": max(year_files) if year_files else None,
            "finalsYears": finals_years,
        },
    )
    print("[build] 完了")
