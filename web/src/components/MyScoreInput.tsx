import type { KeyboardEvent as ReactKeyboardEvent, Ref } from 'react'

interface Props {
  /** コンビ名(読み上げ名に使う) */
  name: string
  value: number | undefined
  inputRef: Ref<HTMLInputElement>
  onChange: (raw: string) => void
  onKeyDown: (e: ReactKeyboardEvent<HTMLInputElement>) => void
}

/**
 * 「あなた」の点の入力欄(0〜100)。決勝の得点表と、放送中に採点するページで同じものを使う。
 * type="number" にしないのは、不正な文字で値が消える・ホイールで誤って変わるため(↑↓は useMyScores が受ける)
 */
export default function MyScoreInput({ name, value, inputRef, onChange, onKeyDown }: Props) {
  return (
    <input
      ref={inputRef}
      className="ft-my-input"
      type="text"
      inputMode="numeric"
      pattern="[0-9]*"
      maxLength={3}
      autoComplete="off"
      placeholder="–"
      value={typeof value === 'number' ? String(value) : ''}
      onChange={(e) => onChange(e.target.value)}
      onKeyDown={onKeyDown}
      onFocus={(e) => e.currentTarget.select()}
      aria-label={`${name} にあなたがつける点数(0〜100)`}
    />
  )
}
