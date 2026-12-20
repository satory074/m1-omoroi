export type RoundKey =
  | 'first'
  | 'second'
  | 'third'
  | 'quarterfinal'
  | 'semifinal'
  | 'playoff'
  | 'final'

export type ResultKey =
  | 'pass'
  | 'fail'
  | 'seed_pass'
  | 'champion'
  | 'fail_inferred'
  | 'absent'
  | 'scheduled'
  | 'unknown'

export interface YearEntry {
  id: number | null
  no: number | null
  name: string
  kana: string | null
  formed?: number | null
  results: Partial<Record<RoundKey, ResultKey>>
  raw?: Partial<Record<RoundKey, string>>
  agency?: string
  photo?: string
  /** その年まで(その年を含む)の最高戦績。1..6=回戦、7=優勝(rounds.ts の BEST_CHAMPION)。結果が無い組は無し */
  best?: number
  /** その年のワイルドカード(準々決勝の敗退組から投票で準決勝へ)の勝者。各年1組 */
  wildcard?: true
}

export interface YearFile {
  year: number
  source: 'official-db' | 'official-archive'
  rounds: RoundKey[]
  entries: YearEntry[]
  notes?: string
}

/**
 * 年度の要約 years/{year}.summary.json(数KB)。web/scripts/year-summaries.mjs が年度ファイルから作る。
 * 年度ページの「この年のまとめ」と、事前描画した HTML(1.7MB の年度ファイルは埋め込めない)が使う。
 */
export interface YearSummary {
  year: number
  source: YearFile['source']
  entries: number
  /** 出場者のいる回戦(ROUND_ORDER の順)。appeared=その回戦に結果がある組、passed=通過(シード・優勝を含む) */
  rounds: { round: RoundKey; appeared: number; passed: number }[]
  champion: { id: number | null; name: string } | null
  /** 決勝・準決勝・準々決勝に出た組(上の回戦から、五十音順) */
  reached: { round: RoundKey; combis: { id: number | null; name: string; wildcard?: true }[] }[]
}

export interface MetaFile {
  schemaVersion: number
  generatedAt: string
  years: number[]
  latestYear: number
  finalsYears: number[]
}

/** [id, 名前, かな, 出場年リスト, 最高到達ラウンド]。
 *  最高到達は 0=不明 / 1..6 = BEST_ROUND_KEYS(1回戦〜決勝、敗者復活戦は含まない)。 */
export type CombiIndexRow = [number, string, string | null, number[], number]

/**
 * combi/members.json の1行 = [名前, かな, 名前, かな, ...] のフラット配列(かな欠損は空文字)。
 * 配列全体は combi/index.json と**同じ並び・同じ行数**で、行 i は index[i] と同じコンビを指す
 * (id を持たないのは gzip 後に +11% になるため。参照は同じ添字で引く)。
 */
export type CombiMemberIndexRow = string[]

export interface CombiMember {
  name?: string
  kana?: string
  birth?: string
  from?: string
  job?: string
}

export interface CombiDetail {
  name: string
  kana: string | null
  formed: number | null
  formedRaw: string | null
  belong: string | null
  members: CombiMember[]
  photo?: string | null
  history: Record<
    string,
    {
      no: number | null
      results: Partial<Record<RoundKey, ResultKey>>
      raw?: Record<string, string>
      /** その年のワイルドカードの勝者(準々決勝の敗退組から投票で準決勝へ) */
      wildcard?: true
    }
  >
  officialUrl?: string
  /** 合成コンビ(2001〜2010・公式コンビDB未収録)は officialUrl の代わりに Wikipedia を持つ */
  wikipedia?: string | null
  legacy?: boolean
}

export interface Popularity {
  // n=採用動画の再生数合計, v=採用本数, m=うちメンバー名だけで採用した動画の再生数(m ≤ n。旧形式のエントリには無い)
  hits: Record<string, { n: number; at: string; v?: number; m?: number }>
}

/** TVer の動画1本のいいね数(tver_likes.json の items)。d・h は投票期間中だけ */
export interface TverItem {
  /** いいね数 */
  n: number
  /** TVer のエピソードID(tver.jp/episodes/{ep}) */
  ep: string
  /** 24時間の伸び(最新 − 24時間以上前で一番新しい標本) */
  d?: number
  /** その伸びの実際の時間幅(時間)。CI が遅れて間が空くと24からずれる */
  h?: number
}

/** TVer の準々決勝敗退組の動画のいいね数(scraper/src/m1scraper/tver_likes.py)。
 *  ワイルドカード争いの参考値で、審査(LINE の投票)の票数ではない */
export interface TverLikes {
  year: number
  round: RoundKey
  /** 最後に取得した時刻(日本時間の ISO 8601。例 2026-11-23T11:55+09:00) */
  at: string
  /** 投票の締切(ISO 8601) */
  deadline: string | null
  /** 締切後に取った最終値か */
  final: boolean
  /** TVer のシリーズのページ */
  series: string | null
  /** コンビID → いいね数 */
  items: Record<string, TverItem>
}

/** M-1公式YouTubeの動画1本へのリンク(official_videos.json の combis 側) */
export interface OfficialVideoLink {
  /** YouTube の動画ID */
  v: string
  /** 種類(プレイリスト名から年を除いたもの): 3回戦ネタ / 1回戦TOP3 / ナイスアマチュア賞 / 直撃！インタビュー */
  k: string
  /** 出番・順位: 2組目 / 1位通過(説明文に記載がある動画のみ) */
  p?: string
  /** 開催日と会場: 11/3(火) 東京 KANDA SQUARE HALL */
  at?: string
}

export interface OfficialPlaylist {
  id: string
  title: string
  /** 公開中の動画本数 */
  count: number
}

/** data/official_videos.json。いま公開中のものだけ(ネタ動画はシーズン後に消えるので過去年は少ない) */
export interface OfficialVideos {
  channel: string
  fetchedAt: string | null
  years: Record<
    string,
    {
      playlists: Partial<Record<RoundKey, OfficialPlaylist[]>>
      /** コンビID → 回戦 → 動画 */
      combis: Record<string, Partial<Record<RoundKey, OfficialVideoLink[]>>>
    }
  >
}

/** 公式日程の1会場(data/schedule.json)。決まっていない項目は null */
export interface ScheduleVenue {
  /** 公式の会場ID */
  id: string
  /** YYYY-MM-DD */
  date: string
  /** 曜日1文字(日付から計算済み) */
  wd: string
  /** 開場・開演 "18:30" */
  open: string | null
  start: string | null
  /** 地域「東京」と会場名 */
  area: string | null
  place: string | null
  mc: string | null
  /** 公式に載っている出場者の数(未発表は0) */
  entrants: number
  /** 発表済みの審査員(決勝・敗者復活戦だけ。公式の会場JSONには無いので overrides/announced_judges.json から) */
  judges?: string[]
  /** false = 公式の並びが出番順ではない会場(決勝・敗者復活戦。エントリーNo.順で載っている)。「N組目」を出さない */
  ordered?: false
  /** 敗者復活戦のブロック分け { A: [コンビID…], … }(ブロックの中は公式の並び=エントリーNo.順。出番順ではない) */
  blocks?: Record<string, number[]>
}

/** data/schedule.json。M-1公式サイトの1回戦〜決勝の日程(その時のシーズンの1年分だけ)。
 *  会場の一覧と人数だけ。組ごとの出番は回戦ごとの別ファイル(ScheduleRoundFile) */
export interface ScheduleFile {
  year: number
  url: string
  fetchedAt: string
  rounds: Partial<Record<RoundKey, ScheduleVenue[]>>
}

/** data/schedule/{回戦}.json。会場ID → その会場のコンビIDの列(公式の並び=出番順。欠席は含まない)。
 *  決勝・敗者復活戦(会場の ordered が false)はエントリーNo.順で、出番順ではない。
 *  1回戦は再エントリーがあるので、同じ組が2会場に居ることがある */
export type ScheduleRoundFile = Record<string, number[]>

export interface RankingItem {
  id: number
  name: string
  value: number
  /** 該当年リスト(通算出場回数など) */
  years?: number[]
}

/**
 * 3回戦・準々決勝・準決勝の通算到達回数と最長連続(「その回戦かそれより先」に進んだ年。合否は問わない)。
 * 表には回数の上位と連続の上位(どちらも reachTop 位まで・同点込み)を合わせて入れてある
 */
export interface ReachRankRow {
  id: number
  name: string
  /** 通算の回数 */
  value: number
  /** 最長連続(開かれた大会の並びで数える。2010→2015は続けて数える) */
  streak: number
  from: number
  to: number
  /** reachKnown の年まで続いている */
  ongoing: boolean
  /** 全組の中の回数の順位(同点は同順位) */
  rank: number
  /** 全組の中の連続の順位 */
  streakRank: number
}

/** 前に進んでから最も間の空いた返り咲き(1組1行) */
export interface ComebackRow {
  id: number | null
  name: string
  /** 何大会ぶりか(休止の2011〜2014は数えない) */
  value: number
  /** 何年ぶりか */
  span: number
  from: number
  to: number
}

/** 集計は公式コンビDBの2015年以降(決勝の全期間版は FinalsStats 側。返り咲きだけは2001年から) */
export interface Rankings {
  mostSemifinalFails: RankingItem[]
  mostThirds: ReachRankRow[]
  mostQuarterfinals: ReachRankRow[]
  /** 準決勝に進んだ回数(合否は問わない) */
  mostSemifinals: ReachRankRow[]
  /** 各表の順位の上限(回数順・連続順とも) */
  reachTop: number
  /** 回戦ごとに、その回戦へ進む組が出そろった最新の年(継続中の基準) */
  reachKnown: Partial<Record<'third' | 'quarterfinal' | 'semifinal', number | null>>
  /** 準決勝の返り咲き(2001年から) */
  semifinalComebacks: ComebackRow[]
  /** 最新の年がラストイヤー(結成 year − limit 年)の組。year のデータが無ければ null */
  lastYearEntrants: LastYearEntrants | null
}

export interface LastYearEntrant {
  id: number
  name: string
  formed: number
  /** その年に到達した本線の回戦(敗者復活戦は数えない)。結果がまだ無ければ null */
  round: RoundKey | null
  result: ResultKey | null
  /** 通算最高(年度JSONの best と同じ: 1..6=回戦、7=優勝、0=結果なし) */
  best: number
}

export interface LastYearEntrants {
  year: number
  limit: number
  formed: number
  /** 到達の深い順、次に名前順 */
  combis: LastYearEntrant[]
}

export interface YearStats {
  year: number
  source: string
  entries: number
  byRound: Partial<Record<RoundKey, { appeared: number; passed: number }>>
}

export interface Stats {
  byYear: YearStats[]
  formationReach: FormationReach
}

/** round_stats.json の roster の添字の並び(押すと出る名前) */
export type RoundRosterRows = number[]

/** 初・連続・返り咲きの1年分。各数は *Rows(roster の添字)の件数と同じ */
export interface ReachBreakdownRow {
  year: number
  /** その回戦(かそれより先)に進んだ組数 */
  n: number
  first: number
  again: number
  back: number
  firstRows: RoundRosterRows
  againRows: RoundRosterRows
  backRows: RoundRosterRows
}

export type ReachRound = 'quarterfinal' | 'semifinal' | 'final'

export interface EntryNoCell {
  no: number
  /** roster の添字 */
  row: number
}

export interface EntryQuintile {
  /** 1 = No. の早い5分の1 */
  q: number
  entries: number
  /** 欠席だけ・結果なしの組 */
  notPlayed: number
  reached: Record<ReachRound, number>
  rows: Record<ReachRound, RoundRosterRows>
}

/** 記録・統計「大会」タブの回戦の到達(round_stats.json) */
export interface RoundStats {
  /** [コンビID(無ければ null), 表示名] */
  combis: [number | null, string][]
  /** [年, combis の添字] */
  roster: [number, number][]
  /** 回戦ごとに、その回戦へ進む組が出そろった最新の年 */
  reachKnown: Partial<Record<ReachRound, number | null>>
  breakdown: Record<ReachRound, { historyFrom: number; rows: ReachBreakdownRow[] }>
  entryNo: {
    rows: ({ year: number; entries: number; lastNo: number } & Partial<Record<ReachRound, EntryNoCell>>)[]
    record: Partial<Record<ReachRound, EntryNoCell & { year: number }>>
  }
  entryQuintiles: { years: number[]; rows: EntryQuintile[] }
  /** 準決勝の出番順・ブロック、準々決勝の会場・出番(公式の日程から) */
  schedule: ScheduleStats
  /** 大会の途中の年(王者がまだ決まっていない)。無ければ null */
  pendingYear: number | null
}

/** 出番・会場ごとの集計の1行。next = その先へ審査で選ばれた組(準決勝なら決勝進出、準々決勝なら準決勝進出) */
export interface ScheduleBucket {
  key: string
  n: number
  next: number
  rows: RoundRosterRows
  nextRows: RoundRosterRows
}

export interface QuarterfinalVenueRow {
  year: number
  /** 大阪・東京 */
  area: string
  /** その年にその地域で開かれた日数 */
  days: number
  n: number
  next: number
  rows: RoundRosterRows
  nextRows: RoundRosterRows
  /** 準々決勝の通過から決勝まで進んだ組 */
  final: number
  finalRows: RoundRosterRows
}

export interface ScheduleStats {
  /** 使えた年(年度ファイルと組が合った年) */
  years: { semifinal: number[]; quarterfinal: number[] }
  /** key = 実際の出番(1始まり)。ワイルドカードの勝者は入れない */
  semifinalOrder: ScheduleBucket[]
  semifinalWildcard: ScheduleBucket
  /** key = グループ(A〜) */
  semifinalBlocks: ScheduleBucket[]
  quarterfinalVenues: QuarterfinalVenueRow[]
  /** key = top(トップバッター)・q1〜q4(1日の出番を4等分)・tori(その日の最後) */
  quarterfinalOrder: ScheduleBucket[]
}

/** 結成年数(大会年 − 結成年)別の到達数。reached は「その回戦かそれより先」まで進んだ延べ組数 */
export interface FormationReachRow {
  years: number
  entries: number
  reached: { third: number; quarterfinal: number; semifinal: number; final: number }
  /** 準決勝以降・決勝まで進んだ組(数と同じ件数。3回戦・準々決勝は延べ数千組あるので持たない) */
  names: { semifinal: FinalsStatsWinner[]; final: FinalsStatsWinner[] }
}

export interface FormationReach {
  fromYear: number | null
  toYear: number | null
  /** 終わっていない大会(王者が決まっていない年) */
  excludedYears: number[]
  rows: FormationReachRow[]
  excluded: { scheduled: number; noResult: number; unknownFormed: number; outOfRange: number }
}

export interface PassCount {
  appeared: number
  passed: number
}

export interface ChampionMember {
  name: string | null
  from: string | null
  age: number | null
}

export interface Champion {
  year: number
  name: string
  /** コンビID(build時に決勝データから名寄せ。全21王者が解決済みだがnullable) */
  id: number | null
  formed: number | null
  members: ChampionMember[]
}

export interface Champions {
  champions: Champion[]
}

export interface AdvancerMember {
  name: string | null
  from: string | null
  age: number | null
}

/** 準々決勝以上に到達したコンビ。age は最高ラウンド初到達年 − 生年 */
export interface Advancer {
  id: number
  name: string
  formed: number | null
  firstYear: number
  reachCount: number
  /** 最高ラウンドに関係ない全出場年(昇順)。年度ページの未エントリー判定に使う */
  entryYears: number[]
  members: AdvancerMember[]
}

export interface AdvancerTier {
  round: RoundKey
  combis: Advancer[]
}

export interface Advancers {
  tiers: AdvancerTier[]
}

export interface FinalsScore {
  order?: number | null
  combiId?: number | null
  name: string
  scores?: (number | null)[]
  total?: number | null
  rank?: number | null
  /** その年時点で通算何回目の決勝進出か */
  finalAppearance?: number
  /** 敗者復活戦からの決勝進出組 */
  revival?: boolean
}

export interface FinalsFile {
  year: number
  judges: string[]
  firstRound: FinalsScore[]
  /**
   * 放送中に1本目の点を手で入れている年だけ: まだ点の出ていない組。得点表に点の欄が空の行として出し、
   * 「あなた」の点を入れられるようにする(保存済みの点も、表に無い組として捨てられない)。放送後の取り込みで消える
   */
  pending?: { name: string; combiId: number | null }[]
  finalRound?: {
    /** 最終決戦の出番順 */
    order?: number | null
    combiId?: number | null
    name: string
    votes?: number | null
    champion?: boolean
    /** その組に投票した審査員名(judges配列の並び順) */
    voters?: string[]
  }[]
  source: string
}

export interface FinalsStatsWinner {
  year: number
  name: string
  combiId: number | null
}

/** 名簿(roster)の添字の配列。決勝の行を、集計ごとに名前を繰り返さずに指す(数字を押すと出る一覧) */
export type RosterRows = number[]

/** 決勝1本目の出番順別成績(分母は出番順が判明している年のみ) */
export interface OrderStat {
  order: number
  appearances: number
  finalists?: number
  wins: number
  winners: FinalsStatsWinner[]
  /** 1本目の年内偏差値の平均(ファーストラウンドのみ) */
  meanDeviation?: number
  /** 出場した組 */
  rows: RosterRows
  /** 最終決戦へ進んだ組(ファーストラウンドのみ) */
  finalRoundRows?: RosterRows
}

export interface ChampionRankStat {
  rank: number
  count: number
  winners: FinalsStatsWinner[]
}

export interface FormationYearStat {
  years: number
  count: number
  /** 優勝の系列だけ */
  combis?: FinalsStatsWinner[]
  /** 決勝の系列だけ */
  rows?: RosterRows
}

export interface DeviationScore {
  rank: number
  year: number
  name: string
  combiId: number | null
  total: number
  deviation: number
  firstRoundRank: number | null
}

export interface FinalRoundAppearance {
  id: number | null
  name: string
  value: number
  years: number[]
}

/** 全期間(2001〜)の決勝(ファーストラウンド)進出回数。wins=うち優勝回数 */
export interface FinalAppearanceRank {
  id: number | null
  name: string
  value: number
  years: number[]
  wins: number
}

export interface AgencyFinals {
  agency: string
  value: number
  combis: number
  /** その事務所の組と決勝進出の回数(回数の多い順) */
  names: { name: string; combiId: number | null; n: number }[]
}

interface RevivalBucket {
  appearances: number
  finalists: number
  wins: number
  rows: RosterRows
  finalRoundRows: RosterRows
  winRows: RosterRows
}

/** 敗者復活組 vs ストレート組の成績(制度のある2002年以降が分母) */
export interface RevivalStats {
  sinceYear: number
  /** 敗者復活からの優勝 */
  winners: FinalsStatsWinner[]
  revival: RevivalBucket
  straight: RevivalBucket
}

/** 通算N回目の決勝で優勝した回数の分布 */
export interface ChampionNthFinal {
  n: number
  count: number
  winners: FinalsStatsWinner[]
}

/** 各年の1本目1位と2位の点差 */
export interface FirstRoundMargin {
  year: number
  first: { name: string; combiId: number | null; total: number }
  second: { name: string; combiId: number | null; total: number }
  margin: number
}

/** 審査員の通算記録(overrides/judges.json の正規名で名寄せ) */
export interface JudgeCareer {
  name: string
  years: number[]
  yearCount: number
  /** 採点した組数(延べ) */
  scored: number
  /** 平均点差 = 自分の点 − その組への個人審査員平均 の平均。負=辛口 */
  avgDiff: number | null
  /** 行内最高点/最低点を付けた回数(タイは全員に計上) */
  topCount: number
  lowCount: number
  /** 最終決戦の投票数(votersが記録されている年のみ)と、うち優勝者への投票 */
  votes: number
  champVotes: number
  /** 行内最高点/最低点を付けた組・優勝者へ入れた票の組 */
  topRows: RosterRows
  lowRows: RosterRows
  champVoteRows: RosterRows
  /** 残りの審査員の合計(多数派)との一致率の通算(整数%。各年の組み合わせを足して割る) */
  consensus: number | null
}

/** その審査員がその年に最高点/最低点をつけた組(同点は全件、出番順) */
export interface JudgePickCombi {
  name: string
  /** 名寄せできなかった組(主に2001〜2010)は null */
  combiId: number | null
}

/** 自己最高点を付けた組。rank はその組の1本目の順位(合計点) */
export interface JudgeTopCombi extends JudgePickCombi {
  rank: number
}

export interface JudgeYearRow {
  name: string
  canonical: string
  mean: number
  diff: number
  top: number
  low: number
  max: number
  min: number
  /** 残りの審査員の合計(多数派)との一致率(整数%、lib/agreement.ts と同じ数え方) */
  consensus: number | null
  /** 合計点のばらつきへの寄与(%、小数1桁)。cov(その人の点, 合計) ÷ var(合計)。全列を足すと100 */
  influence: number | null
  /** max/min を付けた組(同点は全件)。max の組には1本目の順位が付く */
  maxCombis: JudgeTopCombi[]
  minCombis: JudgePickCombi[]
  /** 最終決戦でこの審査員が票を入れた組(審査員別の票が分からない年は null) */
  vote: JudgePickCombi | null
  /** 行内の最高点/最低点を付けた組(top/low と同じ件数) */
  topRows: RosterRows
  lowRows: RosterRows
}

export interface JudgesYear {
  year: number
  /** その年の個人審査員全採点の平均 */
  judgeMean: number
  judges: JudgeYearRow[]
  /** 審査員どうしの一致率 [judges の添字a, 添字b, 整数%] */
  pairs: [number, number, number][]
  /** 会場票の列の寄与の合計(2001年だけ。judges の influence と足すと100%) */
  venueInfluence?: number
}

/** その年の審査員どうしの一致(①)と、各審査員が1位にした組(⑤) */
export interface AgreementYear {
  year: number
  /** 欠けの無い個人審査員の人数 */
  judges: number
  /** 審査員どうしの一致率の平均(整数%) */
  mean: number
  /** 最も似た2人・似ていない2人(同率はすべて。byYear の judges の添字の組) */
  most: { pct: number; pairs: [number, number][] }
  least: { pct: number; pairs: [number, number][] }
  /** 各審査員が自己最高点を付けた組(名簿の添字)と、そうした審査員(byYear の judges の添字)。人数の多い順 */
  topPicks: { row: number; judges: number[] }[]
}

/** ⑦ 1本目の合計で pos 位と pos+1 位の2組を、逆の順にした審査員 */
export interface AdjacentRow {
  year: number
  /** 名簿の添字 */
  upper: number
  lower: number
  judges: number
  /** byYear の judges の添字 */
  reversed: number[]
  tied: number[]
}

export interface AdjacentStat {
  pos: number
  /** その位置の2組がある大会の数 */
  n: number
  /** 延べの審査員の数 */
  judges: number
  /** 逆の順にした審査員の割合(同点にした審査員は半分に数える。整数%) */
  pct: number
  rows: AdjacentRow[]
}

/** ③ 通算: 同じ年に3年以上審査した2人の一致率 */
export interface JudgePairCareer {
  a: string
  b: string
  years: number[]
  pct: number
}

/** ⑧ 最高点と最低点を1つずつ外した合計で最終決戦の組を選び直した結果 */
export interface TrimmedYear {
  year: number
  n: number
  /** 境目が同点で、どちらが残るか決まらない */
  tie: boolean
  added: JudgePickCombi[]
  dropped: JudgePickCombi[]
  tied: JudgePickCombi[]
  /** 実際の最終決戦の組の中で、外した合計だと上下が逆になる2組がある(同点は数えない) */
  orderChanged: boolean
  /** 外した合計での上位(境目が同点なら境目の組も含む) */
  top: JudgePickCombi[]
}

/** 最終決戦の得票(満場一致/接戦)。votes は得票の降順 */
export interface FinalVoteYear {
  year: number
  champion: string
  championCombiId: number | null
  votes: number[]
  /** votes と同じ並びの組 */
  names: JudgePickCombi[]
  unanimous: boolean
  margin: number
}

export interface JudgesStats {
  /** 決勝1本目の全行(年の順)。*Rows の添字が指す */
  roster: FinalsStatsWinner[]
  career: JudgeCareer[]
  byYear: JudgesYear[]
  finalVotes: FinalVoteYear[]
  /** 個人審査員ではない会場票の列(2001年の大阪/札幌/福岡) */
  venueColumns: Record<string, string[]>
  /** 審査員ごとに点数を標準化して足した場合の最終決戦進出組との比較(年ごと) */
  standardized: StandardizedYear[]
  /** 個人審査員の1点ずつの最高/最低(5件+境界の同点。会場票は含まない) */
  scoreExtremes: { highest: SingleScore[]; lowest: SingleScore[] }
  /** 審査員(列)を1人ずつ外して残りの合計で上位N組を選び直した結果 */
  leaveOneOut: { skipped: number[]; rows: LeaveOneOutYear[] }
  /** 審査員の評価が割れた/揃った組(割れ具合の大きい順10件・小さい順5件+境界の同点) */
  splitScores: { mean: number | null; count: number; highest: SplitScore[]; lowest: SplitScore[] }
  /** トップバッター(出番1番)への点 − その審査員のその年の平均点(全員。回数の多い順) */
  firstPerformer: { name: string; n: number; meanDiff: number; rows: RosterRows }[]
  /** 得点表がまだ無い年の、発表済みの審査員(決勝の前だけある) */
  upcoming?: UpcomingJudges
  /** 審査員どうしの一致(①⑤)と、隣り合う順位の2組を逆にした割合(⑦)。tiedTotals = 合計点が同点で数えなかった2組 */
  agreement: { years: AgreementYear[]; adjacent: AdjacentStat[]; tiedTotals: number }
  /** ③ 通算で好みが似ている/似ていない2人(minYears 年以上一緒。上位5・下位5+境目の同点) */
  pairCareer: { minYears: number; count: number; highest: JudgePairCareer[]; lowest: JudgePairCareer[] }
  /** ⑧ 最高点と最低点を外したら */
  trimmed: { skipped: number[]; rows: TrimmedYear[] }
}

export interface UpcomingJudges {
  year: number
  /** 決勝の審査員(正規名)と、その年で何回目の決勝の審査か(得点表のある年から数える) */
  final: { name: string; nth: number }[]
  /** 敗者復活戦の審査員(発表どおりの表記) */
  playoff: string[]
  /** 前の大会の年と、同じ顔ぶれか */
  prevYear: number | null
  samePrev: boolean
}

export interface LeaveOneOutChange {
  /** 得点表の表記 */
  judge: string
  /** 名寄せ後の名前(会場票は表記のまま) */
  canonical: string
  venue: boolean
  /** 選び直すと入る組 / 外れる組 */
  added: JudgePickCombi[]
  dropped: JudgePickCombi[]
  /** 選び直すとN位とN+1位が同点になり、どちらが残るか決まらない */
  tie: boolean
  tied: JudgePickCombi[]
}

export interface LeaveOneOutYear {
  year: number
  n: number
  /** N位とN+1位の点差(全員の合計) */
  cutMargin: number | null
  changes: LeaveOneOutChange[]
}

export interface SplitScore {
  year: number
  name: string
  combiId: number | null
  rank: number | null
  /** 審査員ごとに平均0・幅1にそろえた点の、審査員の間の標準偏差 */
  spread: number
  maxScore: number
  maxJudges: string[]
  minScore: number
  minJudges: string[]
  /** 各審査員の中での順位(同点は同順位)の、いちばん良い順位・悪い順位と、その年の組数 */
  rankBest: number
  rankWorst: number
  rows: number
}

export interface StandardizedYear {
  year: number
  /** 最終決戦に進む組数(2001年は2、ほかは3) */
  n: number
  /** 実際に最終決戦へ進んだ組(1本目の合計点順) */
  actual: JudgePickCombi[]
  /** 標準化した点の上位 n 組 */
  standardized: JudgePickCombi[]
  /** 顔ぶれが変わる */
  setChanged: boolean
  /** 顔ぶれか並びが変わる */
  orderChanged: boolean
}

export interface SingleScore {
  year: number
  /** 正規名 */
  judge: string
  score: number
  name: string
  combiId: number | null
}

/** 年齢記録の1行(人物単位の極値) */
export interface AgeRecordRow {
  age: number
  member: string | null
  combi: string
  combiId: number | null
  year: number
}

export interface AgeGapRow {
  id: number
  name: string
  /** 年下メンバーが生まれた時点での年上メンバーの満年齢 */
  gapYears: number
  older: string | null
  younger: string | null
  bestRound: RoundKey
}

/** 最高到達ラウンドの記録(アマチュア・トリオ) */
export interface ReachRow {
  id: number
  name: string
  bestRound: RoundKey
  years: number[]
}

export interface JobStat {
  job: string
  bestRound: RoundKey
  count: number
  combis: { id: number; name: string; year: number }[]
}

export interface PeopleStats {
  ageRecords: {
    /** 決勝・優勝: 決勝開催日時点の厳密な満年齢 */
    final: { youngest: AgeRecordRow[]; oldest: AgeRecordRow[] }
    champion: { youngest: AgeRecordRow[]; oldest: AgeRecordRow[] }
  }
  /** サニティ範囲(10〜90歳)外として除外した人数 */
  ageExcluded: number
  ageGap: AgeGapRow[]
  amateur: ReachRow[]
  jobs: JobStat[]
  trio: ReachRow[]
}

export interface FinalsStats {
  /** 決勝1本目の全行(年の順)。*Rows・rows の添字が指す */
  roster: FinalsStatsWinner[]
  firstRoundOrderStats: OrderStat[]
  finalOrderStats: OrderStat[]
  championFirstRoundRank: ChampionRankStat[]
  formationYears: {
    champion: FormationYearStat[]
    final: FormationYearStat[]
    semifinal: FormationYearStat[]
    quarterfinal: FormationYearStat[]
    unknownFormed: { final: number; semifinal: number; quarterfinal: number }
  }
  /** 全大会・全決勝進出組の得点偏差値(偏差値降順、同点は順位共有) */
  deviationScores: DeviationScore[]
  /** 最終決戦(1本目上位2〜3組)の進出回数 */
  mostFinalRoundAppearances: FinalRoundAppearance[]
  /** 決勝(ファーストラウンド)の進出回数。全期間 */
  mostFinalAppearances: FinalAppearanceRank[]
  /** 無冠の帝王: 決勝2回以上進出かつ優勝なし */
  uncrownedKings: FinalAppearanceRank[]
  championNthFinal: ChampionNthFinal[]
  /** 何度目の準決勝で初めて決勝に届いたか。attempts = 決勝経験の無い組の n 回目の準決勝の数 */
  semifinalsBeforeFirstFinal: {
    sinceYear: number | null
    combis: number
    dist: { n: number; attempts: number; count: number; combis: FinalsStatsWinner[] }[]
  }
  revivalStats: RevivalStats
  firstRoundMargins: FirstRoundMargin[]
  /** コンビ名の文字数(NFKC・空白除去)別のエントリー/決勝進出/優勝組数 */
  nameLengthStats: {
    length: number
    entrants: number
    finalists: number
    champions: number
    finalCombis: JudgePickCombi[]
    championCombis: JudgePickCombi[]
  }[]
  agencyFinals: AgencyFinals[]
  agencyFinalsExcluded: number
  /** 決勝の連続進出(大会連続。休止の2011〜2014は飛ばして数える)。2大会以上 */
  finalStreaks: FinalStreak[]
  /** 決勝の返り咲き(2001年から)。pendingYear = 決勝進出が決まった組までで数えた進行中の年 */
  finalComebacks: { rows: ComebackRow[]; pendingYear: number | null }
  /** 隣り合う大会どうしで、前の大会の決勝進出者が次の大会も決勝に来た数 */
  repeatFinalists: { pairs: number; back: number; rows: RosterRows }
  lastYearFinalists: {
    rows: LastYearFinalist[]
    /** 比べる相手: 決勝進出の延べ組数と優勝数(全体) */
    finalists: number
    champions: number
    unknownFormed: number
  }
  /** 1本目の1人あたり平均点の上位(20件+境界の同点) */
  perJudgeTop: PerJudgeScore[]
  finalistsByYear: FinalistsYear[]
}

export interface FinalStreak {
  id: number | null
  name: string
  value: number
  start: number
  end: number
  /** 最新の決勝の年で終わっている(今年も決勝に来れば伸びる) */
  ongoing: boolean
}

export interface LastYearFinalist {
  year: number
  name: string
  combiId: number | null
  formed: number
  /** 1本目の順位(合計点から数える。同点は同順位) */
  rank: number
  finalRound: boolean
  champion: boolean
}

export interface PerJudgeScore {
  rank: number
  year: number
  name: string
  combiId: number | null
  total: number
  /** 平均に使った審査員の人数(2001年は会場票を除く7人) */
  judges: number
  perJudge: number
}

export interface FinalistsYear {
  year: number
  n: number
  /** メンバーの決勝開催日時点の満年齢の平均 */
  meanAge: number | null
  ageN: number
  /** 結成年数(大会年 − 結成年)の平均 */
  meanFormedYears: number | null
  formedN: number
  /** 出身地: 全員が関西(2府4県) / 一部 / いない / 不明 */
  kansai: { all: number; some: number; none: number; unknown: number }
  /** 吉本(公式DBの現在の所属) */
  yoshimoto: { yes: number; no: number; unknown: number }
  kansaiRows: { all: RosterRows; some: RosterRows; none: RosterRows; unknown: RosterRows }
  yoshimotoRows: { yes: RosterRows; no: RosterRows; unknown: RosterRows }
}
