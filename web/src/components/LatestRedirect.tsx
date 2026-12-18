import { Navigate } from 'react-router-dom'

import { useMeta, useYearSummary } from '../lib/api'
import { finalsLandingYear, liveFinalCandidate } from '../lib/liveFinal'
import { ErrorState, Loading } from './PageState'
import { finalsPath, yearPath } from '../lib/paths'

/**
 * /years と /finals を最新の年へ送る。ナビの「年度別」「決勝」はここを指す。
 * 決勝は、得点表がまだ無い最新の年に決勝進出が決まっていれば、その年(放送を見ながら採点するページ)へ。
 * 決めるのは lib/liveFinal.ts(事前描画の /finals/ の転送ページ prerender.mjs も同じ関数)
 */
export default function LatestRedirect({ kind }: { kind: 'years' | 'finals' }) {
  const { data: meta, isError } = useMeta()
  const candidate = kind === 'finals' && meta ? liveFinalCandidate(meta) : null
  const { data: summary, isPending: summaryPending, isError: summaryError } = useYearSummary(candidate)
  if (isError) return <ErrorState />
  if (!meta) return <Loading />
  if (candidate !== null && summaryPending && !summaryError) return <Loading />
  const year = kind === 'years' ? meta.latestYear : finalsLandingYear(meta, summary)
  return <Navigate to={year ? (kind === 'years' ? yearPath(year) : finalsPath(year)) : '/'} replace />
}
