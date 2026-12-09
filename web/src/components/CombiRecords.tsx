import { useState } from 'react'
import { Link } from 'react-router-dom'

import { sliceWithTies } from '../lib/rank'
import { RESULT_DISPLAY, ROUND_LABEL } from '../lib/rounds'
import type { LastYearEntrants, Rankings, ReachRankRow } from '../lib/types'
import BestChip from './BestChip'
import CombiLink from './CombiLink'
import HistoryTable from './HistoryTable'
import { RankTable, type RankRow } from './RankTable'
import Segmented from './Segmented'
import { yearPath } from '../lib/paths'

const SHOWN = 15 // 各ランキングの表示件数(境界の同点はすべて表示)

/**
 * 最新の年がラストイヤー(出場資格の最後の年)の組と、その年にどこまで進んだか。
 * シーズン中に「ラストイヤーの組がどこまで残っているか」を見るためのもの。回戦のセルは年度一覧のその組の行へ飛ぶ
 */
function LastYearSection({ ly }: { ly: LastYearEntrants | null }) {
  if (!ly || ly.combis.length === 0) return null
  return (
    <>
      <h2 className="section-title">{ly.year}年がラストイヤーの組</h2>
      <p className="section-note">
        結成{ly.formed}年の組は、{ly.year}年が出場資格(結成{ly.limit}年以内)の最後の年です。{ly.year}年にエントリーした
        {ly.combis.length}組が、今年どこまで進んだかを、進んだ回戦の深い順に並べています。
      </p>
      <HistoryTable caption={`${ly.year}年がラストイヤーの組`}>
        <thead>
          <tr>
            <th scope="col" className="sticky-name">
              コンビ
            </th>
            <th scope="col">{ly.year}年</th>
            <th scope="col">通算の最高</th>
          </tr>
        </thead>
        <tbody>
          {ly.combis.map((c) => (
            <tr key={c.id}>
              <td className="sticky-name">
                <CombiLink id={c.id}>{c.name}</CombiLink>
              </td>
              <td>
                {c.round ? (
                  <Link className="cell-target" to={yearPath(ly.year, `?round=${c.round}&focus=${c.id}`)}>
                    {ROUND_LABEL[c.round]}
                    {c.result && RESULT_DISPLAY[c.result].label && ` ${RESULT_DISPLAY[c.result].label}`}
                  </Link>
                ) : (
                  '結果待ち'
                )}
              </td>
              <td>
                <BestChip level={c.best} />
              </td>
            </tr>
          ))}
        </tbody>
      </HistoryTable>
    </>
  )
}

type ReachOrder = 'count' | 'streak'
const REACH_ORDERS = [
  { value: 'count', label: '回数順' },
  { value: 'streak', label: '連続順' },
] as const

/**
 * 回戦の最多進出と最長連続の表。「回数順」と「連続順」を切り替える。
 * 順位はビルドが全組の中で付けたもの(rank / streakRank)。最初は回数順で、事前描画の HTML と同じ
 */
function ReachTable({ title, note, rows, known }: { title: string; note: string; rows: ReachRankRow[]; known: number | null | undefined }) {
  const [order, setOrder] = useState<ReachOrder>('count')
  const byStreak = order === 'streak'
  const shown = rows
    .filter((r) => (byStreak ? r.streakRank : r.rank) <= SHOWN)
    .sort((a, b) =>
      byStreak ? b.streak - a.streak || b.value - a.value || a.name.localeCompare(b.name, 'ja') : b.value - a.value || b.streak - a.streak || a.name.localeCompare(b.name, 'ja'),
    )
  return (
    <section>
      <h2 className="section-title">{title}</h2>
      <p className="section-note">{note}</p>
      <div className="stats-switch">
        <Segmented label={`${title}の並び`} options={REACH_ORDERS} value={order} onChange={setOrder} />
      </div>
      <HistoryTable caption={`${title}(${byStreak ? '連続順' : '回数順'})`}>
        <thead>
          <tr>
            <th scope="col">順位</th>
            <th scope="col" className="sticky-name">
              コンビ
            </th>
            <th scope="col" aria-sort={byStreak ? undefined : 'descending'}>
              回数
            </th>
            <th scope="col" aria-sort={byStreak ? 'descending' : undefined}>
              最長連続
            </th>
            <th scope="col">継続中</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.id}>
              <td className="no">{byStreak ? r.streakRank : r.rank}</td>
              <td className="sticky-name">
                <CombiLink id={r.id}>{r.name}</CombiLink>
              </td>
              <td className="no">{r.value}回</td>
              <td className="no">
                {r.streak}年 <small>{r.streak > 1 ? `${r.from}〜${r.to}` : r.from}</small>
              </td>
              <td>{r.ongoing ? '継続中' : ''}</td>
            </tr>
          ))}
        </tbody>
      </HistoryTable>
      <p className="legend">
        「継続中」は{known ?? '最新'}年まで続いている連続です。
      </p>
    </section>
  )
}

/** 記録・統計「コンビ」タブ: 公式コンビ情報(2015年以降)の通算記録(rankings.json) */
export default function CombiRecords({ data }: { data: Rankings }) {
  const reach = [
    {
      key: 'third',
      title: '3回戦 最多進出・連続進出',
      note: '3回戦かそれより先に進んだ回数と、続けて進んだ年数(勝ち上がりは問わない。2015年以降)。3回戦の無かった2020年は準々決勝に進んだ組を数えます。',
      rows: data.mostThirds,
    },
    {
      key: 'quarterfinal',
      title: '準々決勝 最多進出・連続進出',
      note: '準々決勝かそれより先に進んだ回数と、続けて進んだ年数(勝ち上がりは問わない。2015年以降)',
      rows: data.mostQuarterfinals,
    },
    {
      key: 'semifinal',
      title: '準決勝 最多進出・連続進出',
      note: '準決勝かそれより先に進んだ回数と、続けて進んだ年数(勝ち上がりは問わない。2015年以降)',
      rows: data.mostSemifinals,
    },
  ] as const
  const sections: { key: string; title: string; unit: string; note?: string; items: RankRow[] }[] = [
    {
      key: 'semifinalComebacks',
      title: '準決勝 返り咲き',
      unit: '大会ぶり',
      note: '前に準決勝へ進んでから、最も間を空けて準決勝に戻った組(1組1回。2001年から)。2011〜2014年は大会が無いので数えません。',
      items: data.semifinalComebacks.map((c) => ({
        id: c.id,
        name: c.name,
        value: c.value,
        detail: `${c.from}→${c.to}年(${c.span}年ぶり)`,
      })),
    },
    {
      key: 'mostSemifinalFails',
      title: '準決勝 最多敗退',
      unit: '回',
      note: 'あと一歩の悲運ランキング（2015年以降）',
      items: data.mostSemifinalFails,
    },
  ]
  return (
    <>
      <LastYearSection ly={data.lastYearEntrants} />
      {reach.map((r) => (
        <ReachTable key={r.key} title={r.title} note={r.note} rows={r.rows} known={data.reachKnown[r.key]} />
      ))}
      <div className="rank-grid">
        {sections.map((s) => (
          <section key={s.key} className="rank-section">
            <h2 className="section-title">{s.title}</h2>
            {s.note && <p className="section-note">{s.note}</p>}
            <RankTable items={sliceWithTies(s.items, SHOWN, (it) => it.value)} unit={s.unit} />
          </section>
        ))}
      </div>
    </>
  )
}
