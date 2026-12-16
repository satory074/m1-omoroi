// 記録・統計の審査員タブ: 審査員どうしの一致率の記録(2026-12 追加)。
// 一致率は決勝の得点表の「あなたとの一致率」(lib/agreement.ts)と同じ数え方で、build_json.py の _pair_agreement が
// 集計する: 2組ずつ取り出し、上下の向きが同じ(両方同点も含む)=1・片方だけ同点=0.5・逆=0 の平均。でたらめなら約50%。
import { Fragment, type CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { finalsPath } from '../lib/paths'
import { revealKey, useReveal } from '../lib/reveal'
import { useTokens } from '../lib/tokens'
import type { AdjacentStat, JudgePairCareer, JudgesStats, JudgesYear } from '../lib/types'
import { hiatusArea, yearsWithHiatus } from './chartHiatus'
import CombiLink from './CombiLink'
import HistoryTable from './HistoryTable'
import { RevealButton, RevealRow } from './RevealCount'

const TOKENS = ['--c-chart-1', '--c-chart-grid', '--c-chart-axis', '--c-bg', '--c-border', '--c-surface-2'] as const

/** 年 → その年の審査員の正規名(byYear の judges と同じ並び。agreement の添字が指す) */
function judgeNames(js: JudgesStats): Map<number, string[]> {
  return new Map(js.byYear.map((y) => [y.year, y.judges.map((j) => j.canonical)]))
}

/** 一致率の濃さ(50%=でたらめで無色、100%で最も濃い)。50%未満は無色(表の数字で読む) */
function agreeStyle(pct: number): CSSProperties {
  return { '--agree': Math.max(0, Math.min(50, pct - 50)) } as CSSProperties
}

/** ① 年ごとの審査員どうしの一致率の折れ線 */
function AgreementChart({ js }: { js: JudgesStats }) {
  const t = useTokens(TOKENS)
  const tick = { fontSize: 12, fill: t['--c-chart-axis'] }
  const byYear = new Map(js.agreement.years.map((y) => [y.year, y.mean]))
  const data = yearsWithHiatus(js.agreement.years.map((y) => y.year)).map((y) => ({ year: String(y), v: byYear.get(y) }))
  return (
    <div role="img" aria-label="年ごとの審査員どうしの一致率の折れ線グラフ。数値は下の表にあります">
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data} margin={{ top: 12, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={t['--c-chart-grid']} vertical={false} />
          {hiatusArea(t['--c-surface-2'], t['--c-chart-axis'])}
          <XAxis dataKey="year" tick={tick} tickLine={false} axisLine={{ stroke: t['--c-chart-grid'] }} interval={6} />
          <YAxis tick={tick} tickLine={false} axisLine={false} width={40} domain={[40, 90]} ticks={[40, 50, 60, 70, 80, 90]} unit="%" />
          <ReferenceLine
            y={50}
            stroke={t['--c-chart-axis']}
            strokeDasharray="4 4"
            label={{ value: 'でたらめ 50%', position: 'insideBottomRight', fill: t['--c-chart-axis'], fontSize: 12 }}
          />
          <Tooltip
            contentStyle={{ background: t['--c-bg'], border: `1px solid ${t['--c-border']}`, borderRadius: 4, fontSize: 13, fontFamily: 'inherit' }}
            formatter={(v) => [`${v}%`, '審査員どうしの一致率']}
          />
          <Line dataKey="v" stroke={t['--c-chart-1']} strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} connectNulls={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

/** ⑦ 隣り合う順位の2組を、逆の順にした審査員 */
function AdjacentTable({ js, names }: { js: JudgesStats; names: Map<number, string[]> }) {
  const reveal = useReveal()
  const rows = js.agreement.adjacent
  const label = (a: AdjacentStat) => `${a.pos}位と${a.pos + 1}位`
  return (
    <HistoryTable caption="1本目の合計で隣り合う順位の2組を、逆の順にした審査員の割合">
      <thead>
        <tr>
          <th scope="col">2組</th>
          <th scope="col">逆にした審査員</th>
          <th scope="col">大会</th>
          <th scope="col">延べの審査員</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((a) => {
          const row = String(a.pos)
          const open = reveal.open === revealKey(row, 'rows')
          return (
            <Fragment key={a.pos}>
              <tr>
                <td>{label(a)}</td>
                <td className="no">
                  <RevealButton reveal={reveal} row={row} col="rows" label={`${label(a)}を逆にした審査員`} count={a.n} unit="大会">
                    {a.pct}%
                  </RevealButton>
                </td>
                <td className="no">{a.n}</td>
                <td className="no">{a.judges}人</td>
              </tr>
              {open && (
                <tr className="reveal-row">
                  <td className="reveal-cell" colSpan={4}>
                    <div className="reveal-panel" id={reveal.panelId(row)}>
                      <p className="reveal-head">
                        {label(a)}を逆の順にした審査員 {a.n}大会
                      </p>
                      <ul className="adjacent-list">
                        {[...a.rows].reverse().map((r) => {
                          const jn = names.get(r.year) ?? []
                          const upper = js.roster[r.upper]
                          const lower = js.roster[r.lower]
                          return (
                            <li key={r.year}>
                              <Link to={finalsPath(r.year)}>{r.year}</Link>年 <CombiLink id={upper.combiId}>{upper.name}</CombiLink> ＞{' '}
                              <CombiLink id={lower.combiId}>{lower.name}</CombiLink>:{' '}
                              {r.reversed.length > 0 ? `逆 ${r.reversed.map((k) => jn[k]).join('・')}` : '逆にした人なし'}
                              {r.tied.length > 0 && `、同点 ${r.tied.map((k) => jn[k]).join('・')}`}
                            </li>
                          )
                        })}
                      </ul>
                    </div>
                  </td>
                </tr>
              )}
            </Fragment>
          )
        })}
      </tbody>
    </HistoryTable>
  )
}

/** ①⑤⑦ 審査員の意見はどれだけそろったか */
export function JudgeAgreementSection({ js }: { js: JudgesStats }) {
  const reveal = useReveal()
  const names = judgeNames(js)
  const years = js.agreement.years
  if (years.length === 0) return null
  const sorted = [...years].sort((a, b) => a.mean - b.mean)
  const low = sorted[0]
  const high = sorted[sorted.length - 1]
  const pairText = (year: number, p: { pct: number; pairs: [number, number][] }) => {
    const jn = names.get(year) ?? []
    return `${p.pairs.map(([a, b]) => `${jn[a]}と${jn[b]}`).join('、')} ${p.pct}%`
  }
  return (
    <>
      <h2 className="section-title">審査員の意見はどれだけそろったか</h2>
      <p className="section-note">
        一致率 = 2人の審査員の点から2組ずつ取り出し、どちらを上にしたかが同じ(両方とも同点も含む)なら1、片方だけ同点なら0.5、逆なら0として数えた平均です。
        点の高さ(辛口・甘口)には左右されず、順番の好みだけを比べます。でたらめに付けると約50%、全員が同じ順番なら100%です。
        決勝の得点表で「あなた」の点を入れたときに出る一致率と同じ数え方です。
        いちばんそろったのは{high.year}年({high.mean}%)、いちばん割れたのは{low.year}年({low.mean}%)。
        ただし、ネタの出来の差が大きい年ほど順番はそろいやすく、審査員の好みが似ていたとは限りません。2001年の会場票(大阪・札幌・福岡)は含みません。
      </p>
      <AgreementChart js={js} />
      <HistoryTable caption="年ごとの審査員どうしの一致率と、各審査員が1位にした組">
        <thead>
          <tr>
            <th scope="col">年</th>
            <th scope="col">一致率</th>
            <th scope="col">最も似た2人</th>
            <th scope="col">最も似ていない2人</th>
            <th scope="col">各審査員が1位にした組</th>
          </tr>
        </thead>
        <tbody>
          {[...years].reverse().map((y) => {
            const jn = names.get(y.year) ?? []
            const row = String(y.year)
            return (
              <Fragment key={y.year}>
                <tr>
                  <td className="year">
                    <Link to={finalsPath(y.year)}>{y.year}</Link>
                  </td>
                  <td className="no">{y.mean}%</td>
                  <td className="names-cell">{pairText(y.year, y.most)}</td>
                  <td className="names-cell">{pairText(y.year, y.least)}</td>
                  <td className="names-cell">
                    {y.topPicks.map((p, k) => {
                      const c = js.roster[p.row]
                      return (
                        <span key={p.row} className="winner-item">
                          {k > 0 && '・'}
                          <CombiLink id={c.combiId}>{c.name}</CombiLink>{' '}
                          <RevealButton reveal={reveal} row={row} col={String(k)} label={`${y.year}年に${c.name}を1位にした審査員`} count={p.judges.length} unit="人">
                            {p.judges.length}人
                          </RevealButton>
                        </span>
                      )
                    })}
                    {y.topPicks.length === 1 && <span className="chip chip-champion">全員一致</span>}
                  </td>
                </tr>
                <RevealRow
                  reveal={reveal}
                  row={row}
                  colSpan={5}
                  content={(col) => {
                    const p = y.topPicks[Number(col)]
                    if (!p) return null
                    return {
                      title: `${y.year}年に${js.roster[p.row].name}を1位(自己最高点)にした審査員`,
                      items: p.judges.map((k) => ({ name: jn[k], combiId: null })),
                      unit: '人',
                    }
                  }}
                />
              </Fragment>
            )
          })}
        </tbody>
      </HistoryTable>
      <p className="legend">
        1位 = その審査員がその年に付けた最高点(同点なら全組に数えるので、人数の合計が審査員の数より多い年があります)。人数を押すと審査員の名前が出ます。
      </p>

      <h3 className="chart-small-title">順位の近い2組ほど割れるか</h3>
      <p className="section-note">
        1本目の合計で隣り合う順位の2組(1位と2位、2位と3位…)について、合計とは逆の順に点を付けた審査員の割合です(同点にした審査員は半分に数えます)。
        1位と2位のような上位どうしと、中位どうしで比べられます。合計点が同点だった2組({js.agreement.tiedTotals}組)は数えていません。割合を押すと、年ごとの2組と逆にした審査員が出ます。
      </p>
      <AdjacentTable js={js} names={names} />
    </>
  )
}

/** ③ その年の審査員×審査員の一致率(年別採点傾向の表の下。年の切り替えはそちらの ?year=) */
export function JudgePairMatrix({ yearRow }: { yearRow: JudgesYear }) {
  const names = yearRow.judges.map((j) => j.canonical)
  const pct = new Map<string, number>()
  for (const [a, b, p] of yearRow.pairs) {
    pct.set(`${a}-${b}`, p)
    pct.set(`${b}-${a}`, p)
  }
  if (yearRow.pairs.length === 0) return null
  return (
    <>
      <h3 className="chart-small-title">{yearRow.year}年 審査員どうしの一致率</h3>
      <p className="section-note">
        2人の点の順番がどれだけ同じか(「審査員の意見はどれだけそろったか」と同じ数え方。でたらめなら約50%)。50%より高いほど色が濃くなります。
      </p>
      <HistoryTable caption={`${yearRow.year}年 審査員どうしの一致率`} className="agree-matrix">
        <thead>
          <tr>
            <th scope="col" className="sticky-name">
              審査員
            </th>
            {names.map((n) => (
              <th key={n} scope="col" className="agree-head">
                {n}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {names.map((n, i) => (
            <tr key={n}>
              <th scope="row" className="sticky-name">
                {n}
              </th>
              {names.map((m, j) => {
                if (i === j) {
                  return (
                    <td key={m} className="agree-cell is-self" aria-label="同じ人">
                      —
                    </td>
                  )
                }
                const p = pct.get(`${i}-${j}`)
                return (
                  <td key={m} className="agree-cell no" style={p != null ? agreeStyle(p) : undefined}>
                    {p != null ? `${p}%` : ''}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </HistoryTable>
    </>
  )
}

function PairTable({ caption, rows }: { caption: string; rows: JudgePairCareer[] }) {
  return (
    <HistoryTable caption={caption}>
      <thead>
        <tr>
          <th scope="col">2人</th>
          <th scope="col">一致率</th>
          <th scope="col">一緒に審査した年</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={`${r.a}-${r.b}`}>
            <td>
              {r.a}と{r.b}
            </td>
            <td className="no">{r.pct}%</td>
            <td>
              {r.years.length}年<span className="cell-note">{r.years.join('・')}</span>
            </td>
          </tr>
        ))}
      </tbody>
    </HistoryTable>
  )
}

/** ③ 通算で好みが似ている2人・似ていない2人 */
export function JudgePairsSection({ js }: { js: JudgesStats }) {
  const pc = js.pairCareer
  if (pc.count === 0) return null
  return (
    <>
      <h2 className="section-title">好みが似ている審査員・似ていない審査員</h2>
      <p className="section-note">
        同じ年に{pc.minYears}年以上審査した2人({pc.count}組)の、通算の一致率(各年の組み合わせを足して数えます。でたらめなら約50%)。
        1〜2年だけでは9〜10組の1回の点で決まってしまうので外しています。境目で同じ一致率の組はすべて載せます。
      </p>
      <h3 className="chart-small-title">似ている2人</h3>
      <PairTable caption="通算で好みが似ている審査員の2人" rows={pc.highest} />
      <h3 className="chart-small-title">似ていない2人</h3>
      <PairTable caption="通算で好みが似ていない審査員の2人" rows={pc.lowest} />
    </>
  )
}

/** ⑧ 最高点と最低点を外したら最終決戦は変わるか */
export function JudgeTrimmedSection({ js }: { js: JudgesStats }) {
  const rows = js.trimmed.rows
  if (rows.length === 0) return null
  const flips = rows.filter((r) => r.added.length > 0 || r.dropped.length > 0)
  const ties = rows.filter((r) => r.tie)
  const notable = rows.filter((r) => r.added.length > 0 || r.dropped.length > 0 || r.tie || r.orderChanged)
  const orderOnly = notable.filter((r) => !flips.includes(r) && !r.tie)
  const yearsText = (rs: typeof rows) => rs.map((r) => `${r.year}年`).join('・')
  return (
    <>
      <h2 className="section-title">最高点と最低点を外したら最終決戦は変わるか</h2>
      <p className="section-note">
        フィギュアスケートのように、組ごとに審査員の最高点と最低点を1つずつ外して足した点で、最終決戦に進む組を選び直しました(2001年の会場票も含め、合計点を作る全列が対象)。
        {rows.length}大会のうち、顔ぶれが変わるのは{flips.length > 0 ? yearsText(flips) : 'ありません'}
        {ties.length > 0 && `、境目が同点で決まらないのは${yearsText(ties)}`}
        {orderOnly.length > 0 && `、顔ぶれは同じで最終決戦の組の上下だけが入れ替わるのは${yearsText(orderOnly)}`}
        です(外した点で同点になる組は入れ替わりに数えません)。
      </p>
      {notable.length > 0 && (
        <HistoryTable caption="最高点と最低点を外した場合に結果が変わる年">
          <thead>
            <tr>
              <th scope="col">年</th>
              <th scope="col">変わること</th>
              <th scope="col">外した点での上位(最終決戦の組数まで)</th>
            </tr>
          </thead>
          <tbody>
            {[...notable].reverse().map((r) => (
              <tr key={r.year}>
                <td className="year">
                  <Link to={finalsPath(r.year)}>{r.year}</Link>
                </td>
                <td className="names-cell">
                  {r.tie
                    ? `境目が同点(${r.tied.map((c) => c.name).join('・')})`
                    : r.added.length > 0 || r.dropped.length > 0
                      ? `${r.added.map((c) => c.name).join('・')}が入り、${r.dropped.map((c) => c.name).join('・')}が外れる`
                      : '最終決戦の組の上下が入れ替わる'}
                </td>
                <td className="names-cell">
                  {r.top.map((c, k) => (
                    <span key={c.name} className="winner-item">
                      {k > 0 && '・'}
                      <CombiLink id={c.combiId}>{c.name}</CombiLink>
                    </span>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </HistoryTable>
      )}
    </>
  )
}
