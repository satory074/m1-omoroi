import { useState } from 'react'
import { Link } from 'react-router-dom'

import { useMeta } from '../lib/api'
import { finalsPath, yearPath } from '../lib/paths'
import { fromRoundRoster, useReveal, type RevealItem } from '../lib/reveal'
import { ROUND_LABEL } from '../lib/rounds'
import type { EntryNoCell, ReachRound, RoundStats } from '../lib/types'
import CombiLink from './CombiLink'
import HistoryTable from './HistoryTable'
import { RevealButton, RevealRow } from './RevealCount'
import Segmented from './Segmented'

// 記録・統計「大会」タブの回戦の到達(round_stats.json)。名前は combis と roster に1度だけ並び、どの一覧もその添字で持つ

const ROUNDS: readonly ReachRound[] = ['quarterfinal', 'semifinal', 'final']

const percent = (n: number, d: number) => (d ? `${((n / d) * 100).toFixed(1)}%` : '—')

/** 名前の後ろの(年)のリンク先: 準々決勝・準決勝はその年の一覧のその組、決勝は得点表があれば決勝ページ */
function useYearTo(rk: ReachRound) {
  const { data: meta } = useMeta()
  const finals = new Set(meta?.finalsYears ?? [])
  return (it: RevealItem) => {
    const year = it.year as number
    if (rk === 'final' && finals.has(year)) return finalsPath(year)
    return yearPath(year, `?round=${rk}${it.combiId != null ? `&focus=${it.combiId}` : ''}`)
  }
}

export default function RoundStats({ rs }: { rs: RoundStats }) {
  return (
    <>
      <h2 className="stats-group">回戦の顔ぶれ</h2>
      <ReachBreakdownSection rs={rs} />
      <EntryNoSection rs={rs} />
      <EntryQuintileSection rs={rs} />
    </>
  )
}

const GROUPS = [
  { key: 'first', label: '初' },
  { key: 'again', label: '連続' },
  { key: 'back', label: '返り咲き' },
] as const

/** 準々決勝・準決勝・決勝に進んだ組を、初・連続(前の大会にも進出)・返り咲きに分けた年ごとの数 */
function ReachBreakdownSection({ rs }: { rs: RoundStats }) {
  const [rk, setRk] = useState<ReachRound>('semifinal')
  const reveal = useReveal()
  const bd = rs.breakdown[rk]
  const rows = [...bd.rows].reverse()
  const label = ROUND_LABEL[rk]
  const names = (rows: number[]) => fromRoundRoster(rs, rows, false)
  return (
    <section>
      <h3 className="section-title">初進出・連続・返り咲き</h3>
      <p className="section-note">
        その年に{label}(かそれより先)へ進んだ組を、初めて進んだ組・前の大会にも進んだ組(連続)・それ以外(返り咲き)に分けた数です。
        2011〜2014年は大会が無いので、2010年と2015年は続けて数えます。数字を押すと、その組が出ます。
      </p>
      <div className="stats-switch">
        <Segmented
          label="回戦"
          options={ROUNDS.map((r) => ({ value: r, label: ROUND_LABEL[r] }))}
          value={rk}
          onChange={setRk}
        />
      </div>
      <HistoryTable caption={`${label}の初進出・連続・返り咲き`}>
        <thead>
          <tr>
            <th scope="col">年</th>
            <th scope="col">{label}</th>
            {GROUPS.map((g) => (
              <th key={g.key} scope="col">
                {g.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const row = `${rk}-${r.year}`
            return [
              <tr key={row}>
                <td className="year">
                  <Link to={yearPath(r.year, `?round=${rk}`)}>{r.year}</Link>
                </td>
                <td className="no">
                  <RevealButton reveal={reveal} row={row} col="n" label={`${r.year}年の${label}`} count={r.n} />
                </td>
                {GROUPS.map((g) => (
                  <td key={g.key} className="no">
                    <RevealButton
                      reveal={reveal}
                      row={row}
                      col={g.key}
                      label={`${r.year}年の${label} ${g.label}`}
                      count={r[g.key]}
                    />
                  </td>
                ))}
              </tr>,
              <RevealRow
                key={`${row}-names`}
                reveal={reveal}
                row={row}
                colSpan={5}
                content={(col) => {
                  if (col === 'n') {
                    const items = names([...r.firstRows, ...r.againRows, ...r.backRows]).sort((a, b) =>
                      a.name.localeCompare(b.name, 'ja'),
                    )
                    return { title: `${r.year}年の${label}`, items }
                  }
                  const g = GROUPS.find((x) => x.key === col)
                  if (!g) return null
                  return { title: `${r.year}年の${label} ${g.label}`, items: names(r[`${g.key}Rows`]) }
                }}
              />,
            ]
          })}
        </tbody>
      </HistoryTable>
      <p className="legend">
        初進出かどうかは{bd.historyFrom}年からの記録で決めています
        {rk === 'quarterfinal'
          ? '(2010年は旧M-1で唯一準々決勝のあった年。表は2015年から)'
          : '(表は2002年から)'}
        。2001〜2010年の組で公式のコンビ情報と名前で結び付けられない組は、同じ表記の組を同じ組として数えます。
        {rk === 'final' && rs.pendingYear != null && rows[0]?.year === rs.pendingYear &&
          ` ${rs.pendingYear}年は大会の途中なので、決勝進出が決まった組までです。`}
      </p>
    </section>
  )
}

/** エントリーNo.(申し込み順の番号)の最大で準々決勝・準決勝・決勝へ進んだ組 */
function EntryNoSection({ rs }: { rs: RoundStats }) {
  const { rows, record } = rs.entryNo
  const combi = (c: EntryNoCell) => rs.combis[rs.roster[c.row][1]]
  const cell = (rk: ReachRound, c: EntryNoCell | undefined) => {
    if (!c) return <td key={rk}>—</td>
    const [id, name] = combi(c)
    return (
      <td key={rk}>
        {c.no.toLocaleString('ja-JP')} <CombiLink id={id}>{name}</CombiLink>
      </td>
    )
  }
  return (
    <section>
      <h3 className="section-title">エントリーNo. の記録</h3>
      <p className="section-note">
        エントリーNo. は申し込みの順に付く番号です(公式のコンビ情報がある2015年以降)。その回戦かそれより先に進んだ組のうち、最も大きいNo. の組です。
      </p>
      <HistoryTable caption="勝ち上がった組の最大のエントリーNo.(歴代)">
        <thead>
          <tr>
            <th scope="col">回戦</th>
            <th scope="col">No.</th>
            <th scope="col" className="sticky-name">
              コンビ
            </th>
            <th scope="col">年</th>
          </tr>
        </thead>
        <tbody>
          {ROUNDS.map((rk) => {
            const r = record[rk]
            if (!r) return null
            const [id, name] = combi(r)
            return (
              <tr key={rk}>
                <th scope="row">{rk === 'final' ? '決勝' : `${ROUND_LABEL[rk]}以上`}</th>
                <td className="no">{r.no.toLocaleString('ja-JP')}</td>
                <td className="sticky-name">
                  <CombiLink id={id}>{name}</CombiLink>
                </td>
                <td className="year">
                  <Link to={yearPath(r.year)}>{r.year}</Link>
                </td>
              </tr>
            )
          })}
        </tbody>
      </HistoryTable>
      <HistoryTable caption="年ごとの、勝ち上がった組の最大のエントリーNo.">
        <thead>
          <tr>
            <th scope="col">年</th>
            <th scope="col">エントリー</th>
            <th scope="col">最後のNo.</th>
            {ROUNDS.map((rk) => (
              <th key={rk} scope="col">
                {ROUND_LABEL[rk]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[...rows].reverse().map((r) => (
            <tr key={r.year}>
              <td className="year">
                <Link to={yearPath(r.year)}>{r.year}</Link>
              </td>
              <td className="no">{r.entries.toLocaleString('ja-JP')}</td>
              <td className="no">{r.lastNo.toLocaleString('ja-JP')}</td>
              {ROUNDS.map((rk) => cell(rk, r[rk]))}
            </tr>
          ))}
        </tbody>
      </HistoryTable>
      <p className="legend">「最後のNo.」はその年の最も大きいNo.。欠番があるので、エントリー数とは一致しません。</p>
    </section>
  )
}

const QUINT_LABEL = ['最も早い5分の1', '2番目に早い5分の1', '真ん中の5分の1', '2番目に遅い5分の1', '最も遅い5分の1']

/** その年のエントリーNo. の順で5等分し、それぞれ何組が勝ち上がったか */
function EntryQuintileSection({ rs }: { rs: RoundStats }) {
  const reveal = useReveal()
  const { years, rows } = rs.entryQuintiles
  const yearTo = {
    quarterfinal: useYearTo('quarterfinal'),
    semifinal: useYearTo('semifinal'),
    final: useYearTo('final'),
  }
  if (years.length === 0) return null
  const span = `${years[0]}〜${years[years.length - 1]}年`
  const head = rows[0]
  const tail = rows[rows.length - 1]
  return (
    <section>
      <h3 className="section-title">エントリーの早さ別の勝ち上がり</h3>
      <p className="section-note">
        各年のエントリーをNo. の順に5等分し({span}の合計)、それぞれ何組が準々決勝・準決勝・決勝(かそれより先)へ進んだかです。
        率 = 進んだ組数 ÷ その5分の1の全エントリー(欠席の組も含む)。数字を押すと、その組が出ます。
      </p>
      <HistoryTable caption={`エントリーの早さ別の勝ち上がり(${span})`}>
        <thead>
          <tr>
            <th scope="col">エントリーの早さ</th>
            <th scope="col">組数</th>
            <th scope="col">欠席だけ・結果なし</th>
            {ROUNDS.map((rk) => (
              <th key={rk} scope="col">
                {rk === 'final' ? '決勝' : `${ROUND_LABEL[rk]}以上`}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((q) => {
            const row = `q${q.q}`
            const label = QUINT_LABEL[q.q - 1]
            return [
              <tr key={row}>
                <th scope="row">{label}</th>
                <td className="no">{q.entries.toLocaleString('ja-JP')}</td>
                <td className="no">
                  {percent(q.notPlayed, q.entries)} <small>({q.notPlayed.toLocaleString('ja-JP')})</small>
                </td>
                {ROUNDS.map((rk) => (
                  <td key={rk} className="no">
                    {percent(q.reached[rk], q.entries)}{' '}
                    <small>
                      (
                      <RevealButton
                        reveal={reveal}
                        row={row}
                        col={rk}
                        label={`エントリーが${label}で${rk === 'final' ? '決勝' : `${ROUND_LABEL[rk]}以上`}`}
                        count={q.reached[rk]}
                      />
                      )
                    </small>
                  </td>
                ))}
              </tr>,
              <RevealRow
                key={`${row}-names`}
                reveal={reveal}
                row={row}
                colSpan={6}
                content={(col) => {
                  const rk = ROUNDS.find((r) => r === col)
                  if (!rk) return null
                  return {
                    title: `エントリーが${label}で${rk === 'final' ? '決勝' : `${ROUND_LABEL[rk]}以上`}`,
                    items: fromRoundRoster(rs, q.rows[rk], true),
                    yearTo: yearTo[rk],
                  }
                }}
              />,
            ]
          })}
        </tbody>
      </HistoryTable>
      <p className="legend">
        遅い組ほど欠席だけ・結果なしの組が多く(最も遅い5分の1は{percent(tail.notPlayed, tail.entries)}、最も早い5分の1は
        {percent(head.notPlayed, head.entries)})、アマチュアや即席のユニットが多いことも考えられます。早く申し込むと有利、という意味ではありません。
        {rs.pendingYear != null &&
          years.includes(rs.pendingYear) &&
          ` ${rs.pendingYear}年は大会の途中なので、決勝は決まった組までです。`}
      </p>
    </section>
  )
}
