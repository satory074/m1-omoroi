// 得点表がまだ無い年の決勝ページ(放送を見ながら採点する)の顔ぶれ。出すかどうかの条件は liveFinal.ts。
// 決勝ページの遅延読み込みの側(LiveFinals)と事前描画(entry-server.tsx)だけが使う。
// 下の純粋な関数は scripts/test-my-final.mjs が不変条件を確かめる(node が直接読むので import は拡張子つき)。
import { myScoreKey } from './myScores.ts'
import type { ScheduleFile, ScheduleRoundFile, ScheduleVenue, YearSummary } from './types'

/** 放送中のページの1組。キーは「あなた」の点と同じ myScoreKey で作る */
export interface LiveCombi {
  combiId: number | null
  name: string
}

/** 要約の、ある回戦に出た組(同じ組は1回だけ) */
function reachedOf(summary: YearSummary, round: 'final' | 'semifinal'): LiveCombi[] {
  const seen = new Set<string>()
  const out: LiveCombi[] = []
  for (const c of summary.reached.find((g) => g.round === round)?.combis ?? []) {
    const combi = { combiId: c.id, name: c.name }
    const key = myScoreKey(combi)
    if (seen.has(key)) continue
    seen.add(key)
    out.push(combi)
  }
  return out
}

export interface LiveLineup {
  /** 準決勝から決勝へ進んだ組(五十音順) */
  regular: LiveCombi[]
  /** 敗者復活戦の勝者が年度データに入っていれば、その組(決勝の後のシーズン更新で入る)。入るまでは null */
  revival: LiveCombi | null
  /** 敗者復活戦の出場者(「敗者復活」の行で選ぶ候補。決勝の組は入れない)。revival が決まっていれば空 */
  candidates: LiveCombi[]
}

/**
 * 放送中のページの顔ぶれ。playoff = schedule/playoff.json(敗者復活戦の会場 → 出場者の ID)。
 * 無い(日程を取れていない)ときは「準決勝に出て決勝に進まなかった組」を候補にする
 * (2026年はワイルドカードのエバースが準決勝で負けても敗者復活戦に出ないので、日程があればそれで外れる)
 */
export function liveLineup(summary: YearSummary, playoff: ScheduleRoundFile | null | undefined): LiveLineup {
  const finalists = reachedOf(summary, 'final')
  const playoffIds = playoff ? new Set(Object.values(playoff).flat()) : null
  const inPlayoff = (c: LiveCombi) => c.combiId != null && playoffIds !== null && playoffIds.has(c.combiId)
  // 決勝進出の中に敗者復活戦の出場者が居る = 敗者復活戦を勝ち上がった組(1組のときだけそう読む)
  const revivals = finalists.filter(inPlayoff)
  const revival = revivals.length === 1 ? revivals[0] : null
  const regular = revival ? finalists.filter((c) => c !== revival) : finalists
  const finalKeys = new Set(finalists.map(myScoreKey))
  const candidates = revival
    ? []
    : reachedOf(summary, 'semifinal').filter(
        (c) => !finalKeys.has(myScoreKey(c)) && (playoffIds === null || inPlayoff(c)),
      )
  return { regular, revival, candidates }
}

/** その年の決勝の会場(日程がその年のシーズンのもので、決勝の会場が1つのときだけ) */
export function finalVenue(schedule: ScheduleFile | null | undefined, year: number): ScheduleVenue | null {
  if (!schedule || schedule.year !== year) return null
  const venues = schedule.rounds.final ?? []
  return venues.length === 1 ? venues[0] : null
}
