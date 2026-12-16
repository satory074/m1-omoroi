import { useMemo, useRef, useState } from 'react'
import type { KeyboardEvent as ReactKeyboardEvent } from 'react'

import { agreementPct, meanPairwise, pairAgreement } from '../lib/agreement'
import { MY_SCORE_DEFAULT, clampMyScore, loadMyScores, saveMyScores } from '../lib/myScores'
import { useHydrated } from '../lib/useHydrated'
import { competitionRanksOf } from '../lib/rank'
import type { MyScores } from '../lib/myScores'
import type { FinalsFile, FinalsScore } from '../lib/types'
import CombiLink from './CombiLink'
import TableRegion from './TableRegion'

interface Props {
  finals: FinalsFile
}

/** ソート対象: 審査員のindex、あなた列、合計列、または出番順列 */
type SortKey = number | 'total' | 'order' | 'you'
interface SortState {
  key: SortKey
  dir: 'asc' | 'desc'
}

// 本家テロップ準拠の2階調(境界は90)。90点以上=金属ゴールド / 89点以下=白。合計列には付けない。
function scoreClass(score: number | null | undefined): string {
  if (typeof score !== 'number') return ''
  return score >= 90 ? 'gold' : ''
}

/** あなたと各審査員の一致率の状態。none=未入力 / one=1組だけ / flat=点が全部同じ / ready=出せる */
type Similarity =
  | { state: 'none' | 'one' | 'flat' }
  | {
      state: 'ready'
      /** judges と同じ並びの整数%(その列に比べられる組が無ければ null) */
      pcts: (number | null)[]
      /** いちばん近い審査員の添字(同率は全員) */
      closest: Set<number>
      best: number
      /** あなたが点を入れた組だけで数えた、審査員どうしの一致率(列が2本未満なら null) */
      mean: number | null
    }

/** 名前を「・」でつなぐ。全員が同率なら「審査員の全員」 */
function closestLabel(judges: string[], closest: Set<number>): string {
  if (judges.length > 1 && closest.size === judges.length) return '審査員の全員'
  return judges.filter((_, i) => closest.has(i)).join('・')
}

/** 審査員名の下の一致率。いちばん近い審査員は金の札にする(色だけに頼らず、地の塗りで分かるように) */
function JudgeSimilarity({ similarity, index }: { similarity: Similarity; index: number }) {
  if (similarity.state === 'flat') {
    return (
      <span className="ft-sim" aria-hidden="true">
        —
      </span>
    )
  }
  if (similarity.state !== 'ready') return null
  const pct = similarity.pcts[index]
  if (pct === null) return null
  const closest = similarity.closest.has(index)
  return (
    <span className={`ft-sim${closest ? ' is-closest' : ''}`}>
      <span className="sr-only">あなたとの一致 </span>
      {pct}%
      {closest && <span className="sr-only">(いちばん近い)</span>}
    </span>
  )
}

/** localStorage 上での組の同定キー。combiId は全21年の firstRound 全行で non-null だが、
 *  将来 null が来た場合はコンビ名(同一年内で一意)へ退避する */
const rowKeyOf = (row: FinalsScore): string => (row.combiId != null ? `#${row.combiId}` : row.name)

export default function FinalsScoreTable({ finals }: Props) {
  const judges = finals.judges
  const rows = finals.firstRound
  // 最終決戦(1本目上位2〜3組)へ進出した組。行をハイライトして進出ラインを可視化する。
  // combiId優先、null時はnameで判定(同一年内でコンビ名は一意・finalRound名⊆firstRound名)
  const finalistKeys = useMemo(() => {
    const ids = new Set<number>()
    const names = new Set<string>()
    for (const r of finals.finalRound ?? []) {
      if (r.combiId != null) ids.add(r.combiId)
      if (r.name) names.add(r.name)
    }
    return { ids, names }
  }, [finals.finalRound])
  const isFinalist = (row: (typeof rows)[number]) =>
    (row.combiId != null && finalistKeys.ids.has(row.combiId)) || finalistKeys.names.has(row.name)
  // 出番順列は判明している年のみ表示(全21年分入力済みだが将来の欠損に備える)
  const hasOrder = rows.some((r) => r.order != null)
  // 審査員ごとの集計ON/OFF(初期は全ON)。yearが変わると key で再マウントされ初期化される
  const [enabled, setEnabled] = useState<boolean[]>(() => judges.map(() => true))
  // 「あなた」列の集計ON/OFF。enabled 配列には混ぜない —
  // setAll が judges.length 長の配列を作り直すため、混ぜると全選択/全解除の瞬間に要素が落ちる
  const [youEnabled, setYouEnabled] = useState(true)
  // あなたがつけた点数。FinalsPage が key={finals.year} で再マウントするので初期化時に読める。
  // その年の出場組に無い古いキー(データ修正で消えた組)はここで捨てる。
  // 事前描画した HTML を引き継ぐ(hydrate)ときは、最初の描画を HTML と同じ「未入力」にし、
  // 引き継いだ直後(hydrated が true になった描画)に端末の点数を読む。保存は入力の操作のときだけなので消えない
  const hydrated = useHydrated()
  const [myScores, setMyScores] = useState<MyScores>(() =>
    hydrated ? loadMyScores(finals.year, rows.map(rowKeyOf)) : {},
  )
  const [scoresLoaded, setScoresLoaded] = useState(hydrated)
  if (hydrated && !scoresLoaded) {
    setScoresLoaded(true)
    setMyScores(loadMyScores(finals.year, rows.map(rowKeyOf)))
  }
  // null=既定(再計算順位の昇順)
  const [sort, setSort] = useState<SortState | null>(null)

  // rows と同じ並びに直したあなたの点数。未入力は undefined
  const myList = useMemo(() => rows.map((r) => myScores[rowKeyOf(r)]), [rows, myScores])
  const myFilledCount = myList.filter((v) => typeof v === 'number').length

  const selectedCount = enabled.filter(Boolean).length
  // 「合計*」= 公式の合計とは異なる集計であることの印。審査員を外しているときに加え、
  // あなたの点を合計に入れているときもズレる
  const isSubset = selectedCount !== judges.length || (youEnabled && myFilledCount > 0)

  // 選択審査員(+あなた)のみの合計と、その合計による標準順位(同点は同順位)
  const { totals, rankByIndex } = useMemo(() => {
    const totals = rows.map((row, ri) => {
      const scores = row.scores ?? []
      let sum = 0
      for (let i = 0; i < judges.length; i++) {
        if (enabled[i] && typeof scores[i] === 'number') sum += scores[i] as number
      }
      const my = myList[ri]
      if (youEnabled && typeof my === 'number') sum += my
      return sum
    })
    // 合計は常に数値なので順位に null は入らない
    return { totals, rankByIndex: competitionRanksOf(totals) as number[] }
  }, [rows, judges.length, enabled, myList, youEnabled])

  // 審査員ごと(列ごと)の順位(同点は同順位)。合計のON/OFFとは独立な情報なので enabled に依存しない
  const rankInJudge = useMemo(
    () => judges.map((_, j) => competitionRanksOf(rows.map((r) => (r.scores ?? [])[j]))),
    [rows, judges],
  )
  // あなた列の列内順位。審査員列と同じく youEnabled には依存しない
  const rankInMy = useMemo(() => competitionRanksOf(myList), [myList])

  // あなたと各審査員の一致率(lib/agreement.ts)。合計に入れるかのチェックや並べ替えとは関係させない。
  // 2組以上に点が入るまでは比べる組み合わせが無い。点が全部同じだと順番の好みが無いので出さない
  const similarity = useMemo((): Similarity => {
    const filled = myList.filter((v): v is number => typeof v === 'number')
    if (filled.length === 0) return { state: 'none' }
    if (filled.length === 1) return { state: 'one' }
    if (filled.every((v) => v === filled[0])) return { state: 'flat' }
    const cols = judges.map((_, j) => rows.map((r) => (r.scores ?? [])[j]))
    const pcts = cols.map((col) => {
      const r = pairAgreement(myList, col)
      return r ? agreementPct(r) : null
    })
    const valid = pcts.filter((p): p is number => p !== null)
    const best = valid.length > 0 ? Math.max(...valid) : 0
    const closest = new Set(pcts.flatMap((p, i) => (p !== null && p === best ? [i] : [])))
    const mean = meanPairwise(
      cols,
      myList.map((v) => typeof v === 'number'),
    )
    return { state: 'ready', pcts, closest, best, mean: mean ? agreementPct(mean) : null }
  }, [myList, rows, judges])

  // 表示順(元配列は破壊せずindex配列を並べ替え)。タイブレークは公式順位→登場順
  const displayOrder = useMemo(() => {
    const officialRank = (i: number) => rows[i].rank ?? rows[i].order ?? 99
    const idxs = rows.map((_, i) => i)
    if (sort === null) {
      return idxs.sort((a, b) => {
        const d = rankByIndex[a] - rankByIndex[b]
        return d !== 0 ? d : officialRank(a) - officialRank(b)
      })
    }
    const valueOf = (i: number): number => {
      if (sort.key === 'total') return totals[i]
      if (sort.key === 'order') return rows[i].order ?? Infinity
      if (sort.key === 'you') {
        const v = myList[i]
        return typeof v === 'number' ? v : -Infinity
      }
      const v = (rows[i].scores ?? [])[sort.key]
      return typeof v === 'number' ? v : -Infinity
    }
    const mul = sort.dir === 'desc' ? -1 : 1
    return idxs.sort((a, b) => {
      const va = valueOf(a)
      const vb = valueOf(b)
      // 欠損同士は ±Infinity で同値。引き算すると NaN になり、比較関数の戻り値が +0 扱いされて
      // タイブレーク(再計算順位→公式順位)へ進まないため、先に同値判定してから差を取る
      const d = va === vb ? 0 : (va - vb) * mul
      if (d !== 0) return d
      const r = rankByIndex[a] - rankByIndex[b]
      return r !== 0 ? r : officialRank(a) - officialRank(b)
    })
  }, [rows, sort, totals, rankByIndex, myList])

  // 出番順(無ければ公式順位)。表示順は入力のたびに変わるので、Enterでの移動はこの安定順で行う
  const entryOrder = useMemo(
    () =>
      rows
        .map((_, i) => i)
        .sort(
          (a, b) =>
            (rows[a].order ?? rows[a].rank ?? 99) - (rows[b].order ?? rows[b].rank ?? 99),
        ),
    [rows],
  )
  const inputsRef = useRef<(HTMLInputElement | null)[]>([])
  // 常に最新の採点を指すref。commitMyScores だけが myScores を書き換えるので state と同期する。
  // 同一tick内にキー操作が連続しても、再レンダー前の古いクロージャ値で上書きしないために使う
  const myScoresRef = useRef(myScores)

  function toggleJudge(i: number) {
    setEnabled((prev) => prev.map((v, idx) => (idx === i ? !v : v)))
  }
  // 全選択/全解除は実在の審査員のみが対象。こうすると「全解除」1クリックで
  // 「あなたの採点だけの合計・順位」が見られる
  function setAll(value: boolean) {
    setEnabled(judges.map(() => value))
  }
  // 保存は state 更新と同時に行う。updater 関数の中で保存すると StrictMode で二重に走るため、
  // 現在の myScores から次の値を組み立ててからまとめて反映する
  function commitMyScores(next: MyScores) {
    myScoresRef.current = next
    setMyScores(next)
    saveMyScores(finals.year, next)
  }
  function changeMyScore(key: string, raw: string) {
    const digits = raw.replace(/[^0-9]/g, '').slice(0, 3)
    const next = { ...myScoresRef.current }
    // 空文字=未入力。0点をつけた状態とは区別する
    if (digits === '') delete next[key]
    else next[key] = clampMyScore(Number(digits))
    commitMyScores(next)
  }
  function clearMyScores() {
    if (!window.confirm('あなたがつけた点数をすべて消します。よろしいですか?')) return
    commitMyScores({})
  }
  function onMyScoreKeyDown(e: ReactKeyboardEvent<HTMLInputElement>, key: string, rowIndex: number) {
    // ↑↓で1点ずつ増減(type=text にしてスピナーを捨てた代わり)。未入力なら90点から始める
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault()
      const cur = myScoresRef.current[key]
      const nextVal =
        typeof cur === 'number'
          ? clampMyScore(cur + (e.key === 'ArrowUp' ? 1 : -1))
          : MY_SCORE_DEFAULT
      commitMyScores({ ...myScoresRef.current, [key]: nextVal })
      return
    }
    // Enterで次の組へ。合計順の表示は入力のたびに変わるので出番順で送る
    if (e.key === 'Enter') {
      e.preventDefault()
      const pos = entryOrder.indexOf(rowIndex)
      const nextIdx = pos >= 0 ? entryOrder[pos + 1] : undefined
      const nextInput = nextIdx != null ? inputsRef.current[nextIdx] : null
      if (nextInput) {
        nextInput.focus()
        nextInput.select()
      } else {
        e.currentTarget.blur()
      }
      return
    }
    // Escでそのセルを取り消す(controlled input ではブラウザ既定の「元に戻す」が効かないため)
    if (e.key === 'Escape') {
      e.preventDefault()
      const next = { ...myScoresRef.current }
      delete next[key]
      commitMyScores(next)
    }
  }
  // 3状態: 別列→desc / 同列desc→asc / 同列asc→クリア(既定へ)。出番順のみasc起点
  function clickSort(key: SortKey) {
    setSort((prev) => {
      // 既定の並び(sort=null)は合計の高い順なので、合計を押したら次は低い順
      if (!prev && key === 'total') return { key, dir: 'asc' }
      const first: SortState['dir'] = key === 'order' ? 'asc' : 'desc'
      const second: SortState['dir'] = key === 'order' ? 'desc' : 'asc'
      if (!prev || prev.key !== key) return { key, dir: first }
      if (prev.dir === first) return { key, dir: second }
      return null
    })
  }

  // aria-sort は並べ替えている列にだけ付ける(none は付けない。Chrome Modern Web Guidance: sortable-table)。
  // 既定の並びは合計の高い順なので、そのときは合計列が descending
  const current: SortState = sort ?? { key: 'total', dir: 'desc' }
  const ariaSort = (key: SortKey): 'ascending' | 'descending' | undefined =>
    current.key === key ? (current.dir === 'asc' ? 'ascending' : 'descending') : undefined
  const arrow = (key: SortKey): string => (current.key === key ? (current.dir === 'asc' ? '▲' : '▼') : '')

  return (
    <>
      <div className="finals-controls">
        <div className="finals-controls-group" role="group" aria-label="審査員">
          <button type="button" className="button button-small" onClick={() => setAll(true)} disabled={selectedCount === judges.length}>
            全員を合計に入れる
          </button>
          <button type="button" className="button button-small" onClick={() => setAll(false)} disabled={selectedCount === 0}>
            全員を外す
          </button>
          <span className="finals-count">
            合計に入れる審査員 {selectedCount}/{judges.length}人
          </span>
        </div>
        <div className="finals-controls-group">
          <span className="finals-count finals-my-count">
            あなたの採点 {myFilledCount}/{rows.length}組
          </span>
          <button type="button" className="button button-small" onClick={clearMyScores} disabled={myFilledCount === 0}>
            あなたの採点を消す
          </button>
        </div>
      </div>
      {/* 事前描画の HTML では点が未入力なので「none」の文になる。hydrate の最初の描画も同じ */}
      <p className="finals-you-sim">
        {similarity.state === 'none' && '2組以上に点を入れると、各審査員との一致率が審査員名の下に出ます。'}
        {similarity.state === 'one' && 'あと1組に点を入れると、各審査員との一致率が出ます。'}
        {similarity.state === 'flat' && '点に差を付けると、各審査員との一致率が出ます。'}
        {similarity.state === 'ready' && similarity.closest.size > 0 && (
          <>
            あなたにいちばん近いのは <strong>{closestLabel(judges, similarity.closest)}</strong>
            (一致 {similarity.best}%、{myFilledCount}/{rows.length}組で比較)。
            {similarity.mean !== null && (
              <>同じ組での審査員どうしの平均は {similarity.mean}%(でたらめに付けると 50%)。</>
            )}
          </>
        )}
      </p>
      <TableRegion caption={`${finals.year}年 決勝 1本目(ファーストラウンド)の得点`} captionHidden className="finals-table">
        <thead>
          <tr>
            <th scope="col" className="ft-name-col">
              順位・コンビ
            </th>
            {hasOrder && (
              <th scope="col" aria-sort={ariaSort('order')} className="ft-sort-col ft-order-col">
                <button type="button" className="th-sort" onClick={() => clickSort('order')}>
                  出番
                  <span aria-hidden="true">{arrow('order')}</span>
                </button>
              </th>
            )}
            {judges.map((j, i) => (
              <th key={i} scope="col" aria-sort={ariaSort(i)} className={`ft-judge${enabled[i] ? '' : ' is-off'}`}>
                <label className="ft-check">
                  <input type="checkbox" checked={enabled[i]} onChange={() => toggleJudge(i)} />
                  <span className="sr-only">{j}を合計に入れる</span>
                </label>
                <button type="button" className="th-sort" onClick={() => clickSort(i)}>
                  <span className="ft-judge-name">{j}</span>
                  <span aria-hidden="true">{arrow(i)}</span>
                </button>
                <JudgeSimilarity similarity={similarity} index={i} />
              </th>
            ))}
            <th scope="col" aria-sort={ariaSort('you')} className={`ft-judge ft-you${youEnabled ? '' : ' is-off'}`}>
              <label className="ft-check">
                <input type="checkbox" checked={youEnabled} onChange={() => setYouEnabled((v) => !v)} />
                <span className="sr-only">あなたの点数を合計に入れる</span>
              </label>
              <button type="button" className="th-sort" onClick={() => clickSort('you')}>
                <span className="ft-judge-name">あなた</span>
                <span aria-hidden="true">{arrow('you')}</span>
              </button>
              {/* 審査員の見出しに一致率が出ている間は、同じ高さの空きを置いて名前の高さをそろえる */}
              {(similarity.state === 'ready' || similarity.state === 'flat') && (
                <span className="ft-sim is-placeholder" aria-hidden="true">
                  —
                </span>
              )}
            </th>
            <th scope="col" aria-sort={ariaSort('total')} className="ft-sort-col ft-total-col">
              <button type="button" className="th-sort" onClick={() => clickSort('total')}>
                {isSubset ? '合計*' : '合計'}
                <span aria-hidden="true">{arrow('total')}</span>
              </button>
            </th>
          </tr>
        </thead>
        <tbody>
          {displayOrder.map((i) => {
            const row = rows[i]
            const scores = row.scores ?? []
            const key = rowKeyOf(row)
            const my = myList[i]
            const finalist = isFinalist(row)
            return (
              <tr key={row.name} className={finalist ? 'is-finalist' : undefined}>
                <th scope="row">
                  <div className="ft-rowhead">
                  <span className="ft-rank">{rankByIndex[i]}</span>
                  <span className="ft-name">
                    <CombiLink id={row.combiId}>{row.name}</CombiLink>
                    <span className="ft-tags">
                      {row.finalAppearance != null && <span className="ft-nth">{row.finalAppearance}回目</span>}
                      {/* 狭い画面では出番の列を畳み、ここに出す */}
                      {row.order != null && <span className="ft-nth ft-order-tag">出番{row.order}</span>}
                      {finalist && <span className="chip chip-finalist">最終決戦</span>}
                      {row.revival && <span className="chip chip-revival">敗者復活</span>}
                    </span>
                  </span>
                  </div>
                </th>
                {hasOrder && <td className="ft-order">{row.order ?? ''}</td>}
                {judges.map((_, j) => {
                  const s = scores[j]
                  return (
                    <td key={j} className={`ft-score ${enabled[j] ? scoreClass(s) : 'is-off'}`}>
                      {typeof s === 'number' ? (
                        <>
                          <span className="ft-num">{s}</span>
                          <span className="ft-rank-in">({rankInJudge[j][i]})</span>
                        </>
                      ) : (
                        ''
                      )}
                    </td>
                  )
                })}
                <td className={`ft-score ft-my ${typeof my === 'number' ? '' : 'is-empty'} ${youEnabled ? scoreClass(my) : 'is-off'}`}>
                  <input
                    ref={(el) => {
                      inputsRef.current[i] = el
                    }}
                    className="ft-my-input"
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]*"
                    maxLength={3}
                    autoComplete="off"
                    placeholder="–"
                    value={typeof my === 'number' ? String(my) : ''}
                    onChange={(e) => changeMyScore(key, e.target.value)}
                    onKeyDown={(e) => onMyScoreKeyDown(e, key, i)}
                    onFocus={(e) => e.currentTarget.select()}
                    aria-label={`${row.name} にあなたがつける点数(0〜100)`}
                  />
                  {typeof my === 'number' && <span className="ft-rank-in">({rankInMy[i]})</span>}
                </td>
                <td className="ft-total">{totals[i]}</td>
              </tr>
            )
          })}
        </tbody>
      </TableRegion>
    </>
  )
}
