/* oxlint-disable react/only-export-components -- 部品2つだけのファイル(定数・関数は出していない) */
// 最終決戦の「あなたの1票」。決勝の得点表がある年(FinalsPage の Champion)と、得点表が出る前に放送を見ながら
// 採点するページ(LiveFinals)で同じ部品を使う。票数と優勝は公式のまま(あなたの票は足さない。見せるだけ)。

/** 「1票」のボタン。一度に1組、もう一度押すと取り消す。読み上げは「〇〇にあなたの1票」+ 押されているか */
export function VoteButton({ name, pressed, onToggle }: { name: string; pressed: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      className={`my-vote${pressed ? ' is-on' : ''}`}
      aria-pressed={pressed}
      aria-label={`${name}にあなたの1票`}
      onClick={onToggle}
    >
      {pressed ? 'あなたの1票' : '1票'}
    </button>
  )
}

interface Row {
  name: string
  champion?: boolean
  voters?: string[]
}

/**
 * 得点表がある年の、一覧の下の1行。あなたの票が優勝した組と同じだったかと、同じ組に入れた審査員。
 * 審査員ごとの票(voters)が無い年は審査員の部分を出さない
 */
export function MyVoteResult({ voted, champion }: { voted: Row | null; champion: Row | null }) {
  if (!voted) {
    return (
      <p className="finals-my-vote" aria-live="polite">
        あなたなら最終決戦でどの組に1票を入れますか。押すとこのブラウザに残ります。
      </p>
    )
  }
  const same = voted.voters
  return (
    <p className="finals-my-vote" aria-live="polite">
      {voted.champion ? (
        <>
          あなたの1票は、優勝した <strong>{voted.name}</strong> と同じです。
        </>
      ) : (
        <>
          あなたの1票は <strong>{voted.name}</strong>
          {champion ? `(優勝は${champion.name})` : ''}。
        </>
      )}
      {same &&
        (same.length > 0
          ? `同じ組に入れた審査員: ${same.join('・')}(${same.length}人)。`
          : '同じ組に入れた審査員はいません。')}
    </p>
  )
}
