// 最終決戦の1票(src/lib/myFinal.ts)と、得点表が出る前の決勝ページの顔ぶれ(src/lib/liveLineup.ts)の不変条件。
//   node --experimental-strip-types --test scripts/test-my-final.mjs   (npm run test)
// 壊れたら困るのは「壊れた保存値で画面が落ちる」「最終決戦に4組以上の印が付く・進まなかった組に票が残る」
// 「敗者復活の候補に決勝の組が混ざる・同じ組が2行出る」「放送中に入れた点が、得点表が入った後に別の組のキーになって消える」こと。
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { test } from 'node:test'

import { liveLineup } from '../src/lib/liveLineup.ts'
import {
  MAX_ADVANCED,
  chooseRevival,
  keepShown,
  parseMyFinal,
  serializeMyFinal,
  toggleAdvanced,
  toggleVote,
} from '../src/lib/myFinal.ts'
import { myScoreKey } from '../src/lib/myScores.ts'

test('壊れた・型違いの保存値でも落ちず、使える項目だけを読む', () => {
  const bad = [
    null,
    '',
    '{',
    'null',
    '[]',
    '"x"',
    '42',
    '{"vote":1}',
    '{"vote":""}',
    '{"advanced":"#1"}',
    '{"advanced":[1,null,{}]}',
    JSON.stringify({ vote: 'x'.repeat(100) }),
  ]
  for (const raw of bad) {
    const f = parseMyFinal(raw)
    assert.equal(f.vote, undefined, String(raw))
    assert.equal(f.advanced, undefined, String(raw))
  }
  const f = parseMyFinal(JSON.stringify({ v: 1, vote: '#1', revival: 7, advanced: ['#1', '#1', '#2', '#3', '#4', 5] }))
  assert.equal(f.vote, '#1')
  assert.equal(f.revival, undefined)
  // 同じ組は1回だけ・上限まで
  assert.deepEqual(f.advanced, ['#1', '#2', '#3'])
  // 書いて読むと同じものに戻る。空なら書かない
  assert.deepEqual(parseMyFinal(serializeMyFinal(f)), f)
  assert.equal(serializeMyFinal({}), null)
})

test('最終決戦の印は上限を超えない。印を外すとその組への票も消える', () => {
  let f = {}
  for (let i = 1; i <= 6; i++) f = toggleAdvanced(f, `#${i}`)
  assert.equal(f.advanced.length, MAX_ADVANCED)
  f = toggleVote(f, '#2')
  assert.equal(f.vote, '#2')
  // 同じ組をもう一度押すと取り消し
  assert.equal(toggleVote(f, '#2').vote, undefined)
  f = toggleAdvanced(f, '#2')
  assert.equal(f.advanced.includes('#2'), false)
  assert.equal(f.vote, undefined)
  // 印の無い組への票は、表に出ている形にそろえると消える
  assert.equal(keepShown({ vote: '#9', advanced: ['#1'] }, new Set(['#1', '#9'])).vote, undefined)
  // 表に無い組の印は上限を食わない
  const g = keepShown({ advanced: ['#7', '#8', '#9'] }, new Set(['#1', '#2']))
  assert.equal(toggleAdvanced(g, '#1').advanced.length, 1)
})

test('敗者復活を選び直すと、前の組の印と票は残らない', () => {
  let f = chooseRevival({}, '#50')
  f = toggleAdvanced(f, '#50')
  f = toggleVote(f, '#50')
  f = chooseRevival(f, '#60')
  assert.equal(f.revival, '#60')
  assert.equal(f.advanced.includes('#50'), false)
  assert.equal(f.vote, undefined)
  assert.equal(chooseRevival(f, undefined).revival, undefined)
})

// 2026年と同じ形: 決勝9組・準決勝31組(うち1組はワイルドカードで敗者復活戦に出ない)・敗者復活戦21組
function fixture() {
  const finalIds = [766, 287, 10102, 42928, 1511, 648, 18951, 9803, 68]
  const loserIds = Array.from({ length: 22 }, (_, i) => 5000 + i)
  const wildcard = loserIds[21]
  const combi = (id) => ({ id, name: `組${id}` })
  const summary = {
    year: 2026,
    source: 'official',
    entries: 100,
    rounds: [],
    champion: null,
    reached: [
      { round: 'final', combis: finalIds.map(combi) },
      // 名前の並び(五十音)で決勝の組と負けた組が混ざる。同じ組が2行あっても1回だけ
      { round: 'semifinal', combis: [...finalIds, ...loserIds, loserIds[0]].map(combi) },
    ],
  }
  const playoff = { 901: loserIds.filter((id) => id !== wildcard) }
  return { summary, playoff, finalIds, loserIds, wildcard }
}

function assertLineup(lineup, summary) {
  const rowKeys = [...lineup.regular, ...(lineup.revival ? [lineup.revival] : [])].map(myScoreKey)
  assert.equal(new Set(rowKeys).size, rowKeys.length, '行に同じ組が2回出ない')
  const candidateKeys = lineup.candidates.map(myScoreKey)
  assert.equal(new Set(candidateKeys).size, candidateKeys.length, '候補に同じ組が2回出ない')
  for (const k of candidateKeys) assert.equal(rowKeys.includes(k), false, `決勝の組 ${k} が敗者復活の候補に混ざらない`)
  // 放送中のキーは得点表の行(combiId を持つ)と同じ関数・同じ ID から作られる
  const ids = new Map(summary.reached.flatMap((g) => g.combis).map((c) => [c.name, c.id]))
  for (const c of [...lineup.regular, ...lineup.candidates]) {
    assert.equal(myScoreKey(c), myScoreKey({ combiId: ids.get(c.name), name: c.name }))
  }
}

test('放送前: 決勝の9組と、敗者復活戦に出る組だけが候補', () => {
  const { summary, playoff, wildcard } = fixture()
  const lineup = liveLineup(summary, playoff)
  assert.equal(lineup.regular.length, 9)
  assert.equal(lineup.revival, null)
  assert.equal(lineup.candidates.length, 21)
  assert.equal(lineup.candidates.some((c) => c.combiId === wildcard), false)
  assertLineup(lineup, summary)
  // 日程が無いときは「準決勝で負けた組」全部(決勝の組は入れない)
  const noSchedule = liveLineup(summary, null)
  assert.equal(noSchedule.candidates.length, 22)
  assertLineup(noSchedule, summary)
})

test('決勝の後のシーズン更新で敗者復活の勝者が入ったら、その組を敗者復活の行に固定する', () => {
  const { summary, playoff, loserIds } = fixture()
  const winner = { id: loserIds[3], name: `組${loserIds[3]}` }
  summary.reached[0].combis.push(winner)
  const lineup = liveLineup(summary, playoff)
  assert.equal(lineup.revival?.combiId, winner.id)
  assert.equal(lineup.regular.length, 9)
  assert.equal(lineup.candidates.length, 0)
  assertLineup(lineup, summary)
})

// 手元に build の出力があれば、実データでも同じことを確かめる(無ければ飛ばす)
const realSummary = new URL('../public/data/years/2026.summary.json', import.meta.url)
const realPlayoff = new URL('../public/data/schedule/playoff.json', import.meta.url)
test('実データ(2026年)の顔ぶれ', { skip: !existsSync(realSummary) || !existsSync(realPlayoff) }, () => {
  const summary = JSON.parse(readFileSync(realSummary, 'utf8'))
  const playoff = JSON.parse(readFileSync(realPlayoff, 'utf8'))
  const lineup = liveLineup(summary, playoff)
  assertLineup(lineup, summary)
  const playoffIds = new Set(Object.values(playoff).flat())
  for (const c of lineup.candidates) assert.ok(playoffIds.has(c.combiId), `${c.name} は敗者復活戦に出る`)
  assert.ok(lineup.regular.length > 0)
})
