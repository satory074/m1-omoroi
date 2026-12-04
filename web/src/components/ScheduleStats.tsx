import { Fragment } from 'react'
import { Link } from 'react-router-dom'

import { yearPath } from '../lib/paths'
import { fromRoundRoster, useReveal, type RevealItem } from '../lib/reveal'
import { useRoundYearTo } from '../lib/roundLinks'
import type { RoundStats, ScheduleBucket } from '../lib/types'
import HistoryTable from './HistoryTable'
import { RevealButton, RevealRow } from './RevealCount'

// 記録・統計「大会」タブの準決勝の出番順・ブロックと、準々決勝の会場・出番(round_stats.json の schedule)。
// 数えるのは審査で選ばれた組だけ(決勝進出 = 準決勝の通過、準決勝進出 = 準々決勝の通過でワイルドカードを除く)

const percent = (n: number, d: number) => (d ? `${((n / d) * 100).toFixed(1)}%` : '—')

const sum = (bs: { n: number; next: number }[]) =>
  bs.reduce((a, b) => ({ n: a.n + b.n, next: a.next + b.next }), { n: 0, next: 0 })

const span = (ys: number[]) => (ys.length ? `${ys[0]}〜${ys[ys.length - 1]}年` : '')

/** 行ごとに「出場」と「その先へ進んだ組」の数(押すと名前)と率を並べる表 */
function BucketTable({
  rs,
  caption,
  rowHead,
  nextHead,
  rows,
  yearTo,
  nextYearTo,
}: {
  rs: RoundStats
  caption: string
  rowHead: string
  nextHead: string
  rows: { label: string; b: ScheduleBucket }[]
  yearTo: (it: RevealItem) => string
  nextYearTo: (it: RevealItem) => string
}) {
  const reveal = useReveal()
  return (
    <HistoryTable caption={caption}>
      <thead>
        <tr>
          <th scope="col">{rowHead}</th>
          <th scope="col">出場</th>
          <th scope="col">{nextHead}</th>
          <th scope="col">率</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ label, b }) => (
          <Fragment key={b.key}>
            <tr>
              <th scope="row">{label}</th>
              <td className="no">
                <RevealButton reveal={reveal} row={b.key} col="n" label={`${label}の出場`} count={b.n} />
              </td>
              <td className="no">
                <RevealButton reveal={reveal} row={b.key} col="next" label={`${label}で${nextHead}`} count={b.next} />
              </td>
              <td className="no">{percent(b.next, b.n)}</td>
            </tr>
            <RevealRow
              reveal={reveal}
              row={b.key}
              colSpan={4}
              content={(col) =>
                col === 'n'
                  ? { title: `${label}の出場`, items: fromRoundRoster(rs, b.rows, true), yearTo }
                  : col === 'next'
                    ? { title: `${label}で${nextHead}`, items: fromRoundRoster(rs, b.nextRows, true), yearTo: nextYearTo }
                    : null
              }
            />
          </Fragment>
        ))}
      </tbody>
    </HistoryTable>
  )
}

const QF_ORDER_LABEL: Record<string, string> = {
  top: 'トップバッター',
  q1: '序盤(1/4)',
  q2: '前半(2/4)',
  q3: '後半(3/4)',
  q4: '終盤(4/4)',
  tori: 'トリ',
}

export default function ScheduleStats({ rs }: { rs: RoundStats }) {
  const sch = rs.schedule
  const semiTo = useRoundYearTo('semifinal')
  const finalTo = useRoundYearTo('final')
  const quarterTo = useRoundYearTo('quarterfinal')
  if (!sch || (sch.years.semifinal.length === 0 && sch.years.quarterfinal.length === 0)) return null
  const sfAll = sum(sch.semifinalOrder)
  const qfAll = sum(sch.quarterfinalOrder.filter((b) => b.key.startsWith('q')))
  const wc = sch.semifinalWildcard
  return (
    <>
      <h2 className="stats-group">出番と会場</h2>
      <p className="page-lede">
        公式サイトの日程(準々決勝・準決勝の出場者は出番の順に並んでいます)から集計しました。数えるのは審査で選ばれた組だけです。
        決勝進出は準決勝の通過で、敗者復活戦の勝者は入れていません。準決勝進出は準々決勝の通過で、ワイルドカード(投票)の勝者は入れていません。
        出番は抽選とは限らないので(実力のある組を後ろに置く、など)、ここで差があっても出番そのものの有利・不利とは言い切れません。
      </p>

      {sch.years.semifinal.length > 0 && (
        <section>
          <h3 className="section-title">準決勝の出番順と決勝進出</h3>
          <p className="section-note">
            {span(sch.years.semifinal)}の準決勝で、何番目に出た組が決勝に進んだか。全体では{sfAll.n}組中{sfAll.next}組(
            {percent(sfAll.next, sfAll.n)})です。ワイルドカードの勝者は2017年から準決勝の1番手と決まっているので、出番の行から外して最後の行にまとめました(1番手の行は2015・2016年だけ)。
          </p>
          <BucketTable
            rs={rs}
            caption={`準決勝の出番順と決勝進出(${span(sch.years.semifinal)})`}
            rowHead="出番"
            nextHead="決勝進出"
            rows={[
              ...sch.semifinalOrder.map((b) => ({ label: `${b.key}番目`, b })),
              { label: 'ワイルドカード', b: wc },
            ]}
            yearTo={semiTo}
            nextYearTo={finalTo}
          />

          <h3 className="section-title">準決勝のブロックと決勝進出</h3>
          <p className="section-note">
            準決勝は出番の順にA〜Dのブロックに分かれます(ブロックごとに出場者がまとめて入れ替わる)。ワイルドカードの勝者は入れていません。
          </p>
          <BucketTable
            rs={rs}
            caption={`準決勝のブロックと決勝進出(${span(sch.years.semifinal)})`}
            rowHead="ブロック"
            nextHead="決勝進出"
            rows={sch.semifinalBlocks.map((b) => ({ label: `${b.key}ブロック`, b }))}
            yearTo={semiTo}
            nextYearTo={finalTo}
          />
        </section>
      )}

      {sch.years.quarterfinal.length > 0 && (
        <section>
          <h3 className="section-title">準々決勝の出番と準決勝進出</h3>
          <p className="section-note">
            {span(sch.years.quarterfinal)}の準々決勝で、その日の出番を4つに等分し、それぞれ何組が準決勝に進んだか。全体では{qfAll.n}組中
            {qfAll.next}組({percent(qfAll.next, qfAll.n)})です。トップバッター(その日の1番手)とトリ(その日の最後)は4つの区分にも含めて数えています。
          </p>
          <BucketTable
            rs={rs}
            caption={`準々決勝の出番と準決勝進出(${span(sch.years.quarterfinal)})`}
            rowHead="その日の出番"
            nextHead="準決勝進出"
            rows={sch.quarterfinalOrder.map((b) => ({ label: QF_ORDER_LABEL[b.key] ?? b.key, b }))}
            yearTo={quarterTo}
            nextYearTo={semiTo}
          />
          <QuarterfinalVenues rs={rs} quarterTo={quarterTo} semiTo={semiTo} finalTo={finalTo} />
        </section>
      )}
    </>
  )
}

/** 準々決勝の会場(大阪・東京)ごとの出場・準決勝進出・決勝進出。年ごとと、全年の合計 */
function QuarterfinalVenues({
  rs,
  quarterTo,
  semiTo,
  finalTo,
}: {
  rs: RoundStats
  quarterTo: (it: RevealItem) => string
  semiTo: (it: RevealItem) => string
  finalTo: (it: RevealItem) => string
}) {
  const reveal = useReveal()
  const venues = rs.schedule.quarterfinalVenues
  const areas = [...new Set(venues.map((v) => v.area))].sort()
  const totals = areas.map((area) => {
    const vs = venues.filter((v) => v.area === area)
    return {
      key: `all-${area}`,
      label: `${area}(合計)`,
      year: null as number | null,
      days: vs.reduce((a, v) => a + v.days, 0),
      n: vs.reduce((a, v) => a + v.n, 0),
      next: vs.reduce((a, v) => a + v.next, 0),
      final: vs.reduce((a, v) => a + v.final, 0),
      rows: vs.flatMap((v) => v.rows),
      nextRows: vs.flatMap((v) => v.nextRows),
      finalRows: vs.flatMap((v) => v.finalRows),
    }
  })
  const perYear = [...venues]
    .sort((a, b) => b.year - a.year || a.area.localeCompare(b.area, 'ja'))
    .map((v) => ({ ...v, key: `${v.year}-${v.area}`, label: v.area }))
  const cols = [
    { col: 'n', head: '出場', count: (r: (typeof totals)[number]) => r.n, rows: (r: (typeof totals)[number]) => r.rows, to: quarterTo },
    { col: 'next', head: '準決勝進出', count: (r: (typeof totals)[number]) => r.next, rows: (r: (typeof totals)[number]) => r.nextRows, to: semiTo },
    { col: 'final', head: '決勝進出', count: (r: (typeof totals)[number]) => r.final, rows: (r: (typeof totals)[number]) => r.finalRows, to: finalTo },
  ] as const
  return (
    <>
      <h3 className="section-title">準々決勝の会場と勝ち上がり</h3>
      <p className="section-note">
        準々決勝は大阪と東京で開かれます。会場ごとの出場と、そこから審査で準決勝・決勝へ進んだ組です(同じ地域で2日以上あった年は足し合わせています)。率は出場に対する割合です。
      </p>
      <HistoryTable caption="準々決勝の会場と勝ち上がり">
        <thead>
          <tr>
            <th scope="col">年</th>
            <th scope="col">会場</th>
            <th scope="col">日数</th>
            {cols.map((c) => (
              <th key={c.col} scope="col">
                {c.head}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[...totals, ...perYear].map((r) => (
            <Fragment key={r.key}>
              <tr>
                <td className="year">{r.year != null ? <Link to={yearPath(r.year, '?round=quarterfinal')}>{r.year}</Link> : '全年'}</td>
                <th scope="row">{r.label}</th>
                <td className="no">{r.days}</td>
                {cols.map((c) => (
                  <td key={c.col} className="no">
                    <RevealButton
                      reveal={reveal}
                      row={r.key}
                      col={c.col}
                      label={`${r.year ?? '全年'} ${r.label}の${c.head}`}
                      count={c.count(r)}
                    />
                    {c.col !== 'n' && <small> {percent(c.count(r), r.n)}</small>}
                  </td>
                ))}
              </tr>
              <RevealRow
                reveal={reveal}
                row={r.key}
                colSpan={6}
                content={(col) => {
                  const c = cols.find((x) => x.col === col)
                  if (!c) return null
                  return {
                    title: `${r.year ?? '全年'} ${r.label}の${c.head}`,
                    items: fromRoundRoster(rs, c.rows(r), true),
                    yearTo: c.to,
                  }
                }}
              />
            </Fragment>
          ))}
        </tbody>
      </HistoryTable>
    </>
  )
}
