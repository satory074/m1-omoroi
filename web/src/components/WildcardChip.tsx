/**
 * ワイルドカード(準々決勝で敗退した組から投票で1組が準決勝へ進む枠)の勝者の印。
 * 勝者はビルドが scraper/overrides/wildcard.json から年度ファイル・要約に wildcard: true として付ける
 * (公式DBは勝者の準々決勝を後から「通過」に書き換える年が多いので、結果からは分からない)。
 */
export default function WildcardChip() {
  return (
    <span className="chip chip-wildcard">
      ワイルドカード
      <span className="sr-only">(準々決勝の敗退組から投票で準決勝へ)</span>
    </span>
  )
}
