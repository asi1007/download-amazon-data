# Amazon SP-API Data Downloader

## プロジェクト概要
Amazon Selling Partner APIとGoogle Sheetsを統合し、売上、価格、在庫、コスト、広告データの自動取得・集計を行う**GAS + Pythonハイブリッド**プロジェクト。新規ユースケースは Python (`py_src/`) で実装し、GAS 側は段階廃止していく方針。

## 技術スタック
- **GAS 側**: JavaScript (Google Apps Script), Jest, clasp
- **Python 側**: Pythonの要件は `pyproject.toml` を参照。 gspread, oauth2client, python-dotenv, requests
- **スケジューラ**: launchd (`~/Library/LaunchAgents/com.automation.download-amazon-data*.plist`)

## 開発原則
- コードはドメイン駆動設計 (DDD) に基づいて構造化
- 各ドメインは Entity, ValueObject, Repository, UseCase 層に分離
- 外部依存（GAS API）はインターフェース化し、モックでテスト可能に
- クラス名・モジュール名はドメインの言葉を使用
- 各関数の中で呼び出す関数の粒度は同じになるように実装 (SLAP原則)
- docstringは書かない。コード自体が自己説明的になるよう変数名で意図を明確化

## フォルダ構造
```
src/
├── domain/
│   ├── entities/           # エンティティ（Transaction, Item, AmazonAdData等）
│   ├── value_objects/      # 値オブジェクト（CostData, SalesInfo等）
│   └── repositories/       # リポジトリインターフェース
├── usecases/               # ユースケース（売上更新、在庫更新等）
├── infrastructure/
│   ├── api/               # SP-API呼び出し実装
│   └── sheets/            # Google Sheets操作実装
├── main.js                # 公開関数（エントリポイント）
├── updatePrice.js         # 価格更新機能
└── event.js               # イベントハンドラー
tests/
└── *.test.js              # テストファイル
```

## 主要ドメイン用語
- ASIN: Amazon Standard Identification Number（商品識別子）
- SKU: Stock Keeping Unit（在庫管理単位）
- SP-API: Amazon Selling Partner API
- FBA: Fulfillment by Amazon

## Google Sheets シートID
- 旧メインシート（GAS の SheetConfig 想定）: `1aAliE0u45YbMwcBMczrLrG82MRMjOVc999L3GWCUENE`
- 実運用シート（Python `.env` の `SPREADSHEET_ID`、GAS `SheetConfig.SHEET_ID`）: `1Z3P0iL19r3gA9-NG8x2e_42pGhrEs_wFMLWLbFvReAw`（売り上げ）
  - シート名: `売上/今` / `売上/日` / `Amazon広告` / `sales_data` / `納品状況`

## 主要な公開関数（GAS）
| 関数名 | 説明 | 定期実行 |
|--------|------|---|
| `updateYesterdaySalesNum()` | 昨日の売上データを更新 | **Python `daily` に移行済み** |
| `updateLastWeekSalesNum()` | 先週の売上データを更新 | **Python `weekly` に移行済み** |
| `downloadPrices()` | 競合価格情報を取得して記録 | **Python `daily` の `write_prices` に移行済み** |
| `updateInventoryStatus()` | FBA在庫状況を更新 | **Python `inventory` に移行済み** |
| `updateWeeklyCostSummary()` | 週次コスト集計を実行 | GAS のみ（手動） |
| `getAmazonAdData()` | 最新の広告データを取得 | GAS のみ（手動） |
| `updatePrice()` | シートで選択した行の価格を Amazon へ PATCH | GAS のみ（手動・メニュー） |

### GAS の時間主導型トリガーは全廃した（2026-08-13）

上表の移行済み4本のトリガーを削除した。**再作成しないこと。** 定期実行の正本は launchd（Python）。

削除した理由は二重実行だけではない。**GAS の失敗は誰にも通知されない。** launchd 側は
`notify-on-failure.sh` が拾って daily note に出るが、GAS は実行数の画面を見に行かない限り無音で死ぬ。
実際に認証切れで**7日以上エラー率100%のまま放置**されていた（Python 側が同じ処理をしていたため実害は無かった）。

### GAS の認証情報は Script Properties。`.env` とは別物

`AuthService.js` は `PropertiesService.getScriptProperties()` から `API_KEY` / `API_SECRET` /
`REFRESH_TOKEN` を読む。**`.env` を更新しても GAS には反映されない。**

SP-API credentials を更新したら Script Properties も必ず更新する
（[プロジェクトの設定](https://script.google.com/home/projects/1nzmywONXeGV05dsg_4oAKJZPWWUefKaMmikxib74yvykTG4y5k672rcr/settings)）。
忘れると LWA が `401 {"error":"invalid_client"}` を返し、`updatePrice()` など GAS 固有機能が使えなくなる。
切り分け手順は auto-memory `reference_sp_api_credentials_update_procedure.md`。

## Python エントリポイント (`main.py`)
| サブコマンド | usecase | 用途 |
|---|---|---|
| なし（デフォルト） | `UpdateRealtimeSalesUseCase` | 「売上/今」を更新 |
| `daily` | `UpdateDailySalesUseCase` | 昨日の売上を「売上/日」へ追記＋競合価格＋粗利益の見積を書く |
| `today` | `UpdateTodaySalesUseCase` | 本日の売上と粗利益の見積を「売上/日」へ毎時0分に上書き（**価格は書かない**、列が無ければ作る）|
| `weekly` | `UpdateWeeklySalesUseCase` | 週次売上集計 |
| `inventory` | `UpdateInventoryStatusUseCase` | FBA在庫を「納品状況」へ書き出し（GAS版の移植、2026-06-17 追加）|
| `ads` | `UpdateAdSalesUseCase` | 広告経由の売上個数と広告費を「売上/日」のラベル行へ書く（直近14日を毎日上書き）|
| `finances` | `UpdateActualGrossProfitUseCase` | 粗利益を実測手数料で上書きし、見積との差を「手数料乖離」へ出す（直近14日）|
| `ranks` | `UpdateCategoryRanksUseCase` | カテゴリ順位を「売上/日」の順位行へ書く（`--date` で日付指定）|
| `rival-prices` | `UpdateRivalPricesUseCase` | ライバルURL のいまのカート価格を「売上/日」の**ライバル価格**列へ書く（`--dry-run` あり）|

実行例（automation のルートから）
```bash
uv run ops/setup_python.py data-engineer/download-amazon-data
cd data-engineer/download-amazon-data
uv run --locked python main.py inventory
```

## 「売上/日」のFBA在庫

「納品状況」には全コンディションの明細を残し、Amazon の `condition` を「コンディション」列に出力する。
「売上/日」の `fba` 列は、同一ASINかつ `NewItem` の販売可能・受領中・転送中・処理中を合計する。
SKUの命名規則は一定せず、売上側のSKUが空欄でも新品在庫がある。SKUの接頭辞や売上側のSKUとの一致で判定しない。
新商品には既存の商品行から数式が引き継がれる。

## Python バックフィル用スクリプト
- `backfill_daily_sales.py` — 任意日付の「売上/日」バックフィル（複数日対応、`batch_update` でクォータ回避）
  ```bash
  uv run --locked python backfill_daily_sales.py 2026-06-18 2026-06-19
  ```
  - **同じ日付を再実行しても列は増えない**（既存列を見つけて上書きする）。取りこぼしの埋め直しに何度でも使える
  - **日付ごとに全 ASIN を1秒間隔で叩く。** 1日あたり約80秒かかるので、1か月分で40分見ておく
  - **日付列が無い日を渡すと最新列の位置に挿入され、並び順が壊れる。** 既に列がある範囲だけを渡す
  - 「売上/日」の日付列構造は auto-memory `reference_sales_daily_sheet_structure.md` 参照
- `backfill_ad_sales.py <開始> <終了>` — 広告経由・広告費（31日ずつに分割して Ads API を叩く）
- `backfill_operating_profit.py [--days N]` — 営業利益の数式を入れ直す（既定は全列）
- `recolor_price_changes.py [--dry-run]` — 売上個数セルの文字色を、記録済みの価格ノートから塗り直す

## 日次売上の取得と書き込み（v0.8.0〜）

`orderMetrics` は ASIN ごとに 1 リクエスト。75 ASIN で数分かかるため、途中の接続断で全体が落ちないようにしてある。

- **接続断・タイムアウトはリトライする。** `SpApiAuthenticator.request` が 429 / 403 に加えて `ConnectionError` / `Timeout` も再試行する（最大5回）
- **ASIN 単位の失敗は全体を止めない。** 失敗した ASIN だけを 1 度まとめて再試行する
- **再試行しても取れなかった ASIN はセルを空のままにする。** 結果 dict にキーを入れないことで、販売 0 件と取得失敗を区別する。**欠測を 0 と書かないこと**（0 を書くと後から欠測と見分けられない）
- **失敗が全 ASIN の 10% を超えたら `SalesFetchFailureError` で中断する。** 部分的に壊れた列を残さないため
- 欠測が出た日は `backfill_daily_sales.py <日付>` で埋め直す

### 書き込みは冪等。列を無条件に挿入しない

`ConnectionResetError(54)` は SP-API 側でも Google Sheets 側でも起きる。日次ジョブは SP-API 取得だけで4分かかるため、書き込み中に切断されると再実行のコストが高い。

- **対象日の列が既にあれば再利用し、無ければ挿入する**（`_resolve_column_for`）。同じ日付で何度実行しても列は増えない
- **列の挿入時に日付ラベル（行1・行4）も同時に書き込む。** 挿入だけ成功して落ちた場合、ラベルが無いと再試行時に見つけられず**列がもう1本入る**
- `_open_spreadsheet` / `write_sales_nums` / `write_prices` は `@retry_on_transient_error` で最大3回リトライする（30秒→60秒の指数バックオフ）。SP-API の再取得は挟まないので、4分の取得結果を捨てずに書き込みだけやり直せる
- **リトライ対象は「切断」だけではない。** Sheets 側は `requests` の例外ではなく `gspread.exceptions.APIError` で 503 を返す。`RETRIABLE_STATUS_CODES`（429 / 500 / 502 / 503 / 504）のみ再試行し、**403・404 は即座に上げる**（権限エラーやシートID誤りを再試行しても無駄で、無限リトライの温床になる）
- **シートを開く処理にもリトライが要る。** 2026-08-15 の日次ジョブは `client.open_by_key()` が 503 を返して落ちた。書き込み側だけ守っても、その手前で死ぬと 1 日分の列が丸ごと欠ける
- **gspread に自動リトライを仕込まないこと。** `BackOffHTTPClient` は experimental かつ 403 で無限リトライする既知問題がある。urllib3 の read リトライも、レスポンス読み取り中の切断では列の二重挿入を招く

### 同じ ASIN が複数行にあることを前提にする

「売上/日」の A列には**同じ ASIN が複数行に登場する**（2026-08-09 時点で `B0FBSCPJJH` が 7・8 行目、`B0F5P3RM78` が 13・56 行目）。

- `SalesSheet._asin_to_rows` は **ASIN → 行番号のリスト**。`dict[str, int]` に戻すと後の行が前の行を上書きし、**先に出てくる行が毎日空のまま**になる（実際にそうなっていた）
- 販売数・価格は重複した**全行に**書く
- `get_asin_list()` の戻り値は重複を除いたユニークな ASIN。SP-API へ同じ ASIN を2回問い合わせないため
- **総売上（3行目）はユニーク ASIN で合算する。** ASIN リストをそのまま回すと重複分が二重計上される

### 列の書式

日付ラベル（行1・行4）と総売上（**行2**）の `numberFormat` は、**書き込みのたびに `apply_column_formats()` で明示適用する**。列挿入時の隣接列からのフォーマット継承には依存しない（継承が効かず、シリアル値のまま表示される事故があった）。

**総売上（行2）はセルに円のまま書き、表示だけ千円単位にする**（`#,##0,"千円"`）。値を 1000 で割って書かないこと。他シートからの参照が円前提であり、Sheets の数値書式はカンマ1個で 1/1000 にスケールできるため、値を変える必要がない（万円単位は 10^4 で書式では表現できない）。

### 集計行は 行2=売上合計 / 行3=利益合計 / 行4=利益率（2026-09-10〜）

日付列は毎日増えて位置が動くため、**どちらの数字かは列の位置では分からない。上下の並びで見分ける。**
売上を上、利益をその下、利益率をさらに下に置く。

**行構成の正本は `shared/sales-data` の `layout.py`。** このリポジトリは行番号を持たない。

```python
SUMMARY_ROWS_IN_ORDER = ("総売上", "営業利益の合計", "利益率")   # ← 行を足すならここ
HEADER_ROW = DATE_LABEL_ROW + len(SUMMARY_ROWS_IN_ORDER) + 1    # = 5
```

- 2026-09-09 に売上と利益の上下を入れ替えた（それまでは行2が利益、行3が売上）
- 2026-09-10 に**利益率**（行4）を足し、ヘッダー行が 4 → **5** になった。既存の87列も移行済み
- **利益率は値を持たず `=IF(<列>$2=0,"",<列>$3/<列>$2)` で導く。** 売上合計と利益合計の
  どちらが後から更新されても追従する（営業利益が数式なのと同じ考え方）。売れていない日は
  総売上が0なので、そのまま割ると `#DIV/0!` が並ぶ
- **GAS 側（`updatePrice.js` / `CostDataReader.js`）は Python ライブラリを使えないので値を写している。**
  行を足したら**必ずここも直す**。忘れると `updatePrice()` が誤った行を掴んで Amazon に価格を PATCH する

### データ取得時刻は「目標販売数」列の行2に書く（v0.19.0〜）

当日列は `today` が毎時0分に上書きするため、値だけでは「いつ時点の数字か」が分からない。
`write_sales_nums` は**日付列ではなく**、位置の動かない「目標販売数」列の**行2**（`FETCH_TIME_ROW`、
売上合計と同じ行）へ書き込み時刻を **`HH:MM`（JST）** の文字列で書く。
**「取得」の文字は付けない**（2026-09-09〜。何の時刻かは位置で分かる）。
**日付も書かない**（バックフィルした列で日付と紛らわしくなるため、あえて時刻のみ）。
**過去日のバックフィルでは書かない**（今日の更新時刻が壊れる）。

**ASIN の個数書き込みは予約行（行1〜4）をまとめて避ける（`row > HEADER_ROW`、v0.19.2〜）。**
`get_asin_list()` は A列が10文字の文字列というだけで ASIN 行を判定しており、**ASIN が5行目以降にある
保証はコード上どこにも無い**（実運用でそうなっているだけの慣習）。仮に ASIN がこれらの予約行と同じ行に
来ても、ガードにより個数が上書きされることはない。このガードがあるため、`requests` に行1・行2・行4・
ASIN行のどれを先に積むかという**順序には依存しない**（v0.19.1では `TOTAL_AMOUNT_ROW`/`FETCH_TIME_ROW`
の2行だけを列挙するガードだったため行1・行4は無防備で、順序に依存する同じ罠が残っていた。
`row > HEADER_ROW` は「行1〜4は予約、ASINは5行目以降」という構造そのものを表現しており、
個別列挙より漏れが無い）。

**`write_prices` にも同じガードがある（v0.19.2〜）。** `write_prices` は `write_sales_nums` と同じ
`self._asin_to_rows` を回すため、ASIN が予約行に来た場合は価格列の値だけでなく、日付列のセルへ
**ノートと背景色**（値下げ=赤／値上げ=水色）まで書き込んでしまう。これは人が直接見るシートに
目に見える誤りとして出るため、`write_sales_nums` と同じ `row > HEADER_ROW` で対象行そのものを
`targets` から除外している。

### 価格の前日比較は「セルの値」ではなく「セルのノート」を読む

日付列の1つのセルに2つの情報が入っている。**取り違えると比較が成立しない。**

| 場所 | 内容 |
|---|---|
| セルの値 | その日の**売上個数**（0, 1, 2…） |
| セルのノート（コメント） | その日の**価格**（`379.0`, `2544.0`…） |

`write_prices` は前日列のノートを `get_notes(grid_range=...)` で読み、当日価格と比べて**値下げなら赤字・値上げなら青字**（いずれも太字）にする。**セルの値（`worksheet.get`）を読んではいけない。** 価格は個数より必ず大きいため、全 ASIN が「値上げ」判定になり列全体が同じ色になる（GAS の `getNote()` を移植時に `.value` と取り違えて実際にそうなっていた。2026-08-12 修正）。

### 価格変動は背景色ではなく文字色で出す（2026-09-08〜）

**売上個数セルの背景は条件付き書式（個数のカラースケール）が占有している。**
条件付き書式は直接指定の背景色を上書きして表示するため、**背景に塗っても画面には出ない**。
2026-08-12 から 2026-09-08 まで、値下げ=赤・値上げ=水色の背景を書き込み続けていたが
**一度も表示されていなかった**（見えていた赤・青は個数の多寡を表すグラデーション）。

文字色ならカラースケール（背景のみを塗る）と共存し、個数の多寡と価格変動を同時に読める。

**塗る前に対象セルの書式をリセットする**（`_reset_price_change_style`）。挿入した列は隣接列から
書式を継承するため、リセットしないと価格が動いていない ASIN に前日の色が残る。`format` は
`userEnteredFormat` にマージするだけで消せないので、`repeatCell` + `fields` を使う。
**`fields` は `backgroundColor` と `textFormat.foregroundColor` / `foregroundColorStyle` /
`bold` だけを列挙する**（`userEnteredFormat.textFormat` ごと消すとフォントサイズまで戻る）。

前日のノートが無い日（実行が落ちた日）は比較せず色を付けない。欠測を「変化なし」と描き分けられなくなるため。

過去列の塗り直しは `recolor_price_changes.py`（`--dry-run` あり）。ノートに残った価格だけで
再現できるので、当時の価格を取り直す必要はない。**変化なしのセルは触らない** — 当日列を毎回
書き直す `write_prices` と違い、過去列は手で色を付けている可能性がある。

> **Web アプリへの移行を前提にした仕様書:**
> [`docs/superpowers/specs/2026-09-07-sales-daily-sheet-spec.md`](docs/superpowers/specs/2026-09-07-sales-daily-sheet-spec.md)
> — グリッド構造・列カタログ・データの出どころ・色の意味・API の制約・過去の事故を
> シートを見なくても再現できる粒度でまとめてある。**シートの構造を変えたらここも直す。**

## 「売上/日」は ASIN 1件につき6行（v0.44.0〜）

各 ASIN 行の直下に**ラベル行が4本**並ぶ。A列は空、商品名列にラベル名が入り、
背景色は**行全体ではなく A列〜商品名列のみ**を薄いグレーで塗る。

| # | ラベル | 中身 | 書くのは | 色 |
|---|---|---|---|---|
| 0 | （ASIN行） | その日の売上個数。ノートに価格 | `main.py daily` / `today` | 背景=うすい赤→白→青（中央値が白）／文字=値下げ赤・値上げ青 |
| 1 | `営業利益` | **数式** `=IF(粗利益="","",粗利益-N(広告費))` | 粗利益を書くたびに入れ直す | 赤字=濃い赤／0円=白→濃い青（商品ごと） |
| 2 | `広告経由` | 広告経由の売上個数 | `main.py ads` | うすい赤→白→青（中央値が白） |
| 3 | `粗利益` | 売上 −（販売手数料 + FBA手数料 + 原価）× 個数 | `main.py daily` / `today` / `finances` | 黄=見積 / 白=確定 |
| 4 | `広告費` | その日の広告費 | `main.py ads` | — |
| 5 | `順位（カテゴリ名）` | カテゴリ内の順位 | `main.py ranks` | うすい青←最上位・最下位→うすい赤 |

**#2〜#5 は行グループで折りたたむ**（`apply_row_groups.py`）。たたんだ状態でも
ASIN行（売上個数）と営業利益が並んで見えるよう、営業利益を先頭に置いている。

**ブロックの起点は必ず先頭ラベル（営業利益）から取る。** 「広告経由の1つ上が
ASIN行」と決め打つと、ラベルを並べ替えたときに別の行を掴む。実際に行の高さで
これをやり、**72件の ASIN 行を 10px に潰した**。並べ替えは `reorder_label_rows.py`
（行ごと移動するので中身と書式は失われない）。

**行1〜3は予約行。** 行1と行4が日付、**行2が総売上**、**行3が営業利益の合計**（`SUMIF` で
商品名列を引く）。いずれも千円表示。データ取得時刻は日付列ではなく「目標販売数」列の行2。

**ラベル行は ASIN 行の半分の高さにする**（`apply_row_heights.py`。`insert_label_rows.py`
が挿入後に自動で実行する）。挿入した行は ASIN 行と同じ高さで入るため、縮めないと
1商品が縦に長くなりすぎる。

**ラベル行は背景（うすい灰色）だけでなく文字色も黒で固定する。** 挿入した行は直前の
商品行から文字色を受け継ぐため、手で黄色を付けた商品ブロックでは灰色の背景に黄色の
文字が乗って読めなくなる（実際に `順位（メンズファッションヘッドバンド）` など
13行がそうなっていた）。`foregroundColorStyle` まで書くこと。`foregroundColor` だけだと
スタイル側に残った黄色が勝つ。既存行の塗り直しは `insert_label_rows.py --repaint`
（`--dry-run` あり。ラベル行を A列〜商品名列まで塗り直す。冪等）。

2026-09-06 時点で **77商品 × 5行 + 見出し8行 = 393行**。

- **営業利益は値ではなく数式で持つ。** 粗利益と広告費のどちらが後から更新されても
  追従し、書き込む順序に依存しない。広告費が空の日は `N()` が 0 として扱う
- **日付列が作られた直後は数式が無い。** `write_gross_profit` /
  `write_actual_gross_profit` が粗利益を書くたびに入れ直す。既存列の埋め直しは
  `backfill_operating_profit.py`
- **グラデーションは悪い=赤・良い=青でそろえ、行の種類は色味の濃さで見分ける。**
  個数はうすい赤→青、営業利益は濃い赤→青
- **個数は直近30日の中央値を白に置く**（2026-09-08〜）。ふだんより売れた日が青、
  売れなかった日が赤になる。MIN〜MAX の2点だと「その商品にとって普通の日」が
  色から読めず、たまたま突出した1日があると他の全日が白側に潰れていた。
  暦の1ヶ月ではなく30日固定にしているのは、月初に数日ぶんしか残らないと
  その数日の出来不出来で白の位置が飛ぶため
- **中央値が0の行は midpoint を置かず、0を白にした白→青の2点にする。** midpoint に0を
  置くと minpoint（MIN=0）とぶつかって赤が一切出ない。2026-09-08 時点で ASIN行の
  **23/74** が該当する（大半は在庫切れ・廃番で30日間まったく売れていない）
- **ASIN行と広告経由行は別ルールにする**（2026-09-08〜）。以前は1つの規則に両方の
  範囲を入れていたが、広告経由は総売上より必ず小さいため、総売上の中央値を白に
  すると広告経由行がまるごと赤に沈む。それぞれ自分の行の中央値を白にする
- **個数も営業利益も商品ごとのスケール。** 商品ごとに桁が違い（日次200個 と 数個）、
  1つに載せると規模の小さい商品がすべて同じ色になる。営業利益は 2026-09-08 まで
  全商品で1つのスケール（1000円=白〜1万円=最も濃い青）だったが、それだと規模の
  小さい商品が好調な日でも白のままで、その商品の中での良し悪しが読めなかった
- **営業利益は 0円 = 白、その商品の最大益 = 濃い青。** MIN を白にすると「最も薄利な日」が
  白になり、黒字か赤字かが色から読めない。赤字の日はグラデーションではなく
  `booleanRule`（`NUMBER_LESS 0`）が濃い赤 + 白太字で塗る（規則の順序で勝たせている）
- **粗利益にはグラデーションを掛けない。** 条件付き書式は直接指定の背景色を上書きする
  ため、掛けると「黄色=見積 / 白=確定」が見えなくなる
- **掛け直しは `main.py daily`（毎日 1:00）の末尾で自動実行する**（2026-09-08〜）。
  中央値は日々動くので、手で `apply_gradients.py` を叩く運用では実行した日の
  中央値のまま古びる。単発で掛け直したいときは従来どおり `apply_gradients.py`
- **自分が入れた規則だけを消す。** 以前は全件削除していたため、シートに元からあった
  条件付き書式を巻き込んで消し、下地の直接指定が露出した（S〜X列・AM列）
- **新しい ASIN を足したら掛け直しが要る。** 規則は行ごとに作るため、追加された行には
  規則が無い。日次ジョブが翌日に拾うが、その日のうちに色を付けたいなら手で実行する
  （行グループの折りたたみ `apply_row_groups.py` も同じ）

- **ラベルの順序と本数は3箇所で一致していなければならない。** `label_rows.ROW_LABELS_IN_ORDER`、
  `insert_label_rows.py`（既存行の移行）、そして**別リポジトリの**
  `marketar/listing-creator/src/usecases/sales_sheet_row.py` の `LABEL_ROWS_IN_ORDER`
  （新商品の行を挿入する側）。import で保証できないので、それぞれのテストで順序を固定している。
  ここがずれると**新商品だけ永久に空欄**になる（実際に2行挿入のまま放置されていた）
- **粗利益・広告費が1行も書けなかったら例外を投げる。** launchd の失敗通知は終了コードでしか
  鳴らないため、0件で正常終了すると Slack にも daily note にも出ず何週間も気づけない
  （`GrossProfitRowsNotFoundError` / `AdCostRowsNotFoundError`）。一部の ASIN だけ欠けている
  場合は書ける分を書き、欠けた ASIN を結果に載せて標準出力へ出す
- **粗利益は黄色の背景で「見積」を表す。** 手数料はシートの列（SP-API の手数料見積）から取る。
  実測（Finances API）への置き換えはまだ実装していない
- **粗利益は `write_prices` の後に書く。** `UnitCostReader` は原価列のヘッダー名で列を引くため、
  ヘッダーが変わると `ValueError` で落ちる。先に置くとその日の価格列と値下げ/値上げの色まで
  巻き添えで失われる
- 数値書式は粗利益・広告費とも `#,##0.0,`（1,240 → `1.2`）。**単位の文字は付けない**

## 粗利益の実測（v0.31.0〜）

`main.py finances`（毎日 3:00、`com.automation.download-amazon-data-finances`）が
**直近30日**の粗利益を実測手数料で上書きし、見積との差を「手数料乖離」シートへ出す。

### 実測は約7日遅れて出てくる（窓を30日にしている理由）

`financialEvents` は**精算期間（settlement）単位で確定する**ため、出荷しても
すぐには返ってこない。2026-09-06 に取得したとき、**8/30 以降の実測は丸ごと0**だった
（4商品すべて同じ形）。

さらに、注文日から数日遅れて出荷される分の手数料は次の精算に入る。8/23 に注文された
149個は**全て出荷済み**（レポートの `item-status` で確認、キャンセルは0）なのに、
10日経っても2個分が未計上だった。古い日ほど充足率は高いが 100% には届かない。

| 8/23 | 8/27 | 8/28 | 8/29 | 8/30以降 |
|---|---|---|---|---|
| 99% | 91% | 71% | 22% | **0%** |

**14日窓ではこれが確定する前に対象から外れ、永久に埋まらない。** 30日あれば各日に
精算2回分の猶予ができ、古い半分は完全に確定して白になる。

### なぜ要るか

見積の手数料は**特定の商品で大きく外れる**。2026-08-20〜08-27 の実測（51商品・5,904個）で、
合計は **+3.4%（実測のほうが高い＝粗利益が過大）**、商品単位では **+53% 〜 −36%**。
51商品のうち5%以上ずれたのが17商品、10%以上が8商品で、3商品は誤差ゼロだった。
「全体が数%ずれる」のではなく、サイズ区分の変更などで**個々の商品の見積が古くなっている**。

### 未出荷分は見積のまま

粗利益の3項は数える母集団が違う。売上は**注文**ベース、実測手数料は**出荷**ベース。
未出荷の注文には手数料イベントが無いので、実測だけで引くと手数料が過小になり
**利益が過大に出る** — しかも「確定した数字」に見えるタイミングで。

```
粗利益 = 売上 − 実測手数料 − 返金された売上
        − (販売手数料 + FBA手数料) × 未出荷個数     ← 見積
        − 原価 × 販売個数
```

- **売上は orderMetrics に統一する。** Finances の `Principal` と orderMetrics の
  `totalSales` は税の扱いが違うため、混ぜると金額の定義まで食い違う。実測に
  置き換えるのは**手数料の項だけ**
- **未出荷個数は 0 と販売個数の間に収める。** 返金は `quantity` を負にするため、
  素朴な引き算だと販売個数より多い未出荷が出る（実測が返金だけの日は負になる）
- **`orderMetrics` の個数は注文レポートの行数合計と完全に一致する。** 実測との差は
  キャンセルではない（実測期間中のキャンセルは0件だった）
- 原価は実測できないので、出荷済み・未出荷とも売上/日 の `原価` 列を使う

### 黄色は「まだ動く」を表す

- **その日その商品の全個数に実測が付いたときだけ黄色を外す。** 白 = 確定
- **売れた日に実測が1件も無いのを白にしてはいけない。** 取得できていないだけ
  かもしれず、黄色のまま残すほうが正直。売れていない日は確定させるものが無いので白
- 黄色を外すのは `repeatCell` + `fields: userEnteredFormat.backgroundColor`。
  `#,##0.0,` の数値書式は残る

### 差の抽出

上書きするだけでは**見積は永久に古いまま**になる。差を見て人が直せるようにする。

**「手数料乖離」シート** — 毎回上書き。**FBA手数料と販売手数料を分けて**出す。

| 手数料 | 価格連動 | 差が出たときの意味 |
|---|---|---|
| FBA手数料 | **しない** | **シートの列が古い** |
| 販売手数料 | **する** | セール中なら当然下がる。列が古いとは限らない |

合算すると区別できない。実例（`B0F37S31GY`、95個）は実測 FBA **252円**/個・
`Commission` **37.2円**/個・`ShippingChargeback` 6.9円/個 に対し、シートは
FBA 318円・販売手数料 189円。見積の189円は「1,149円 × 15% × 1.1」だが、実測の37円は
「667円 × 5%」に一致する。**低価格帯の手数料率が適用され、FBA手数料も同時に下がっている。**
`ShippingChargeback` のようにシートに対応する列が無い手数料もある。

**粗利益セルのノート** — 上書き前の見積を `見積 3,900 / 実測 3,750` の形で残す。
乖離シートは直近30日しか持たないので、日ごとの履歴はここに残る。

### 実測イベントの読み方（実物で確認済み）

| | 出荷 | 返金 |
|---|---|---|
| リスト | `ShipmentEventList` | `RefundEventList` |
| 明細 | `ShipmentItemList` | `ShipmentItemAdjustmentList` |
| 手数料 | `ItemFeeList`（負） | `ItemFeeAdjustmentList`（戻しは正・返金手数料は負が混在） |
| 売上 | `ItemChargeList` の `Principal` | `ItemChargeAdjustmentList` の `Principal`（負） |
| 個数 | `QuantityShipped` | `QuantityShipped` — **返金でも正の値**。符号は自分で反転する |

2026-08-20〜08-27 の実績で出荷 5,156件・返金 41件（0.8%）。

- **`PostedBefore` は「2分前」より新しいと 400 になる。** 窓の開始から5分前までを取る
- **注文日は `getOrders` から取ってはいけない。** レート制限が **1分あたり1リクエスト**
  （バースト20）で、14日分の約100ページに100分かかる（実際に 429 で落ちた）。
  Reports API の `GET_FLAT_FILE_ALL_ORDERS_DATA_BY_ORDER_DATE_GENERAL` なら
  1リクエスト + ポーリングで済む（実測で1日1,372行を約20秒、圧縮なし、
  `purchase-date` は既に `+09:00`）。**日本のフラットファイルは cp932**
- **`NextToken` は `PostedAfter`/`CreatedAfter` と排他。** 併記すると2ページ目だけが
  本番で落ちる（ユニットテストは transport をモックするので気づけない）
- **実測が1件も取れなければ例外を投げてシートに触らない**（`EmptyFinancesResultError`）。
  ロールが外れている・API障害のときに見積を壊してはいけない
- 実測は出荷日、シートの列は注文日。`getOrders` で注文ID→注文日を作ってから足す。
  窓の外で注文された分は書き換える列が無いので落とす
- Finances は `SellerSKU` しか返さないので、売上/日 の `SKU` 列で ASIN に引き直す。
  同じ ASIN の2行に別の SKU が振られていることがあるため **SKU を鍵にする**

### やっていないこと

- 14日より前の遡及。返金や調整が後から来ても反映しない
- 原価の実測化。仕入値は SP-API から取れない
- 見積そのものの自動更新。**乖離シートを見て人が直す**（自動で書き換えると
  どの商品の見積が壊れているのか分からなくなる）

## カテゴリ順位（v0.47.0〜）

`main.py ranks`（毎日 22:00、`com.automation.category-rank`）が SP-API カタログの
`salesRanks` を取り、`順位（カテゴリ名）` 行へ書く。

- `classificationRanks`（例: ジュエリー収納 60位）を優先し、無ければ
  `displayGroupRanks`（例: ホーム＆キッチン 19888位）で代用する
- **カテゴリは一度記録したものを追い続ける。** 商品によっては複数カテゴリに順位が付くため、
  毎回「一番良い順位」を選ぶと日によってカテゴリが入れ替わり、時系列が意味を失う。
  引き継ぎ元は**ラベル名**（`順位（ジュエリー収納）`）。既にカテゴリがあればそのカテゴリの
  順位を探し、無いときだけ最上位を採る
- **順位が付いていない日は空欄のまま。** 0 を書くと「1位より下」に見える
- **日付列は作らない。** 列を作るのは `main.py daily` の責務で、無い日はスキップする
- **カタログが1件も返らなければ例外を投げてシートに触らない**（`EmptyCatalogResultError`）。
  取得できていないだけの状態で順位を消すと、実際に圏外へ落ちたのか区別できなくなる

### ラベル判定は順位だけ前方一致

順位行のラベルにはカテゴリ名が入る。`bind_label_rows` と `insert_label_rows.py` の
突き合わせは `matches_label` を通すこと。**完全一致のままだとカテゴリ名付きの順位行を
「無い」と判定し、`insert_label_rows.py` の実行のたびに1本ずつ増える。**

2026-09-09 に独立プロジェクト `marketar/category-rank` から統合した。同じシートの同じ行を
扱う処理を2箇所に分ける理由が無く、統合すれば `label_rows` を import できてラベル判定を
再実装せずに済む。旧「カテゴリランキング」シート（gid `533865782`）は履歴を売上/日 へ
移してから削除した（8/24〜9/8 の16日分・1136セル）。

## ライバル価格（v0.54.0〜）

`main.py rival-prices --with-sales`（毎週月曜 10:20、`com.automation.download-amazon-data-rival-prices`）が
売上/日 の **ライバルURL** 列にある商品の**いまのカート価格**を **ライバル価格** 列へ書く。
`--with-sales` で Keepa の月販を **ライバル売れた数** 列へ更新する。URL と同順で改行区切りにし、月販が揃わない行は元の値を残す。

1つのセルに URL が複数入るので、**改行で区切って1本ずつ扱い、価格も同じ並び順で改行区切りにする**。
実データには3本入っている行もあるため、本数は固定していない。

- **価格は `competitivePrice` ではなく `items/{asin}/offers` から取る。** 他社商品では
  `competitivePrice` の `CompetitivePrices` が空で返ることが多い（実データで確認）。
  offers なら実データ25件すべてでカート価格が取れた
- **offers は 20 件ずつの batch（`/batches/products/pricing/v0/itemOffers`）で叩く。**
  1 ASIN ずつだと `SpApiAuthenticator` が毎リクエスト2秒待つため 82 件で 150 秒かかった。
  **実測のレート制限は 0.1 req/sec（10秒に1回）** なので、バッチの間は10秒空ける
- **ASIN は `body.payload` ではなく `request.Asin`（リクエストの写し）から引く。**
  個別レスポンスが失敗すると payload が空になり、並び順に頼ると以降の価格が別の商品へずれる
- **個別レスポンスの 400/404 だけをスキップする。** 429 や 403 を「価格が取れなかった ASIN」と
  して飛ばすと、待てば取れたはずの商品が黙って古い値のまま残る（`SpApiBatchItemError`）
- **`ListingPrice` を使う。** `LandedPrice` はポイント分を引いた額で、商品ページの表示価格と食い違う
- **カートが付いていない商品は最安値（`LowestPrices`）で代える**
- **1本でも価格が取れなかった行は書き換えない。** 位置がずれた値を混ぜるより、古い値を残して
  標準出力に理由（出品が無い ASIN / ASIN が取れない URL）を出すほうが後から直せる
- **対象行があるのに価格が1件も取れなければ `EmptyRivalPricesError` で落とす。** 認可切れや
  API 障害を「全行スキップ」として正常終了させると、launchd の失敗通知が鳴らないまま
  古い価格が残り続ける
- **値が変わらない行は書かない**（クォータ節約）。書式だけ違う手入力（`699`）は `¥699` に揃える
- **`RAW` で書く。** この列は `¥699` という**文字列**で運用されている（`FORMULA` で読んでも
  `¥699` が返る）。`USER_ENTERED` だと1件のときだけ通貨数値になり、複数件（改行区切り）と型が食い違う
- **隣の「ライバルセール」列は触らない。** あちらは手入力で、「無し」「無印安く出してきて厳しいかも」
  のようなメモも入っている

### 短縮URL（amzn.asia）は Location ヘッダだけ見る

ライバルURL の多くは共有用の短縮URL で、ASIN が URL に含まれない。`AmazonShortUrlResolver` が
転送先から ASIN を取る。**既定の User-Agent だと 503 が返る**のでブラウザのものを送る。

- **転送を追従させない（`allow_redirects=False`）。** 追従すると商品ページ本体まで落ちてきて
  **1本あたり 1.6〜2.5MB・約2秒**かかる。`Location` ヘッダだけ見れば **0.15 秒**で済む
  （36本で 70秒 → 5秒）。追従版では弾かれていた URL が、軽いリクエストにしたら通るようにもなった
- 転送先に ASIN が無いときだけ次をたどる（上限3回）

解けなかった URL は結果に入れない。呼び出し側が「その行は書き換えない」と判断できる。

### ASIN はパスの `/dp/` 直後だけを見る

クエリ文字列にも `crid=2Z4AUKC0DE` のような10桁の英数字が現れるため、素朴な
`[A-Z0-9]{10}` では誤検出する。`/dp/` `/gp/product/` `/gp/aw/d/` の直後と、
セルに ASIN が直書きされた行（実データに1件ある）だけを拾う。

## 広告経由の売上個数（v0.15.0〜）

`main.py ads` が Amazon Ads の `spAdvertisedProduct` レポート（DAILY）から
`unitsSoldSameSku14d` と `cost` を取り、`広告経由` 行と `広告費` 行へ書く。
資格情報の読み込みは `load_ads_credentials(path)`
（`py_src/infrastructure/api/ads_credentials_loader.py`）。

- **日付列は作らない。** 列を作るのは `main.py daily` の責務で、広告ジョブは既にある列に
  書き足すだけ。無い日付はスキップする
- **毎日、直近14日分を上書きする。** 広告の成果はクリックから14日後まで加算されるため、
  昨日分を1回書いて終わりにすると全ての過去日が過小のまま固定される
- **レポートに現れなかった ASIN には 0 を書く。** 空欄のままにすると「広告未出稿」なのか
  「取得に失敗した」のか後から見分けられないため
- **日次売上ジョブとは別ジョブにする設計**（`com.automation.download-amazon-data-ads`、毎日 2:00）。
  日次売上は SP-API だけで4分かかり10%失敗で中断する設計で、ここに Ads のレポート生成待ちを
  足すと片方の失敗が両方を巻き込む
- 資格情報は `data-engineer/dwld-ad-data/.env` を参照する（SP-API とは**別の** refresh_token）
- ラベル行は「A列が空 かつ 商品名列がラベル名 かつ 直前に ASIN 行がある」で特定する。
  位置だけに頼っていないので、空行が紛れ込んでも誤って書かない
- **既存行**にラベル行を足すのは `insert_label_rows.py`（冪等。`--dry-run` あり）。
  期待するラベル列と既存行を先頭から突き合わせるので、**途中への挿入**にも対応する
  **新商品**は `marketar/listing-creator/write_sales_sheet.py` が4行まとめて挿入する
- **広告経由の個数は同じ日の売上個数を超えないのが原則だが、少数は超えてよい。**
  売上個数は「注文日」、広告経由の個数は「クリック日」（14日以内の購入を加算）に紐づくため、
  クリックと購入が別日にまたがると超えることがある。実データ（77 ASIN × 14日 = 1078セル）で
  超えたのは **20セル（1.9%）**、いずれも数個の差。**大半のセルで超えていたら指標の取り違い**
- **レポートが `COMPLETED` かつ0行のときは書き込まない。** `AMAZON_PROFILE_ID` の誤り・スコープ変更・
  Amazon側障害だと、取得自体は失敗せず全日付・全ASINに0が書き込まれてしまう（欠測ゼロ埋めと見分けがつかず、
  翌日以降も自己修復しない）。`UpdateAdSalesUseCase` は指定範囲全体で1行も返らなかった場合
  `EmptyAdsReportError` を投げてシートに触らない。範囲内のどこか1件でも実データがあれば
  （値が0の行を含めて）書き込みは進む
- **日付列が無い日はスキップし、スキップした日数を最後に出力する。** `write_ad_metrics` は書き込みセル数に加えて
  スキップした日付の一覧を返し、`main.py ads` とバックフィルの両方がコンソールへ出す。
  01:00 の売上ジョブ（日付列を作る）が落ちた日は、02:00 の広告ジョブがその日をスキップしたことが
  ここで分かる
- **01:00 の売上ジョブが落ち、その日付列が14日以上経ってからバックフィルされた場合、広告ジョブの
  直近14日ローリング窓は既にその日を通り過ぎており、該当の広告行は永久に空欄のまま残る。** この系の
  「欠測に0を書かない＝空欄は取得失敗」という前提と衝突して見えるが、実際には取得済みの範囲を
  対象外にしただけ。直すには手動で `backfill_ad_sales.py <その日> <その日>` を実行するしかない

## launchd スケジュール
| plist | 実行 | スケジュール |
|---|---|---|
| `com.automation.download-amazon-data.plist` | `main.py`（リアルタイム売上） | 30分ごと |
| `com.automation.download-amazon-data-daily.plist` | `main.py daily`（昨日の売上＋競合価格） | 毎日 1:00 |
| `com.automation.download-amazon-data-today.plist` | `main.py today`（本日の売上を上書き、価格は書かない） | 毎時0分 |
| `com.automation.download-amazon-data-ads.plist` | `main.py ads`（広告経由の売上個数と広告費） | 毎日 2:00 |
| `com.automation.download-amazon-data-finances.plist` | `main.py finances`（粗利益を実測で上書き＋手数料乖離） | 毎日 3:00 |
| `com.automation.download-amazon-data-inventory.plist` | `main.py inventory` | 毎日 23:00 |
| `com.automation.update-weekly-sales.plist` | `main.py weekly` | 月曜 9:00 |
| `com.automation.download-amazon-data-rival-prices.plist` | `main.py rival-prices --with-sales`（ライバル価格・月販） | 毎週月曜 10:20 |

**`today` と `daily` は 1:00 に重なるが、通常は衝突しない。** 0:00 の `today` 実行で当日列（今日）が
先に最左へ作られ、1:00 の `daily` は昨日の列（既存の別列）を解決して書くため、書き込み先の列が
分かれる（`write_sales_nums` が対象日ごとに列を解決し、`write_prices` はその解決済み列を共有する。
詳細は本ファイル上部の列書式の節および `py_src/infrastructure/sheets/sales_sheet.py` 参照）。
衝突しうるのは「0:00 の `today` が落ちて当日列が未作成、かつ前日以前の列作成も失敗している」
という複合障害のときだけ。

```bash
launchctl start com.automation.download-amazon-data-inventory  # 手動即時実行
launchctl list com.automation.download-amazon-data-inventory   # 状態確認
```

ログ: `launchd.log` / `launchd.err` / `launchd-inventory.log` / `launchd-inventory.err`

## SP-API 認証情報の管理
- Solution Provider Portal の `download_sales_data` アプリ（ID `amzn1.sp.solution.5b32c349-575e-45ce-88bb-439d57bf94c1`）で管理
- `client_id` 末尾 `...946b33`、5プロジェクトで共有（auto-memory `reference_sp_api_credentials.md` 参照）
- 認証失敗時の切り分け手順は同 memory に詳細あり。SP-API が 403 + "The LWA secret token you provided has expired." を返したら、まず Solution Provider Portal で再 self-authorize を試す（取り消す ボタンは押さない）

## バージョン管理
- バージョン情報は `package.json` の `version` フィールドで管理
- セマンティックバージョニングに従う: MAJOR.MINOR.PATCH
- コミット時にバージョン更新

## テスト
```bash
npm test           # テスト実行
npm run test:watch # ウォッチモード
npm run test:coverage # カバレッジ
```

## デプロイ
```bash
clasp push         # GASにプッシュ
clasp pull         # GASから取得
```
