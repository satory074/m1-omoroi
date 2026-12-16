import { Fragment, useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import type { FinalsStatsWinner, JudgePickCombi, JudgesStats, LeaveOneOutChange, SingleScore, SplitScore } from '../lib/types'
import { useUrlParam } from '../lib/useUrlParam'
import CombiLink from './CombiLink'
import HistoryTable from './HistoryTable'
import { fromRoster, useReveal } from '../lib/reveal'
import { RevealButton, RevealRow } from './RevealCount'
import ScrollNav, { type ScrollNavItem } from './ScrollNav'
import { JudgePairMatrix } from './JudgeAgreement'
import { finalsPath } from '../lib/paths'

/** 連続年をまとめて表示する: [2001..2010, 2016..2023] → "2001〜2010・2016〜2023" */
function compressYears(years: number[]): string {
  const runs: string[] = []
  let start = years[0]
  let prev = years[0]
  for (const y of years.slice(1).concat(NaN)) {
    if (y !== prev + 1) {
      runs.push(start === prev ? `${start}` : `${start}〜${prev}`)
      start = y
    }
    prev = y
  }
  return runs.join('・')
}

/**
 * 得点表がまだ無い年(決勝の前)の、発表済みの決勝の審査員。通算記録の前に出し、決勝が終わって得点表が入れば消える。
 * 名前を押すと下の「審査員ごとの推し」がその人に切り替わる(?judge= と、その見出しへの #judge-picks)
 */
export function JudgeUpcomingSection({ js }: { js: JudgesStats }) {
  const [params] = useSearchParams()
  const u = js.upcoming
  if (!u) return null
  // 推しの表は通算記録に居る人(得点表のある年に審査した人)だけ選べる。初めての審査員は文字だけ
  const known = new Set(js.career.map((c) => c.name))
  const picksOf = (name: string) => {
    const p = new URLSearchParams(params)
    p.set('judge', name)
    return { search: `?${p}`, hash: 'judge-picks' }
  }
  return (
    <>
      <h2 className="section-title">{u.year}年 決勝の審査員</h2>
      <p className="section-note">
        {u.year}年の決勝の審査員として発表された{u.final.length}人です
        {u.samePrev && u.prevYear != null ? `(${u.prevYear}年と同じ顔ぶれ)` : ''}。
        「N回目」は、その人が決勝を審査するのが何回目か(このサイトにある決勝の得点表から数えています)。
        名前を押すと、下の「審査員ごとの推し」にその人の年ごとの自己最高点と最終決戦の票が出ます。
      </p>
      <ul className="upcoming-judges">
        {u.final.map((j) => (
          <li key={j.name}>
            {known.has(j.name) ? <Link to={picksOf(j.name)}>{j.name}</Link> : j.name}
            <span className="upcoming-nth">{j.nth === 1 ? '初' : `${j.nth}回目`}</span>
          </li>
        ))}
      </ul>
      {u.playoff.length > 0 && (
        <p className="section-note">
          同じ日の敗者復活戦の審査員は、{u.playoff.join('・')}の{u.playoff.length}人です(敗者復活戦の審査はこのサイトの記録に入っていません)。
        </p>
      )}
    </>
  )
}

/** 審査員の通算記録(記録・統計の「審査員」タブ) */
export function JudgeCareerSection({ js }: { js: JudgesStats }) {
  const reveal = useReveal()
  return (
    <>
      <h2 className="section-title">審査員の通算記録</h2>
      <p className="section-note">
        審査員名は年により表記が違うため名寄せして通算(担当年数順)。
        点差 = 自分の点からその組への審査員平均点を引いた値の平均で、マイナスほど辛口・プラスほど甘口。
        最高点/最低点はその組に対して審査員の中で最高/最低の点を付けた回数(同点は全員に計上)。
        多数派との一致 = その審査員の点の順番と、同じ年のほかの審査員の合計点の順番の一致率(2組ずつ上下を比べた割合。でたらめなら約50%、下の「審査員の意見はどれだけそろったか」と同じ数え方)。低いほど独自の順番を付けた審査員です。
        見る目 = 最終決戦で優勝コンビに投票した回数/投票機会。2001年の会場票(大阪・札幌・福岡)は含まない。
        最高点・最低点・見る目の数字を押すと、その組が出ます。
      </p>
      <HistoryTable caption="審査員の通算記録">
          <thead>
            <tr>
              <th scope="col" className="sticky-name">審査員</th>
              <th scope="col">担当</th>
              <th scope="col">採点数</th>
              <th scope="col">点差</th>
              <th scope="col">多数派との一致</th>
              <th scope="col">最高点</th>
              <th scope="col">最低点</th>
              <th scope="col">見る目</th>
            </tr>
          </thead>
          <tbody>
            {js.career.map((c) => (
              <Fragment key={c.name}>
                <tr>
                  <td className="sticky-name">{c.name}</td>
                  <td className="no">
                    {c.yearCount}年
                    <span className="cell-note">{compressYears(c.years)}</span>
                  </td>
                  <td className="no">{c.scored}組</td>
                  <td className="no">{c.avgDiff != null ? (c.avgDiff > 0 ? `+${c.avgDiff.toFixed(2)}` : c.avgDiff.toFixed(2)) : '—'}</td>
                  <td className="no">{c.consensus != null ? `${c.consensus}%` : '—'}</td>
                  <td className="no">
                    <RevealButton reveal={reveal} row={c.name} col="top" label={`${c.name}が最高点を付けた`} count={c.topCount} unit="回" />
                  </td>
                  <td className="no">
                    <RevealButton reveal={reveal} row={c.name} col="low" label={`${c.name}が最低点を付けた`} count={c.lowCount} unit="回" />
                  </td>
                  <td className="no">
                    {c.votes > 0 ? (
                      <>
                        <RevealButton reveal={reveal} row={c.name} col="champ" label={`${c.name}が優勝者に入れた`} count={c.champVotes} unit="票" />
                        /{c.votes}
                      </>
                    ) : (
                      '—'
                    )}
                  </td>
                </tr>
                <RevealRow
                  reveal={reveal}
                  row={c.name}
                  colSpan={8}
                  content={(col) =>
                    col === 'top'
                      ? { title: `${c.name}が審査員の中で最高点を付けた組`, items: fromRoster(js.roster, c.topRows), unit: '回' }
                      : col === 'low'
                        ? { title: `${c.name}が審査員の中で最低点を付けた組`, items: fromRoster(js.roster, c.lowRows), unit: '回' }
                        : { title: `${c.name}が最終決戦で投票した王者`, items: fromRoster(js.roster, c.champVoteRows), unit: '票' }
                  }
                />
              </Fragment>
            ))}
          </tbody>
        </HistoryTable>
    </>
  )
}

/**
 * 「点数 + その点を付けた組」のセル。同点は全組を「・」で並べ、その年の王者には「王者」の印(以前は👑の絵文字だけ)。
 * showRank なら組の後ろに1本目の順位(合計N位)を添える
 */
function PickCell({
  score,
  combis,
  championId,
  showRank,
}: {
  score: number
  combis: (JudgePickCombi & { rank?: number })[]
  championId: number | null
  showRank?: boolean
}) {
  return (
    <td className="judge-pick">
      <span className="pick-score">{score}</span>
      {combis.map((c, i) => (
        <span key={`${c.name}-${i}`} className="winner-item">
          {i > 0 && '・'}
          <CombiLink id={c.combiId}>{c.name}</CombiLink>
          {showRank && c.rank != null && <span className="pick-rank">合計{c.rank}位</span>}
          {c.combiId != null && c.combiId === championId && <span className="chip chip-champion">王者</span>}
        </span>
      ))}
    </td>
  )
}

/** 審査員の年別採点傾向+最終決戦の得票(記録・統計の「審査員」タブ) */
export function JudgesYearlySection({ js }: { js: JudgesStats }) {
  const years = js.byYear.map((y) => y.year)
  const yearKeys = useMemo(() => years.map(String), [years])
  // 年は URL(?year=)に持たせる。戻る・共有で選んだ年が保たれる
  const [yearKey] = useUrlParam<string>('year', yearKeys[yearKeys.length - 1], yearKeys)
  const year = Number(yearKey)
  const [params] = useSearchParams()
  const yearItems: ScrollNavItem[] = [...years].reverse().map((y) => {
    const p = new URLSearchParams(params)
    p.set('year', String(y))
    return { key: String(y), to: { search: `?${p}` }, label: y, current: y === year, inPage: true }
  })
  const yearRow = js.byYear.find((y) => y.year === year)
  const venueNote = js.venueColumns[String(year)]
  // その年の王者IDは finalVotes から引く(全年 championCombiId が入っている)
  const championId = js.finalVotes.find((v) => v.year === year)?.championCombiId ?? null
  const reveal = useReveal()
  // 名前の一覧に年は要らない(その年の表なので)
  const names = (rows: number[]) => fromRoster(js.roster, rows).map(({ name, combiId }) => ({ name, combiId }))
  return (
    <>
      <h2 className="section-title">審査員の年別採点傾向</h2>
      <p className="section-note">
        平均差 = その審査員の平均点 − その年の審査員全体の平均点。最高点回数/最低点回数はその組に対して
        審査員の中で最高/最低の点を付けた回数(同点は全員に計上)。
        自己最高点/自己最低点 = その審査員がその年に最も高く/低く評価した組(同点は全組)で、
        「王者」の印はその年の優勝コンビ。点の幅 = その審査員の最低点〜最高点。
        影響力 = その年の合計点のばらつきのうち、その審査員の点が生んだ分で、全員を足すと100%(均等なら1人あたり 100%÷人数)。
        組の間に大きな点差を付ける審査員ほど、合計点の順位を動かす力が大きくなります。
        多数派との一致 = その審査員の点の順番と、ほかの審査員の合計点の順番の一致率(でたらめなら約50%)。
        {venueNote &&
          ` ${year}年の会場票(${venueNote.join('・')})は審査員の行に入れない${yearRow?.venueInfluence != null ? `(合計点のばらつきの${Math.round(yearRow.venueInfluence)}%は会場票の分)` : ''}。`}
      </p>
      <ScrollNav label="年" variant="pills" items={yearItems} />
      {yearRow && (
        <HistoryTable caption={`${year}年 審査員の採点傾向`}>
            <thead>
              <tr>
                <th scope="col" className="sticky-name">審査員</th>
                <th scope="col">平均点</th>
                <th scope="col">平均差</th>
                <th scope="col">点の幅</th>
                <th scope="col">影響力</th>
                <th scope="col">多数派との一致</th>
                <th scope="col">最高点回数</th>
                <th scope="col">最低点回数</th>
                <th scope="col">自己最高点</th>
                <th scope="col">自己最低点</th>
              </tr>
            </thead>
            <tbody>
              {[...yearRow.judges]
                .sort((a, b) => b.mean - a.mean)
                .map((j) => (
                  <Fragment key={j.name}>
                    <tr>
                      <td className="sticky-name">{j.canonical}</td>
                      <td className="no">{j.mean.toFixed(1)}</td>
                      <td className="no">{j.diff > 0 ? `+${j.diff.toFixed(1)}` : j.diff.toFixed(1)}</td>
                      <td className="no">
                        {j.min}〜{j.max}
                      </td>
                      <td className="no">{j.influence != null ? `${Math.round(j.influence)}%` : '—'}</td>
                      <td className="no">{j.consensus != null ? `${j.consensus}%` : '—'}</td>
                      <td className="no">
                        <RevealButton reveal={reveal} row={`${year}:${j.name}`} col="top" label={`${year}年に${j.canonical}が最高点を付けた`} count={j.top} unit="回">
                          {j.top}回
                        </RevealButton>
                      </td>
                      <td className="no">
                        <RevealButton reveal={reveal} row={`${year}:${j.name}`} col="low" label={`${year}年に${j.canonical}が最低点を付けた`} count={j.low} unit="回">
                          {j.low}回
                        </RevealButton>
                      </td>
                      <PickCell score={j.max} combis={j.maxCombis} championId={championId} />
                      <PickCell score={j.min} combis={j.minCombis} championId={championId} />
                    </tr>
                    <RevealRow
                      reveal={reveal}
                      row={`${year}:${j.name}`}
                      colSpan={10}
                      content={(col) => ({
                        title: `${year}年に${j.canonical}が審査員の中で${col === 'top' ? '最高点' : '最低点'}を付けた組`,
                        items: names(col === 'top' ? j.topRows : j.lowRows),
                        unit: '回',
                      })}
                    />
                  </Fragment>
                ))}
            </tbody>
          </HistoryTable>
      )}
      {yearRow && <p className="legend">審査員全体の平均点: {yearRow.judgeMean.toFixed(1)}</p>}
      {yearRow && <JudgePairMatrix yearRow={yearRow} />}

      <h2 className="section-title">最終決戦の得票(満場一致と接戦)</h2>
      <p className="section-note">
        最終決戦の得票の割れ方。「満場一致」は全票を集めての優勝、票差1は最接戦。2020年は3組に票が割れた唯一の年。
        得票は多い順に、その組の名前と票数です。
      </p>
      <HistoryTable caption="最終決戦の得票(満場一致と接戦)">
          <thead>
            <tr>
              <th scope="col">年</th>
              <th scope="col">王者</th>
              <th scope="col">得票</th>
              <th scope="col">票差</th>
            </tr>
          </thead>
          <tbody>
            {[...js.finalVotes].reverse().map((r) => (
              <tr key={r.year}>
                <td className="no">{r.year}</td>
                <td>
                  <CombiLink id={r.championCombiId}>{r.champion}</CombiLink>
                  {r.unanimous && <span className="chip chip-champion">満場一致</span>}
                </td>
                <td className="names-cell">
                  {r.votes.map((v, i) => (
                    <span key={i} className="winner-item">
                      {i > 0 && '・'}
                      {r.names[i] ? <CombiLink id={r.names[i].combiId}>{r.names[i].name}</CombiLink> : '?'} {v}票
                    </span>
                  ))}
                </td>
                <td className="no">{r.margin}</td>
              </tr>
            ))}
          </tbody>
        </HistoryTable>
    </>
  )
}

/**
 * 審査員ごとの推し: 1人の審査員について、年ごとに「1本目で自分が一番高い点を付けた組」と
 * 「最終決戦で票を入れた組」を並べる。好みの傾向は見る人が読み取る(割合などの集計は付けない)
 */
export function JudgePicksSection({ js }: { js: JudgesStats }) {
  // 並びは通算記録の表と同じ(担当年数の多い順)
  const judgeNames = useMemo(() => js.career.map((c) => c.name), [js.career])
  // 審査員は URL(?judge=)に持たせる。戻る・共有で選んだ審査員が保たれる
  const [judge] = useUrlParam<string>('judge', judgeNames[0], judgeNames)
  const [params] = useSearchParams()
  const judgeItems: ScrollNavItem[] = judgeNames.map((name) => {
    const p = new URLSearchParams(params)
    p.set('judge', name)
    return { key: name, to: { search: `?${p}` }, label: name, current: name === judge, inPage: true }
  })
  const championOf = useMemo(
    () => new Map(js.finalVotes.map((v) => [v.year, v.championCombiId])),
    [js.finalVotes],
  )
  // 新しい年が上(最終決戦の得票の表と同じ向き)
  const rows = [...js.byYear]
    .reverse()
    .flatMap((y) => y.judges.filter((j) => j.canonical === judge).map((j) => ({ year: y.year, j })))
  return (
    <>
      {/* id は先頭の「決勝の審査員」の名前から飛んでくる先(目次の自動の id より先に付けておく) */}
      <h2 className="section-title" id="judge-picks">
        審査員ごとの推し(1本目の最高点と最終決戦の票)
      </h2>
      <p className="section-note">
        その審査員が1本目で一番高い点を付けた組(同点は全組)と、最終決戦で票を入れた組。
        「合計N位」はその組の1本目の合計点の順位で、1位ならほかの審査員も高く付けた組、下の順位ならその審査員が特に推した組です。
        最終決戦は1本目の上位2〜3組が2本目のネタをして投票するので、自己最高点の組が最終決戦に残っていない年もあります。
        2001年の会場票(大阪・札幌・福岡)は審査員ではないので載せていません。
      </p>
      <ScrollNav label="審査員" variant="pills" items={judgeItems} />
      {rows.length > 0 && (
        <HistoryTable caption={`${judge}の自己最高点と最終決戦の票`}>
          <thead>
            <tr>
              <th scope="col">年</th>
              <th scope="col">1本目の自己最高点</th>
              <th scope="col">最終決戦の票</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ year, j }) => {
              const championId = championOf.get(year) ?? null
              return (
                <tr key={`${year}:${j.name}`}>
                  <td className="no">
                    <Link to={finalsPath(year)}>{year}</Link>
                  </td>
                  <PickCell score={j.max} combis={j.maxCombis} championId={championId} showRank />
                  <td className="names-cell">
                    {j.vote ? (
                      <span className="winner-item">
                        <CombiLink id={j.vote.combiId}>{j.vote.name}</CombiLink>
                        {j.vote.combiId != null && j.vote.combiId === championId && (
                          <span className="chip chip-champion">王者</span>
                        )}
                      </span>
                    ) : (
                      '—'
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </HistoryTable>
      )}
    </>
  )
}

/** 名前の列(リンクつき)を「・」区切りで並べる。強調する組(標準化で入れ替わった組)は太字 */
function NameList({ combis, strong }: { combis: JudgePickCombi[]; strong?: Set<string> }) {
  return (
    <>
      {combis.map((c, i) => (
        <span key={c.name} className="winner-item">
          {i > 0 && '・'}
          {strong?.has(c.name) ? (
            <strong>
              <CombiLink id={c.combiId}>{c.name}</CombiLink>
            </strong>
          ) : (
            <CombiLink id={c.combiId}>{c.name}</CombiLink>
          )}
        </span>
      ))}
    </>
  )
}

/**
 * 審査員ごとに点数の幅をそろえて(標準化して)足したら、最終決戦に進む組は変わったか。
 * 「点の幅の広い審査員ほど合計点への影響が大きい」という指摘を、実際の得点表で確かめる
 */
export function JudgeStandardizedSection({ js }: { js: JudgesStats }) {
  const rows = js.standardized
  if (rows.length === 0) return null
  const setChanged = rows.filter((r) => r.setChanged).length
  const orderChanged = rows.filter((r) => r.orderChanged).length
  return (
    <>
      <h2 className="section-title">点数の幅をそろえたら最終決戦は変わるか</h2>
      <p className="section-note">
        合計点は審査員の点をそのまま足すので、点の幅の広い審査員ほど順位を動かす力が大きくなります。
        そこで、審査員ごとに「(点 − その審査員の平均点) ÷ その審査員の標準偏差」にそろえてから足し(標準化)、
        最終決戦に進む上位の組(2001年は2組、それ以外は3組)が実際の結果と変わるかを比べました。
        {rows.length}大会のうち、顔ぶれが変わるのは<strong>{setChanged}大会</strong>、
        上位の並びまで含めて変わるのは{orderChanged}大会です。
      </p>
      <HistoryTable caption="標準化した場合の最終決戦進出組">
        <thead>
          <tr>
            <th scope="col">年</th>
            <th scope="col">実際(合計点の順)</th>
            <th scope="col">標準化した場合</th>
            <th scope="col">違い</th>
          </tr>
        </thead>
        <tbody>
          {[...rows].reverse().map((r) => {
            const actualNames = new Set(r.actual.map((c) => c.name))
            const newcomers = new Set(r.standardized.filter((c) => !actualNames.has(c.name)).map((c) => c.name))
            return (
              <tr key={r.year}>
                <td className="no">
                  <Link to={finalsPath(r.year)}>{r.year}</Link>
                </td>
                <td className="names-cell">
                  <NameList combis={r.actual} />
                </td>
                <td className="names-cell">
                  <NameList combis={r.standardized} strong={newcomers} />
                </td>
                <td>{r.setChanged ? <strong>顔ぶれが変わる</strong> : r.orderChanged ? '並びが変わる' : '同じ'}</td>
              </tr>
            )
          })}
        </tbody>
      </HistoryTable>
      <p className="legend">太字の組は、標準化すると最終決戦に入る組。2001年は会場票(大阪・札幌・福岡)も合計に入っていたので、標準化にも含めています。</p>
    </>
  )
}

/** 同じ結果になる審査員を1行にまとめるための鍵 */
function changeKey(c: LeaveOneOutChange): string {
  const names = (xs: JudgePickCombi[]) => xs.map((x) => x.name).join('/')
  return [c.tie, names(c.added), names(c.dropped), names(c.tied)].join('|')
}

function judgeLabel(c: LeaveOneOutChange): string {
  return c.venue ? `会場票(${c.canonical})` : c.canonical
}

function ChangeResult({ c }: { c: LeaveOneOutChange }) {
  const strong = new Set(c.added.map((x) => x.name))
  return (
    <>
      {c.added.length > 0 && (
        <>
          <NameList combis={c.added} strong={strong} />
          が入り、
          <NameList combis={c.dropped} />
          が外れる
        </>
      )}
      {c.added.length === 0 && c.dropped.length > 0 && (
        <>
          <NameList combis={c.dropped} />
          が外れる
        </>
      )}
      {c.tie && (
        <>
          {c.added.length > 0 || c.dropped.length > 0 ? '。さらに ' : ''}
          <NameList combis={c.tied} />
          が同じ点で並び、決まらない
        </>
      )}
    </>
  )
}

/**
 * 審査員(列)を1人ずつ外し、残りの審査員の合計で最終決戦の組を選び直す。
 * 「その人がいなかったら」の結果ではなく(代わりの人は別の点を付けたはず)、境目がどれだけ僅差だったかを示す
 */
export function JudgeLeaveOneOutSection({ js }: { js: JudgesStats }) {
  const rows = js.leaveOneOut.rows
  if (rows.length === 0) return null
  const flipYears = rows.filter((r) => r.changes.some((c) => !c.tie)).length
  const onepoint = rows.filter((r) => r.cutMargin === 1).length
  const shown = [...rows].reverse().filter((r) => r.changes.length > 0)
  return (
    <>
      <h2 className="section-title">審査員を1人外すと最終決戦の顔ぶれは変わるか</h2>
      <p className="section-note">
        1本目の得点表から審査員を1人ずつ外し、残りの審査員の合計で上位の組(2001年は2組、それ以外は3組)を選び直して、
        実際に最終決戦へ進んだ組と比べました。
        {rows.length}大会のうち、誰か1人を外すと顔ぶれが変わるのは<strong>{flipYears}大会</strong>です。
        最終決戦に進む最後の組とその次の組の点差(境目の点差)が1点だった大会は{onepoint}大会ありました。
      </p>
      <p className="section-note">
        外した審査員の代わりに別の人がいれば、別の点を付けたはずです。なので「その人がいなかったら」の結果ではなく、
        境目がどれだけ僅差だったかを示すものです。
      </p>
      <HistoryTable caption="審査員を1人外して選び直した最終決戦の組">
        <thead>
          <tr>
            <th scope="col">年</th>
            <th scope="col">境目の点差</th>
            <th scope="col">外した審査員</th>
            <th scope="col">選び直すと</th>
          </tr>
        </thead>
        <tbody>
          {shown.flatMap((r) => {
            const groups = new Map<string, LeaveOneOutChange[]>()
            for (const c of r.changes) {
              const k = changeKey(c)
              groups.set(k, [...(groups.get(k) ?? []), c])
            }
            return [...groups.values()].map((cs, i) => (
              <tr key={`${r.year}-${i}`}>
                {i === 0 && (
                  <>
                    <td className="no" rowSpan={groups.size}>
                      <Link to={finalsPath(r.year)}>{r.year}</Link>
                    </td>
                    <td className="no" rowSpan={groups.size}>
                      {r.cutMargin != null ? `${r.cutMargin}点` : '—'}
                    </td>
                  </>
                )}
                <td>{cs.map(judgeLabel).join('・')}</td>
                <td className="names-cell">
                  <ChangeResult c={cs[0]} />
                </td>
              </tr>
            ))
          })}
        </tbody>
      </HistoryTable>
      <p className="legend">
        境目の点差は、全員の合計で最終決戦に進む最後の組(3位。2001年は2位)と次の組の点差。
        太字は選び直すと入る組。「同じ点で並び、決まらない」は、選び直すと最後の枠を同じ点の組が争う場合です
        (実際の大会の同点の決め方はこの計算に入れていません)。2001年は会場票(大阪・札幌・福岡)も合計に入っていたので、1列ずつ外す対象に含めています。
        載せているのは、誰かを外すと結果が変わる大会だけです。
      </p>
    </>
  )
}

function SplitTable({ caption, rows }: { caption: string; rows: SplitScore[] }) {
  return (
    <HistoryTable caption={caption}>
      <thead>
        <tr>
          <th scope="col" className="sticky-name">
            コンビ
          </th>
          <th scope="col">年</th>
          <th scope="col">割れ具合</th>
          <th scope="col">最高点</th>
          <th scope="col">最低点</th>
          <th scope="col">審査員内の順位</th>
          <th scope="col">1本目の順位</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={`${r.year}-${r.name}`}>
            <td className="sticky-name">
              <CombiLink id={r.combiId}>{r.name}</CombiLink>
            </td>
            <td className="no">
              <Link to={finalsPath(r.year)}>{r.year}</Link>
            </td>
            <td className="no">{r.spread.toFixed(2)}</td>
            <td>
              {r.maxScore}点<span className="cell-note">{r.maxJudges.join('・')}</span>
            </td>
            <td>
              {r.minScore}点<span className="cell-note">{r.minJudges.join('・')}</span>
            </td>
            <td className="no">
              {r.rankBest}位〜{r.rankWorst}位<span className="cell-note">{r.rows}組中</span>
            </td>
            <td className="no">{r.rank != null ? `${r.rank}位` : '—'}</td>
          </tr>
        ))}
      </tbody>
    </HistoryTable>
  )
}

/** 審査員ごとに点の甘さ・幅をそろえたうえで、組ごとに審査員の評価がどれだけ分かれたか */
export function JudgeSplitSection({ js }: { js: JudgesStats }) {
  const { mean, count, highest, lowest } = js.splitScores
  if (highest.length === 0 || mean == null) return null
  return (
    <>
      <h2 className="section-title">審査員の評価が割れたネタ・揃ったネタ</h2>
      <p className="section-note">
        審査員ごとに、その年の全組への点を「(点 − その審査員の平均点) ÷ その審査員の標準偏差」にそろえてから
        (甘い・辛い・点の幅の違いを消すため)、組ごとに審査員の間でのばらつき(標準偏差)を測りました。
        0なら全員が同じ評価で、大きいほど審査員によって評価が分かれたネタです。
        比べる目安: 1本目の全{count}組の平均は{mean.toFixed(2)}です。2001年の会場票は個人の点ではないので除きます。
        審査員内の順位 = 各審査員がその組を自分の点の中で何位にしたかの、いちばん良い順位〜いちばん悪い順位(同点は同順位。決勝の得点表の (N) と同じ)。
      </p>
      <h3 className="chart-small-title">評価が割れたネタ</h3>
      <SplitTable caption="審査員の評価が割れたネタ" rows={highest} />
      <h3 className="chart-small-title">評価が揃ったネタ</h3>
      <SplitTable caption="審査員の評価が揃ったネタ" rows={lowest} />
      <p className="legend">最高点・最低点の下は、その点を付けた審査員。上位10件・5件(境目の同点は全件)。</p>
    </>
  )
}

// これ未満の回数は1組の出来で決まってしまうので、本文の集計に入れず参考として分ける
const FIRST_PERFORMER_MIN = 5

function FirstPerformerTable({
  caption,
  rows,
  roster,
}: {
  caption: string
  rows: JudgesStats['firstPerformer']
  roster: FinalsStatsWinner[]
}) {
  const reveal = useReveal()
  return (
    <HistoryTable caption={caption}>
      <thead>
        <tr>
          <th scope="col" className="sticky-name">
            審査員
          </th>
          <th scope="col">回数</th>
          <th scope="col">平均との差</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <Fragment key={r.name}>
            <tr>
              <td className="sticky-name">{r.name}</td>
              <td className="no">
                <RevealButton reveal={reveal} row={r.name} col="n" label={`${r.name}が採点したトップバッター`} count={r.n} unit="回">
                  {r.n}回
                </RevealButton>
              </td>
              <td className="no">
                {r.meanDiff > 0 ? '+' : ''}
                {r.meanDiff.toFixed(1)}点
              </td>
            </tr>
            <RevealRow
              reveal={reveal}
              row={r.name}
              colSpan={3}
              content={() => ({ title: `${r.name}が採点したトップバッター`, items: fromRoster(roster, r.rows), unit: '回' })}
            />
          </Fragment>
        ))}
      </tbody>
    </HistoryTable>
  )
}

/** トップバッター(出番1番)に付けた点 − その審査員のその年の平均点。回数の多い順 */
export function JudgeFirstPerformerSection({ js }: { js: JudgesStats }) {
  const rows = js.firstPerformer
  if (rows.length === 0) return null
  const main = rows.filter((r) => r.n >= FIRST_PERFORMER_MIN)
  const few = rows.filter((r) => r.n < FIRST_PERFORMER_MIN)
  const lower = (xs: typeof rows) => xs.filter((r) => r.meanDiff < 0).length
  return (
    <>
      <h2 className="section-title">トップバッターへの採点</h2>
      <p className="section-note">
        出番1番の組に付けた点から、その審査員のその年の平均点を引いた値の平均です。
        0ならその審査員の平均どおり、マイナスなら平均より低く付けています。
        トップバッターを{FIRST_PERFORMER_MIN}回以上採点した{main.length}人のうち、<strong>{lower(main)}人</strong>がマイナスでした
        (回数の少ない人も含めた全{rows.length}人では{lower(rows)}人)。
        回数が少ないと1組の出来で大きく動くので、{FIRST_PERFORMER_MIN}回未満の人は参考として分けています。
        トップバッターの組が本当に弱かった年もあります。
      </p>
      <h3 className="chart-small-title">{FIRST_PERFORMER_MIN}回以上</h3>
      <FirstPerformerTable caption={`トップバッターへの採点(${FIRST_PERFORMER_MIN}回以上)`} rows={main} roster={js.roster} />
      {few.length > 0 && (
        <details className="note">
          <summary>
            <span className="note-label">{FIRST_PERFORMER_MIN - 1}回以下の{few.length}人(参考)</span>
          </summary>
          <FirstPerformerTable caption={`トップバッターへの採点(${FIRST_PERFORMER_MIN - 1}回以下・参考)`} rows={few} roster={js.roster} />
        </details>
      )}
    </>
  )
}

function ScoreTable({ caption, rows }: { caption: string; rows: SingleScore[] }) {
  return (
    <HistoryTable caption={caption}>
      <thead>
        <tr>
          <th scope="col">点</th>
          <th scope="col">年</th>
          <th scope="col">審査員</th>
          <th scope="col">コンビ</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={`${r.year}-${r.judge}-${r.name}`}>
            <td className="no">{r.score}点</td>
            <td className="no">
              <Link to={finalsPath(r.year)}>{r.year}</Link>
            </td>
            <td>{r.judge}</td>
            <td>
              <CombiLink id={r.combiId}>{r.name}</CombiLink>
            </td>
          </tr>
        ))}
      </tbody>
    </HistoryTable>
  )
}

/** 審査員個人が1組に付けた点の最高・最低(会場票は含まない) */
export function JudgeScoreExtremesSection({ js }: { js: JudgesStats }) {
  const { highest, lowest } = js.scoreExtremes
  if (highest.length === 0) return null
  const lowYears = [...new Set(lowest.map((r) => r.year))].sort((a, b) => a - b)
  return (
    <>
      <h2 className="section-title">審査員個人の最高点・最低点</h2>
      <p className="section-note">
        審査員1人が1組に付けた点の、歴代の最高と最低(上位5件。同点は全件)。2001年の会場票は個人の点ではないので含めません。
        {lowYears.length > 0 &&
          lowYears[lowYears.length - 1] <= 2010 &&
          `最低点はすべて${lowYears.join('・')}年で、初期の大会は今より点の幅を大きく使っていました。`}
      </p>
      <h3 className="chart-small-title">最高点</h3>
      <ScoreTable caption="審査員個人の最高点" rows={highest} />
      <h3 className="chart-small-title">最低点</h3>
      <ScoreTable caption="審査員個人の最低点" rows={lowest} />
    </>
  )
}
