import { Fragment } from 'react'
import { Link } from 'react-router-dom'

import { yearPath } from '../lib/paths'
import { ROUND_LABEL } from '../lib/rounds'
import type { AgeRecordRow, JobStat, PeopleStats, ReachRow } from '../lib/types'
import { RankTable } from './RankTable'
import HistoryTable from './HistoryTable'
import CombiLink from './CombiLink'
import { useReveal } from '../lib/reveal'
import { RevealButton, RevealRow } from './RevealCount'

/** 職業別の表で、名前を最初に並べる組数(残りは「ほかN組」を押すと開く) */
const JOB_SHOWN = 10

/** 職業別の最高到達。年は、その組が最高到達の回戦に進んだ年度一覧のその組の行へ */
function JobsTable({ jobs }: { jobs: JobStat[] }) {
  const reveal = useReveal()
  const yearTo = (j: JobStat, id: number | null, year: number) =>
    yearPath(year, `?round=${j.bestRound}${id != null ? `&focus=${id}` : ''}`)
  return (
    <HistoryTable caption="職業別の最高到達">
      <thead>
        <tr>
          <th scope="col">職業</th>
          <th scope="col">最高到達</th>
          <th scope="col">組数</th>
          <th scope="col">コンビ(到達年)</th>
        </tr>
      </thead>
      <tbody>
        {jobs.map((j) => {
          const rest = j.combis.slice(JOB_SHOWN)
          return (
            <Fragment key={j.job}>
              <tr>
                <td>{j.job}</td>
                <td>{ROUND_LABEL[j.bestRound]}</td>
                <td className="no">{j.count}</td>
                <td className="names-cell">
                  {j.combis.slice(0, JOB_SHOWN).map((c, i) => (
                    <span key={c.id} className="winner-item">
                      {i > 0 && '・'}
                      <CombiLink id={c.id}>{c.name}</CombiLink>(<Link to={yearTo(j, c.id, c.year)}>{c.year}</Link>)
                    </span>
                  ))}
                  {rest.length > 0 && (
                    <>
                      {' '}
                      <RevealButton reveal={reveal} row={j.job} col="rest" label={`${j.job}のほか`} count={rest.length}>
                        ほか{rest.length}組
                      </RevealButton>
                    </>
                  )}
                </td>
              </tr>
              <RevealRow
                reveal={reveal}
                row={j.job}
                colSpan={4}
                content={() => ({
                  title: `${j.job}のほかの組`,
                  items: rest.map((c) => ({ name: c.name, combiId: c.id, year: c.year })),
                  yearTo: (it) => yearTo(j, it.combiId, it.year as number),
                })}
              />
            </Fragment>
          )
        })}
      </tbody>
    </HistoryTable>
  )
}

function ageRows(rows: AgeRecordRow[]) {
  return rows.map((r) => ({
    id: r.combiId,
    name: `${r.member ?? '?'}（${r.combi}）`,
    value: r.age,
    detail: `${r.year}年`,
  }))
}

function ReachTable({ rows, caption }: { rows: ReachRow[]; caption: string }) {
  return (
    <HistoryTable caption={caption}>
        <thead>
          <tr>
            <th scope="col">最高到達</th>
            <th scope="col" className="sticky-name">コンビ</th>
            <th scope="col">到達年</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{ROUND_LABEL[r.bestRound]}</td>
              <td className="sticky-name">
                <CombiLink id={r.id}>{r.name}</CombiLink>
              </td>
              <td className="no">{r.years.join('・')}</td>
            </tr>
          ))}
        </tbody>
      </HistoryTable>
  )
}

/** キャリア・人物の記録(最年少最年長・年齢差・アマチュア・職業別・トリオ) */
export default function CareerRecords({ ps }: { ps: PeopleStats }) {
  const ageGroups = [
    { key: 'final', title: '決勝進出' },
    { key: 'champion', title: '優勝' },
  ] as const
  return (
    <>
      <h3 className="section-title">最年少・最年長の記録</h3>
      <p className="section-note">
        公式コンビ情報の生年月日(自己申告)から算出した、決勝開催日時点の満年齢。同じ人は最も若い(最年長の表では最も年上の)1件だけにまとめ、上位10件(同点は全件)を表示。
        {ps.ageExcluded > 0 && `明らかに不自然な年齢の${ps.ageExcluded}名は除外。`}
        生年月日が未登録のメンバー(2001〜2010の多く)は対象外。
      </p>
      <div className="rank-grid">
        {ageGroups.flatMap((g) => [
          <section key={`${g.key}-young`} className="rank-section">
            <h4 className="card-title">最年少{g.title}</h4>
            <RankTable items={ageRows(ps.ageRecords[g.key].youngest)} unit="歳" />
          </section>,
          <section key={`${g.key}-old`} className="rank-section">
            <h4 className="card-title">最年長{g.title}</h4>
            <RankTable items={ageRows(ps.ageRecords[g.key].oldest)} unit="歳" />
          </section>,
        ])}
      </div>

      <h3 className="section-title">コンビ内の年齢差</h3>
      <p className="section-note">
        メンバー間の歳の差(年下が生まれた時点での年上の満年齢)。自己申告の値のノイズを避けるため、準々決勝以上に到達した組のみ。
      </p>
      <RankTable
        items={ps.ageGap.map((g) => ({
          id: g.id,
          name: g.name,
          value: g.gapYears,
          detail: `${g.older ?? '?'}・${g.younger ?? '?'}（最高到達: ${ROUND_LABEL[g.bestRound]}）`,
        }))}
        unit="歳差"
      />

      <h3 className="section-title">アマチュアの最高到達</h3>
      <p className="section-note">
        所属が「アマチュア」で準々決勝以上に到達した組(所属は現在の登録区分。出場当時と異なる場合あり)。
      </p>
      <ReachTable rows={ps.amateur} caption="アマチュアの最高到達" />

      <h3 className="section-title">職業別の最高到達</h3>
      <p className="section-note">
        メンバーの職業(公式コンビ情報、2015年以降のみ)ごとの最高到達。コンビは各メンバーの職業すべてに数える。
      </p>
      <JobsTable jobs={ps.jobs} />

      <h3 className="section-title">トリオの記録</h3>
      <p className="section-note">
        3人組で3回戦以上に到達した組。人数は公式コンビ情報の現行登録(結成・出場当時と異なる場合あり。例:
        2006年決勝のザ・プラン９は当時5人組)。
      </p>
      <ReachTable rows={ps.trio} caption="トリオの記録" />
    </>
  )
}
