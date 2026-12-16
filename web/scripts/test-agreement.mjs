// 決勝の得点表の「あなたとの一致率」(src/lib/agreement.ts)の不変条件。
//   node --experimental-strip-types --test scripts/test-agreement.mjs   (npm run test)
// 壊れたら困るのは「同じ好みなのに100%にならない」「辛口・甘口で値が変わる」「片寄った数え方で50%が基準にならない」こと。
import assert from 'node:assert/strict'
import { test } from 'node:test'

import { agreementPct, meanPairwise, pairAgreement } from '../src/lib/agreement.ts'

function rng(seed) {
  let x = seed
  return () => {
    x = (x * 1103515245 + 12345) % 2147483648
    return x / 2147483648
  }
}

/** 決勝らしい点の並び(85〜98点、同点あり、未入力あり) */
function randomScores(rnd, n, blankRate = 0) {
  return Array.from({ length: n }, () => (rnd() < blankRate ? undefined : 85 + Math.floor(rnd() * 14)))
}

const pct = (a, b) => {
  const r = pairAgreement(a, b)
  return r ? agreementPct(r) : null
}

test('同じ並びなら100%、完全に逆なら0%', () => {
  const a = [97, 95, 93, 91, 89]
  assert.equal(pct(a, a), 100)
  assert.equal(pct(a, [...a].reverse()), 0)
  // 同点を含んでも、同じ点の並びどうしなら100%
  const t = [95, 95, 90, 90, 88]
  assert.equal(pct(t, t), 100)
})

test('辛口・甘口(点の高さ・幅)を変えても値は変わらない', () => {
  const rnd = rng(7)
  for (let k = 0; k < 200; k++) {
    const a = randomScores(rnd, 10, 0.2)
    const b = randomScores(rnd, 10)
    // 全体に5点辛く、点の幅を2倍にした審査員
    const harsher = b.map((v) => (v === undefined ? v : 2 * v - 5 - 100))
    assert.deepEqual(pairAgreement(a, harsher), pairAgreement(a, b))
  }
})

test('入れ替えても同じ値で、0〜100%に収まる', () => {
  const rnd = rng(42)
  for (let k = 0; k < 500; k++) {
    const a = randomScores(rnd, 10, 0.3)
    const b = randomScores(rnd, 10, 0.1)
    const ab = pairAgreement(a, b)
    assert.deepEqual(ab, pairAgreement(b, a))
    if (ab) {
      const p = agreementPct(ab)
      assert.ok(p >= 0 && p <= 100, `範囲外 ${p}`)
      assert.ok(ab.score2 >= 0 && ab.score2 <= 2 * ab.pairs)
    }
  }
})

test('両方が同点なら1、片方だけ同点なら0.5と数える', () => {
  assert.deepEqual(pairAgreement([90, 90], [88, 88]), { score2: 2, pairs: 1 })
  assert.deepEqual(pairAgreement([90, 90], [92, 88]), { score2: 1, pairs: 1 })
  assert.deepEqual(pairAgreement([90, 85], [92, 88]), { score2: 2, pairs: 1 })
  assert.deepEqual(pairAgreement([90, 85], [88, 92]), { score2: 0, pairs: 1 })
})

test('比べられる組が2組未満なら出さない(未入力の組は数えない)', () => {
  assert.equal(pairAgreement([], []), null)
  assert.equal(pairAgreement([90], [95]), null)
  assert.equal(pairAgreement([90, undefined, undefined], [95, 91, 92]), null)
  assert.equal(pairAgreement([90, undefined, 85], [95, 91, null]), null)
  // 3組入れれば組み合わせは3通り
  assert.equal(pairAgreement([90, 88, 85, undefined], [95, 91, 92, 99]).pairs, 3)
})

test('でたらめな点どうしの平均は50%前後になる(基準がずれていない)', () => {
  const rnd = rng(3)
  let score2 = 0
  let pairs = 0
  for (let k = 0; k < 2000; k++) {
    const r = pairAgreement(randomScores(rnd, 10), randomScores(rnd, 10))
    score2 += r.score2
    pairs += r.pairs
  }
  const p = (score2 * 50) / pairs
  assert.ok(Math.abs(p - 50) < 1, `でたらめどうしの平均が ${p.toFixed(2)}%`)
})

test('審査員どうしの平均は、点を入れた組だけで数える', () => {
  const cols = [
    [97, 95, 93, 91],
    [97, 95, 91, 93],
    [91, 93, 95, 97],
  ]
  // 4組すべて: 6通り×3組
  assert.equal(meanPairwise(cols, [true, true, true, true]).pairs, 18)
  // 先頭2組だけ: 1通り×3組
  const two = meanPairwise(cols, [true, true, false, false])
  assert.equal(two.pairs, 3)
  // 1・2列目は一致、3列目はどちらとも逆 → (2+0+0)/(2×3)
  assert.equal(two.score2, 2)
  assert.equal(meanPairwise([cols[0]], [true, true, true, true]), null)
})

test('記録・統計の一致率(build_json.py)と、得点表の一致率(この関数)が全年で同じ数字になる', async () => {
  // 2つの実装が食い違うと、得点表の「あなた」に審査員の点をそのまま入れたときの値と、記録・統計の表の値がずれる
  const { readFileSync } = await import('node:fs')
  const data = new URL('../../data/', import.meta.url)
  const js = JSON.parse(readFileSync(new URL('judges_stats.json', data), 'utf8'))
  let checked = 0
  for (const y of js.byYear) {
    const finals = JSON.parse(readFileSync(new URL(`finals/${y.year}.json`, data), 'utf8'))
    const col = (raw) => {
      const i = finals.judges.indexOf(raw)
      assert.ok(i >= 0, `${y.year}: ${raw} が得点表に無い`)
      return finals.firstRound.map((r) => r.scores[i])
    }
    const cols = y.judges.map((j) => col(j.name))
    for (const [a, b, p] of y.pairs) {
      assert.equal(pct(cols[a], cols[b]), p, `${y.year} ${y.judges[a].canonical}×${y.judges[b].canonical}`)
      checked++
    }
    // 多数派との一致 = ほかの審査員の合計との一致
    y.judges.forEach((j, k) => {
      if (j.consensus == null) return
      const rest = finals.firstRound.map((_, r) => cols.reduce((s, c, m) => (m === k ? s : s + c[r]), 0))
      assert.equal(pct(cols[k], rest), j.consensus, `${y.year} ${j.canonical} の多数派との一致`)
    })
  }
  // 全年の審査員の全組(人数 n の年は n(n−1)/2 組)を比べたこと
  const expected = js.byYear.reduce((s, y) => s + (y.judges.length * (y.judges.length - 1)) / 2, 0)
  assert.equal(checked, expected)
})
