// 決勝の得点表がまだ無い年の決勝ページ(放送を見ながら「あなた」の点と最終決戦の1票を入れるページ)。
// 出すかどうかの条件はここだけで決める。事前描画(entry-server.tsx)・/finals/ の転送(LatestRedirect と
// prerender.mjs)・画面(FinalsPage・年度ページのリンク)が同じ関数を使うので、リンク先の HTML が無い・HTML と画面が
// 食い違う、が起きない。
// データは新しく作らず、すでに配信しているものから組み立てる:
//   決勝の顔ぶれ … 年度の要約(years/{年}.summary.json)の reached の final(id・名前・五十音順)
//   敗者復活戦の出場者 … 要約の semifinal のうち、公式日程の schedule/playoff.json に居る組
//   日付・会場・審査員 … schedule.json の決勝の会場(審査員は overrides/announced_judges.json から build が足したもの)
// 決勝の後に得点表 finals/{年}.json が入ると meta.finalsYears にその年が入り、普通の決勝ページに戻る。
// 最初に読む JS(年度ページ・転送)にも入るので、ここには条件だけを置く(顔ぶれの組み立ては liveLineup.ts。
// 決勝ページの遅延読み込みの側にだけ入る)。
import type { MetaFile, YearSummary } from './types'

/**
 * 決勝の得点表を待っている年(最新の年に得点表が無ければその年)。要約を読むかどうかを決めるのに使う。
 * 最新の年に得点表があれば null(放送中のページは無い)
 */
export function liveFinalCandidate(meta: MetaFile): number | null {
  return meta.finalsYears.includes(meta.latestYear) ? null : meta.latestYear
}

/** year の決勝ページを「放送中に採点するページ」として出すか。最新の年で、得点表が無く、決勝進出が決まっている */
export function isLiveFinalYear(meta: MetaFile, year: number, summary: YearSummary | null | undefined): boolean {
  return (
    year === liveFinalCandidate(meta) &&
    summary != null &&
    summary.year === year &&
    summary.reached.some((g) => g.round === 'final' && g.combis.length > 0)
  )
}

/** ヘッダーの「決勝」(/finals/)の行き先の年。放送中のページがあればその年、無ければ得点表のある最後の年 */
export function finalsLandingYear(meta: MetaFile, summary: YearSummary | null | undefined): number | undefined {
  const candidate = liveFinalCandidate(meta)
  if (candidate !== null && isLiveFinalYear(meta, candidate, summary)) return candidate
  return meta.finalsYears.at(-1)
}
