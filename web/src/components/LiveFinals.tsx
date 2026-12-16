import { useMemo, useState } from 'react'

import { finalVenue, liveLineup, type LiveCombi } from '../lib/liveLineup'
import { MAX_ADVANCED, chooseRevival, keepShown, toggleAdvanced, toggleVote } from '../lib/myFinal'
import type { MyFinal } from '../lib/myFinal'
import { myScoreKey } from '../lib/myScores'
import { competitionRanksOf } from '../lib/rank'
import type { ScheduleFile, ScheduleRoundFile, YearSummary } from '../lib/types'
import { useMyFinal } from '../lib/useMyFinal'
import { useMyScores } from '../lib/useMyScores'
import CombiLink from './CombiLink'
import { VoteButton } from './MyFinalVote'
import MyScoreInput from './MyScoreInput'
import TableRegion from './TableRegion'

interface Props {
  year: number
  summary: YearSummary
  /** 日付・会場・審査員(無ければ出さない) */
  schedule: ScheduleFile | null | undefined
  /** 敗者復活戦の出場者(schedule/playoff.json) */
  playoff: ScheduleRoundFile | null | undefined
}

interface Row {
  /** 敗者復活の行でまだ選んでいなければ null */
  combi: LiveCombi | null
  revival: boolean
}

/** "2026-12-20" と曜日 → "12月20日(日)"。日付の文字列だけで作る(実行環境の時刻帯に左右されない) */
function formatDate(date: string, wd: string | null): string {
  const [, m, d] = date.split('-').map(Number)
  return `${m}月${d}日${wd ? `(${wd})` : ''}`
}

/**
 * 決勝の得点表がまだ無い年の決勝ページの中身(lib/liveFinal.ts)。放送を見ながら、1本目に「あなた」の点を入れ、
 * 最終決戦に進んだ組に印を付けて1票を入れる。点は得点表と同じキー(m1:my-scores:{年} の #{combiId})、
 * 1票と印は m1:my-final:{年} に保存するので、決勝の後に得点表が入るとそのまま得点表の「あなた」の列と
 * 最終決戦の一覧に出る。端末ごとの値は hydrate の後に読む(HTML は未入力の形)
 */
export default function LiveFinals({ year, summary, schedule, playoff }: Props) {
  const venue = finalVenue(schedule, year)
  const lineup = useMemo(() => liveLineup(summary, playoff), [summary, playoff])
  const { myFinal: stored, update } = useMyFinal(year)
  // validKeys を渡さない: 敗者復活の選び直しなどで、いま表に出ていない組の点を読み捨てて消さないため
  const { myScores, setScore, removeScore, clearAll, inputRef, onKeyDown } = useMyScores(year)
  const [sortMine, setSortMine] = useState<'desc' | 'asc' | null>(null)

  // 敗者復活の行: 年度データに勝者が入っていればその組(選ぶ欄は出さない)、まだなら選んだ組(候補に居るときだけ)
  const chosen = lineup.revival ? null : (lineup.candidates.find((c) => myScoreKey(c) === stored.revival) ?? null)
  const hasRevivalRow = lineup.revival !== null || lineup.candidates.length > 0
  const rows: Row[] = [
    ...lineup.regular.map((combi) => ({ combi, revival: false })),
    ...(hasRevivalRow ? [{ combi: lineup.revival ?? chosen, revival: true }] : []),
  ]
  const shownKeys = new Set(rows.flatMap((r) => (r.combi ? [myScoreKey(r.combi)] : [])))
  // 表に無い組の印・1票は数えない(上限の3組を食わないように)。保存するときも同じ形にそろえる
  const myFinal = keepShown(stored, shownKeys)
  const advanced = new Set(myFinal.advanced)
  const updateShown = (fn: (cur: MyFinal) => MyFinal) => update((cur) => fn(keepShown(cur, shownKeys)))

  const mine = rows.map((r) => (r.combi ? myScores[myScoreKey(r.combi)] : undefined))
  const ranks = competitionRanksOf(mine)
  const filled = mine.filter((v) => typeof v === 'number').length
  const scorable = rows.filter((r) => r.combi).length
  // 並びは固定(打つたびに行が動かないように)。Enter もこの順で下の組へ。「あなた」の見出しで点の順に並べ替える
  const entryOrder = rows.map((_, i) => i)
  const displayOrder =
    sortMine === null
      ? entryOrder
      : [...entryOrder].sort((a, b) => {
          const va = mine[a] ?? -Infinity
          const vb = mine[b] ?? -Infinity
          const d = va === vb ? 0 : (va - vb) * (sortMine === 'desc' ? -1 : 1)
          return d !== 0 ? d : a - b
        })
  const finalists = rows.flatMap((r) => (r.combi && advanced.has(myScoreKey(r.combi)) ? [r.combi] : []))
  const voted = finalists.find((c) => myScoreKey(c) === myFinal.vote) ?? null

  function onChooseRevival(next: string | undefined) {
    const prev = stored.revival
    update((cur) => chooseRevival(cur, next))
    // 前に選んだ組の点は消す(選び直した後に、表に出ない組の点が残らないように)
    if (prev && prev !== next) removeScore(prev)
  }

  return (
    <>
      {venue && (
        <p className="finals-live-venue">
          <span>
            {formatDate(venue.date, venue.wd)}
            {venue.place ? ` ${venue.place}` : ''}
          </span>
          {venue.judges && venue.judges.length > 0 && <span>審査員 {venue.judges.join('・')}</span>}
        </p>
      )}
      <p className="finals-live-note">
        得点表は決勝の後に載せます。それまでは放送を見ながら、あなたの点と最終決戦の1票をこのブラウザに記録できます。
      </p>

      <h2 className="finals-sub-heading">1本目(ファーストラウンド) あなたの採点</h2>
      <details className="note finals-help">
        <summary>
          <span className="note-label">使い方</span>
        </summary>
        <ul>
          <li>各組に 0〜100 の点を入れます。↑↓で1点ずつ、Enter で下の組へ、Esc でその組を消します。点の横の (N) は、あなたの点の中での順位です。</li>
          <li>敗者復活戦を勝ち上がった組は、発表されたら「敗者復活」の行で選んでください。選び直すと、前の組に入れた点は消えます。</li>
          <li>最終決戦に進んだ組({MAX_ADVANCED}組)に印を付けると、下の「最終決戦」で1票を入れられます。</li>
          <li>
            点と1票はこの端末のブラウザにだけ残ります(サーバーには送りません)。決勝の後に得点表が入ると、入れた点は「あなた」の列に、1票は最終決戦の一覧に出て、審査員との一致率もわかります。
          </li>
        </ul>
      </details>
      <div className="finals-controls">
        <div className="finals-controls-group">
          <span className="finals-count finals-my-count">
            あなたの採点 {filled}/{scorable}組
          </span>
          <button type="button" className="button button-small" onClick={clearAll} disabled={filled === 0}>
            あなたの採点を消す
          </button>
        </div>
      </div>
      <TableRegion caption={`${year}年 決勝 1本目 あなたの採点`} captionHidden className="finals-table finals-live-table">
        <thead>
          <tr>
            <th scope="col" className="ft-name-col">
              コンビ
            </th>
            <th
              scope="col"
              aria-sort={sortMine === null ? undefined : sortMine === 'asc' ? 'ascending' : 'descending'}
              className="ft-judge ft-you"
            >
              <button
                type="button"
                className="th-sort"
                onClick={() => setSortMine((s) => (s === null ? 'desc' : s === 'desc' ? 'asc' : null))}
              >
                <span className="ft-judge-name">あなた</span>
                <span aria-hidden="true">{sortMine === 'desc' ? '▼' : sortMine === 'asc' ? '▲' : ''}</span>
              </button>
            </th>
            <th scope="col" className="ft-live-final-col">
              最終決戦
            </th>
          </tr>
        </thead>
        <tbody>
          {displayOrder.map((i) => {
            const { combi, revival } = rows[i]
            const key = combi ? myScoreKey(combi) : null
            const my = mine[i]
            const isAdvanced = key !== null && advanced.has(key)
            return (
              <tr key={revival ? 'revival' : key} className={isAdvanced ? 'is-finalist' : undefined}>
                <th scope="row">
                  <div className="ft-rowhead">
                    <span className="ft-name">
                      {revival && !lineup.revival ? (
                        <select
                          className="finals-live-select"
                          value={key ?? ''}
                          onChange={(e) => onChooseRevival(e.target.value || undefined)}
                          aria-label="敗者復活戦を勝ち上がった組"
                        >
                          <option value="">敗者復活の組を選ぶ</option>
                          {lineup.candidates.map((c) => (
                            <option key={myScoreKey(c)} value={myScoreKey(c)}>
                              {c.name}
                            </option>
                          ))}
                        </select>
                      ) : (
                        combi && <CombiLink id={combi.combiId}>{combi.name}</CombiLink>
                      )}
                      <span className="ft-tags">
                        {isAdvanced && <span className="chip chip-finalist">最終決戦</span>}
                        {revival && <span className="chip chip-revival">敗者復活</span>}
                      </span>
                    </span>
                  </div>
                </th>
                {combi && key ? (
                  // 得点表と同じ2階調(90点以上=金)
                  <td className={`ft-score ft-my${typeof my === 'number' ? (my >= 90 ? ' gold' : '') : ' is-empty'}`}>
                    <MyScoreInput
                      name={combi.name}
                      value={my}
                      inputRef={inputRef(i)}
                      onChange={(raw) => setScore(key, raw)}
                      onKeyDown={(e) => onKeyDown(e, key, i, entryOrder)}
                    />
                    {typeof my === 'number' && <span className="ft-rank-in">({ranks[i]})</span>}
                  </td>
                ) : (
                  <td />
                )}
                <td className="ft-live-final">
                  {combi && key && (
                    <label className="ft-check">
                      <input
                        type="checkbox"
                        checked={isAdvanced}
                        disabled={!isAdvanced && advanced.size >= MAX_ADVANCED}
                        onChange={() => updateShown((cur) => toggleAdvanced(cur, key))}
                      />
                      <span className="sr-only">{combi.name}は最終決戦に進んだ</span>
                    </label>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </TableRegion>

      <h2 className="finals-sub-heading">最終決戦 あなたの1票</h2>
      {finalists.length === 0 ? (
        <p className="finals-my-vote">
          上の表の「最終決戦」の欄で、最終決戦に進んだ組に印を付けると、ここで1票を入れられます。
        </p>
      ) : (
        <>
          <ol className="finals-votes finals-live-votes">
            {finalists.map((c) => (
              <li key={myScoreKey(c)}>
                <span className="finals-votes-name">
                  <CombiLink id={c.combiId}>{c.name}</CombiLink>
                </span>
                <VoteButton
                  name={c.name}
                  pressed={voted === c}
                  onToggle={() => updateShown((cur) => toggleVote(cur, myScoreKey(c)))}
                />
              </li>
            ))}
          </ol>
          <p className="finals-my-vote" aria-live="polite">
            {voted ? (
              <>
                あなたの1票は <strong>{voted.name}</strong>
                。決勝の後に得点表が入ると、同じ組に入れた審査員と、優勝した組と同じだったかがわかります。
              </>
            ) : (
              'どの組に1票を入れますか。'
            )}
          </p>
        </>
      )}
    </>
  )
}
