# PriceScope

日本の物価589品目の値上がりランキング。消費者物価指数（全国）の全品目を
1年前・5年前と比べて、上がった順／下がった順に並べ替えます。
都市別の実価格（小売価格）つき。更新は月1回。

- 本番: https://daigorou-addon.github.io/pricescope/
- データ出典: 総務省統計局「消費者物価指数」「小売物価統計調査（動向編）」
  （[e-Stat](https://www.e-stat.go.jp/)）を加工して作成。
  商用利用可（出典表示が条件）。
- PriceScope は個人運営のサイトで、総務省統計局とは関係ありません。

## 仕組み

- `scripts/update.py` が統計局の公開CSV（キー・登録不要）と、
  e-Statの公開Excel（主要品目の都市別小売価格）を取得して
  `data/latest.json` を作ります。APIキーやアプリケーションIDは不要です。
- 1年前比・5年前比・推移線は、現行基準に接続した長期時系列指数（e-Stat公開ファイル）から計算します。基準年とファイルIDは取得時に自動判定します。5年前比などがほぼ空のデータは保存せず、更新を失敗させます。
- 更新は GitHub Actions（`update.yml`）で毎月19〜25日の13:37（日本時間）頃。
  時計役（Cloudflare Worker `github-cron-trigger`）から起こされ、
  GitHub側の定期実行は保険です。
- 画面は GitHub Pages の静的ページ＋生成JSONだけです。6言語対応
  （日本語・英語・韓国語・簡体中文・繁體中文・スペイン語）。
  品目名は日本語（英語表示時は英語名）です。

## 注意

- 季節品目など、その月に指数のない品目はランキングから除きます。
- 都市別の実価格がない品目（全国一律の料金など）もあります。
- 実価格は調査価格の平均で、店頭価格とは異なる場合があります。

---

# PriceScope (English)

A ranking of Japan's 589 Consumer Price Index items by how much they rose
or fell vs 1 year and 5 years ago, with actual retail prices by city.
Updated monthly.

- Site: https://daigorou-addon.github.io/pricescope/
- Data source: Statistics Bureau of Japan, Consumer Price Index and
  Retail Price Survey (via e-Stat), processed. Commercial use allowed
  with attribution.
- PriceScope is personally run and is not affiliated with the
  Statistics Bureau.
