// 2人の採点の「一致率」。決勝の得点表で、あなたの点と各審査員の点を比べるのに使う。
// 記録・統計の審査員どうしの一致率(build_json.py の _pair_agreement)と同じ定義にすること。
//
// 両者が点を付けた組から2組ずつ取り出し、組み合わせごとに
//   両方が同じ向きに差を付けた → 1 / 両方が同点 → 1 / 片方だけ同点 → 0.5 / 逆の向き → 0
// と数え、その平均を%にする(Kendall の順位相関を、2組ずつの上下の一致の割合として読める形にしたもの)。
// 点の高さ(辛口・甘口)や幅には左右されず、順番の好みだけを比べる。でたらめに付けると約50%。
// 9〜10組と少なく同点が多いので、点そのものの相関(Pearson)ではなくこちらにした。
// 小数の誤差を避けるため、0.5 を数えられるように2倍した整数(score2)で持つ。

export interface Agreement {
  /** 一致の合計の2倍(一致=2・片方だけ同点=1・逆=0 の和) */
  score2: number
  /** 比べた組み合わせの数 */
  pairs: number
}

type Scores = readonly (number | null | undefined)[]

const sign = (d: number): number => (d > 0 ? 1 : d < 0 ? -1 : 0)

/** a と b の両方が数値の添字だけで比べる。比べる組み合わせが無ければ(2組未満)null */
export function pairAgreement(a: Scores, b: Scores): Agreement | null {
  const idx: number[] = []
  const n = Math.min(a.length, b.length)
  for (let i = 0; i < n; i++) {
    if (typeof a[i] === 'number' && typeof b[i] === 'number') idx.push(i)
  }
  let score2 = 0
  let pairs = 0
  for (let x = 0; x < idx.length; x++) {
    for (let y = x + 1; y < idx.length; y++) {
      const i = idx[x]
      const j = idx[y]
      const da = sign((a[i] as number) - (a[j] as number))
      const db = sign((b[i] as number) - (b[j] as number))
      pairs++
      if (da === db) score2 += 2
      else if (da === 0 || db === 0) score2 += 1
    }
  }
  return pairs > 0 ? { score2, pairs } : null
}

/** 一致率の整数%。組み合わせが45以下なら1段の差が1.1%以上あるので、丸めても大小は入れ替わらない */
export function agreementPct(r: Agreement): number {
  return Math.round((r.score2 * 50) / r.pairs)
}

/**
 * 列どうしのすべての組の一致を足し合わせる(審査員どうしの平均の物差し)。
 * mask が false の行(あなたが点を入れていない組)は比べない。列が2本未満なら null
 */
export function meanPairwise(cols: readonly Scores[], mask: readonly boolean[]): Agreement | null {
  const masked = cols.map((c) => c.map((v, i) => (mask[i] ? v : undefined)))
  let score2 = 0
  let pairs = 0
  for (let x = 0; x < masked.length; x++) {
    for (let y = x + 1; y < masked.length; y++) {
      const r = pairAgreement(masked[x], masked[y])
      if (r) {
        score2 += r.score2
        pairs += r.pairs
      }
    }
  }
  return pairs > 0 ? { score2, pairs } : null
}
