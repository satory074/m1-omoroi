// 最終決戦であなたが入れる1票を localStorage へ保存する。年ごとに独立したキー m1:my-final:{年}。
//   {"v":1, "vote":"#id", "revival":"#id", "advanced":["#id", …]}
// 組のキーは「あなた」の点と同じ myScoreKey(`#{combiId}`)。
//   vote     … 1票を入れた組。決勝の得点表がある年は、公式の最終決戦の組に居るときだけ画面に出す(居なければ無かったことにする)
//   revival  … 放送中のページ(得点表が出る前)で、敗者復活戦を勝ち上がったと選んだ組
//   advanced … 放送中のページで、最終決戦に進んだと印を付けた組(MAX_ADVANCED 組まで)
// revival と advanced は放送中のページだけが使い、得点表が入った後は公式の顔ぶれを使う(残っていても害は無い)。
// 票数・優勝は公式のまま(あなたの票は足さない。見せるだけ)。サーバーには送らない。
// 下の純粋な関数は scripts/test-my-final.mjs が不変条件を確かめる。

export interface MyFinal {
  vote?: string
  revival?: string
  advanced?: string[]
}

/** 最終決戦に進む組の数の上限(2002年以降は3組。2001年は2組) */
export const MAX_ADVANCED = 3

const KEY_PREFIX = 'm1:my-final:'
const storageKey = (year: number) => `${KEY_PREFIX}${year}`

const isKey = (v: unknown): v is string => typeof v === 'string' && v.length > 0 && v.length <= 64

/** 保存されていた文字列を読む。壊れた JSON・型違い・多すぎる印は黙って捨てる(画面を落とさない) */
export function parseMyFinal(raw: string | null): MyFinal {
  if (!raw) return {}
  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch {
    return {}
  }
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) return {}
  const o = parsed as Record<string, unknown>
  const out: MyFinal = {}
  if (isKey(o.vote)) out.vote = o.vote
  if (isKey(o.revival)) out.revival = o.revival
  if (Array.isArray(o.advanced)) {
    const keys = [...new Set(o.advanced.filter(isKey))].slice(0, MAX_ADVANCED)
    if (keys.length > 0) out.advanced = keys
  }
  return out
}

/** 保存する形。空の項目は書かない */
export function serializeMyFinal(f: MyFinal): string | null {
  const out: Record<string, unknown> = {}
  if (f.vote) out.vote = f.vote
  if (f.revival) out.revival = f.revival
  if (f.advanced && f.advanced.length > 0) out.advanced = f.advanced
  return Object.keys(out).length === 0 ? null : JSON.stringify({ v: 1, ...out })
}

/** 1票を入れる。同じ組をもう一度押すと取り消す */
export function toggleVote(f: MyFinal, key: string): MyFinal {
  return { ...f, vote: f.vote === key ? undefined : key }
}

/**
 * 最終決戦に進んだ印を付ける・外す。MAX_ADVANCED 組を超えては付けない(そのときは何も変えない)。
 * 印を外した組に1票が入っていれば、票も消す(最終決戦に居ない組への票は残さない)
 */
export function toggleAdvanced(f: MyFinal, key: string): MyFinal {
  const cur = f.advanced ?? []
  if (cur.includes(key)) {
    return { ...f, advanced: cur.filter((k) => k !== key), vote: f.vote === key ? undefined : f.vote }
  }
  if (cur.length >= MAX_ADVANCED) return f
  return { ...f, advanced: [...cur, key] }
}

/**
 * 敗者復活を勝ち上がった組を選ぶ(undefined = 選ばない)。前に選んだ組に付けた最終決戦の印と1票は消す
 * (表から消える組の印が残ると、上限の3組を数え違える)。前の組の点は呼ぶ側が消す
 */
export function chooseRevival(f: MyFinal, key: string | undefined): MyFinal {
  const prev = f.revival
  if (prev === key) return f
  const next: MyFinal = { ...f, revival: key }
  if (prev) {
    next.advanced = (f.advanced ?? []).filter((k) => k !== prev)
    if (f.vote === prev) next.vote = undefined
  }
  return next
}

/** 表に出ている組(validKeys)だけに絞る。放送中のページで、表に無い組の印が上限を食わないように */
export function keepShown(f: MyFinal, validKeys: ReadonlySet<string>): MyFinal {
  const advanced = (f.advanced ?? []).filter((k) => validKeys.has(k))
  return {
    ...f,
    advanced,
    vote: f.vote && validKeys.has(f.vote) && advanced.includes(f.vote) ? f.vote : undefined,
  }
}

export function loadMyFinal(year: number): MyFinal {
  try {
    return parseMyFinal(window.localStorage.getItem(storageKey(year)))
  } catch {
    // プライベートブラウズ等でストレージ自体が使えない。印なしとして続ける
    return {}
  }
}

/** 保存する。全部空ならキーごと消す */
export function saveMyFinal(year: number, f: MyFinal): void {
  try {
    const s = serializeMyFinal(f)
    if (s === null) window.localStorage.removeItem(storageKey(year))
    else window.localStorage.setItem(storageKey(year), s)
  } catch {
    // 保存できなくても画面上の操作は続ける
  }
}
