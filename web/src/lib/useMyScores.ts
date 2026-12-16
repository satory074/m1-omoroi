// 「あなた」の点の入力まわり。決勝の得点表(FinalsScoreTable)と、得点表が出る前に放送を見ながら採点する
// ページ(LiveFinals)が同じものを使う。保存は lib/myScores.ts(m1:my-scores:{年})。
import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent as ReactKeyboardEvent } from 'react'

import { MY_SCORE_DEFAULT, clampMyScore, loadMyScores, saveMyScores } from './myScores'
import type { MyScores } from './myScores'
import { useHydrated } from './useHydrated'

/**
 * year の「あなた」の点。validKeys を渡すと、そこに無い古いキー(データ修正で消えた組)を読むときに捨てる
 * (捨てたキーは次に保存したときに消える)。放送中のページは、まだ表に出ていない組の点を消さないように渡さない。
 *
 * 事前描画した HTML を引き継ぐ(hydrate)ときは、最初の描画を HTML と同じ「未入力」にし、
 * 引き継いだ直後(hydrated が true になった描画)に端末の点数を読む。保存は入力の操作のときだけなので消えない。
 */
export function useMyScores(year: number, validKeys?: readonly string[]) {
  const hydrated = useHydrated()
  const [myScores, setMyScores] = useState<MyScores>(() => (hydrated ? loadMyScores(year, validKeys) : {}))
  const [scoresLoaded, setScoresLoaded] = useState(hydrated)
  if (hydrated && !scoresLoaded) {
    setScoresLoaded(true)
    setMyScores(loadMyScores(year, validKeys))
  }

  // 常に最新の採点を指す ref。同一 tick 内にキー操作が連続しても、再描画前の古いクロージャの値で上書きしないために使う。
  // 描画のたびに state へ合わせ直す: hydrate の直後に読んだ点は commit を通らないので、合わせないと ref が
  // 「未入力」のまま残り、最初の1か所の入力でほかの組の点が全部消えていた(2026-12 に修正)
  const myScoresRef = useRef(myScores)
  useEffect(() => {
    myScoresRef.current = myScores
  }, [myScores])
  const inputsRef = useRef<(HTMLInputElement | null)[]>([])

  // 保存は state 更新と同時に行う。updater 関数の中で保存すると StrictMode で二重に走るため、
  // 現在の点から次の値を組み立ててからまとめて反映する
  function commit(next: MyScores) {
    myScoresRef.current = next
    setMyScores(next)
    saveMyScores(year, next)
  }

  /** 入力欄の文字から点を決める。空文字=未入力(0点をつけた状態とは区別する) */
  function setScore(key: string, raw: string) {
    const digits = raw.replace(/[^0-9]/g, '').slice(0, 3)
    const next = { ...myScoresRef.current }
    if (digits === '') delete next[key]
    else next[key] = clampMyScore(Number(digits))
    commit(next)
  }

  function removeScore(key: string) {
    if (!(key in myScoresRef.current)) return
    const next = { ...myScoresRef.current }
    delete next[key]
    commit(next)
  }

  function clearAll() {
    if (!window.confirm('あなたがつけた点数をすべて消します。よろしいですか?')) return
    commit({})
  }

  /** 行 rowIndex の入力欄。Enter で次の組へ移るときに使う */
  const inputRef = (rowIndex: number) => (el: HTMLInputElement | null) => {
    inputsRef.current[rowIndex] = el
  }

  /**
   * ↑↓で1点ずつ(type=text にしてスピナーを捨てた代わり。未入力なら90点から)、
   * Enter で entryOrder(行の添字の並び)の次の組へ、Esc でその組を消す
   * (controlled input ではブラウザ既定の「元に戻す」が効かないため)。
   * Enter の並びは表示順とは別にする(合計順の表示は入力のたびに変わるので、安定した順で送る)
   */
  function onKeyDown(
    e: ReactKeyboardEvent<HTMLInputElement>,
    key: string,
    rowIndex: number,
    entryOrder: readonly number[],
  ) {
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault()
      const cur = myScoresRef.current[key]
      const nextVal =
        typeof cur === 'number' ? clampMyScore(cur + (e.key === 'ArrowUp' ? 1 : -1)) : MY_SCORE_DEFAULT
      commit({ ...myScoresRef.current, [key]: nextVal })
      return
    }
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
    if (e.key === 'Escape') {
      e.preventDefault()
      removeScore(key)
    }
  }

  return { myScores, setScore, removeScore, clearAll, inputRef, onKeyDown }
}
