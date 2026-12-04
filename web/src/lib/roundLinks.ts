import { useMeta } from './api'
import { finalsPath, yearPath } from './paths'
import type { RevealItem } from './reveal'
import type { RoundKey } from './types'

/**
 * 記録・統計の「押すと出る名前」の(年)のリンク先。準々決勝・準決勝などはその年の一覧のその組
 * (`?round=&focus=`)、決勝は得点表があれば決勝ページ、まだ無ければ年度一覧の決勝
 */
export function useRoundYearTo(rk: RoundKey) {
  const { data: meta } = useMeta()
  const finals = new Set(meta?.finalsYears ?? [])
  return (it: RevealItem) => {
    const year = it.year as number
    if (rk === 'final' && finals.has(year)) return finalsPath(year)
    return yearPath(year, `?round=${rk}${it.combiId != null ? `&focus=${it.combiId}` : ''}`)
  }
}
