import { useEffect, useRef, useState } from 'react'

import { loadMyFinal, saveMyFinal } from './myFinal'
import type { MyFinal } from './myFinal'
import { useHydrated } from './useHydrated'

/**
 * year の最終決戦の1票など(lib/myFinal.ts)。年が変わるときは呼ぶ側を key={year} で作り直すこと。
 * 事前描画した HTML を引き継ぐ(hydrate)ときは、最初の描画を HTML と同じ「印なし」にし、
 * 引き継いだ直後に端末の値を読む(「あなた」の点と同じやり方。useMyScores.ts)
 */
export function useMyFinal(year: number) {
  const hydrated = useHydrated()
  const [myFinal, setMyFinal] = useState<MyFinal>(() => (hydrated ? loadMyFinal(year) : {}))
  const [loaded, setLoaded] = useState(hydrated)
  if (hydrated && !loaded) {
    setLoaded(true)
    setMyFinal(loadMyFinal(year))
  }
  // 連続した操作で古い値から組み立てないように、最新の値を ref に持つ(描画のたびに state へ合わせ直す)
  const ref = useRef(myFinal)
  useEffect(() => {
    ref.current = myFinal
  }, [myFinal])

  /** 今の値から次の値を作って保存する。変わらなければ何もしない */
  function update(fn: (cur: MyFinal) => MyFinal) {
    const next = fn(ref.current)
    if (next === ref.current) return
    ref.current = next
    setMyFinal(next)
    saveMyFinal(year, next)
  }

  return { myFinal, update }
}
