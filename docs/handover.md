# 引き継ぎ: claude-usage-display（2026-10-05 作成）

`~/projects/studioc` で起動したセッションが、ここまで作った。以降は、このディレクトリで起動したセッションが引き継ぐ。
**最初に §5（いまの登録と、残っていること）を読む。**§4 は調べた事実と決めたことの記録で、番号をコードと `CLAUDE.md` から参照している。終えた作業の記録は `docs/setup-history.md`。
記事の素材（これまでに行ったこと・調べたことを、記事に書く話の側から整理したもの）は `docs/article-material.md` にある。

## 1. 目的

Claude Code の利用枠 3 つ（**5 時間・週次・Fable 週次**）を、Mac に USB でつないだ 3.5 インチディスプレイにメーターで常時表示する。
完成したら、studioc.co.jp のテックブログ（`/tech`）で公開する。記事は `~/projects/studioc` で起動したセッションが `/techblog-write` で書く。
このリポジトリには記事を置かない。

きっかけ: nuits_jp さんの X 記事「AI専用ダッシュボードの作り方」（https://x.com/nuits_jp/status/2106686059509883050 、2026-10-04）。

## 2. 決まっていること

| 項目 | 決定 | 根拠 |
|---|---|---|
| 機種 | Turing Smart Screen 3.5 インチ（rev A、USB `1a86:5722`、シリアル `USB35INCHIPSV2`）。AliExpress の TURZX 品（商品 ID 1005008850981488）。2026-10-09 に届いた。いまは 3.5 インチ 2 台と 5.2 インチ 1 台（§5） | 商品画像の付属ソフト画面（ウィンドウ名 `Turing Smart Screen`、Screen Flip・Theme・Brightness）が rev A の付属ソフトと一致 |
| 画面 | 480×320 の横向き。**ゲージ型（カード 3 枚に円形ゲージ）が既定。**最初に作った横棒の画面は `--theme classic` で残す。常駐の利用枠は `--theme pace`（§4-24） | ユーザーが選択（2026-10-05。経緯は §4-5） |
| 言語 | Python 3（Homebrew の python3 3.14）、Pillow・pyusb・boto3 など（版は `requirements.txt`）、Homebrew の libusb | 手元で動作確認済み |
| 利用枠の取得 | Keychain の `Claude Code-credentials` からアクセストークンを読み、`GET https://api.anthropic.com/api/oauth/usage`（ヘッダー `anthropic-beta: oauth-2025-04-20`）を 5 分ごとに呼ぶ（2026-12-27 まで 2 分ごと。§4-43） | 2026-10-05 にこの Mac で HTTP 200 を確認（§4） |
| 送信方式 | **シリアル（`/dev/cu.usbmodem…`）を使わず、libusb でバルク OUT `0x03` に直接書く** | macOS ではシリアル経由だと画像が崩れる（§4） |
| 記事 | 完成後、studioc で `/techblog-write` | studioc の `CLAUDE.md` §3 |

## 3. 2026-10-05〜10-15 の状態の記録

いまの登録と残っていることは §5。ここは当時の記録で、`gh` のトークンの使い方・venv の作り方・別の Mac で使う場合の説明は、いまも有効。

2026-10-05 夕方、このディレクトリで起動したセッションが §5 の 1〜5 を終えた時点の状態。2026-10-09 にディスプレイが届き、§5-6 の 1〜6 と 8 を終え、7 の登録まで済ませた（§4-7・§4-8）。

- **GitHub `studioc-co-jp/claude-usage-display` の `main` に push 済み。2026-10-09 に public にした（§5-8）。**2026-10-05 に作成者のメールアドレスを非公開用に書き換えるため、GitHub 上のリポジトリを作り直して push し直し、そのあと会社の組織 `studioc-co-jp` へ移した（§6）
- **自動起動は登録済み**（2026-10-09 08:22 に既定のオプションで登録し直し、ログに「ディスプレイに接続しました」が出た。§5-6 の 7）。ディスプレイをつなぐ前に一度解除していた（§5-6 の 1）。2026-10-05 に登録したとき（既定のオプション。`~/Library/LaunchAgents/jp.co.studioc.claude-usage-display.plist`、ログは `~/Library/Logs/claude-usage-display.log`）に確かめたことは次のとおり
  - 登録・オプションを変えての登録し直し・誤ったオプションの拒否・解除・強制終了後の起動し直し（約 3 秒）を実際に動かして確かめた
  - launchd から起動しても Keychain の読み取りと利用枠の取得が通ることを、`preview` を 1 回だけ動かす使い捨てのジョブで確かめた（§4-6）
- **5.2 インチは 2026-10-15 に届き、利用枠を出している**（`scripts/install-launch-agent.sh --device 5.2 --brightness 40 --icons …`。§4-11・§4-10 の「見出しのアイコン」）。3.5 インチはサーバーの状態の画面（§5-10）
- テストは 125 件すべて成功（2026-10-15 時点）（`.venv/bin/python -m unittest discover -s tests`）。5.2 インチの送信部（`turzx_usb.py`）を足した後、自動起動を起動し直し、3.5 インチで 12:00・12:01 の描き直しがエラーなく送られたことをログで確かめた
- この回で見つけて直した不具合（いずれもテストを追加済み）
  - `--brightness` の範囲外（例: 150）が引数解析を通り、接続した時点で初期化の失敗を 10 秒ごとに繰り返す → 引数解析で止める
  - 取得失敗の文言のうち最長の「ログイン切れ（…）」が、時刻と合わせて右端で切れる → 理由と時刻を左右に分け、収まらないときは文字を縮める
  - 最初の取得に失敗したとき、`--model` に関係なく見出しが「Fable週次」になる → `usage.meter_labels()` で名前を 1 か所で決める
- **`gh` は、この組織のリポジトリ専用のトークンを `GH_TOKEN` で渡して使う。**保存済みの `gh` のログイン（`blacksawa` の fine-grained トークン、キーチェーン）は、持ち主が `blacksawa` なので組織のリポジトリは見えない（1 つのトークンが使えるのは 1 人か 1 つの組織の持ち物だけ。GitHub の文書「Managing your personal access tokens」）。ほかのセッションもそのログインを使うので、`gh auth login` で入れ替えない
  - 組織用のトークン: 持ち主 `studioc-co-jp`、対象は `claude-usage-display` だけ、権限は Administration（読み書き）と Contents（読み取り）、期限 90 日（2026-10-05 作成）。キーチェーンの項目 `gh-token-studioc-co-jp`（アカウント `blacksawa`）に入れてある
  - 使い方: `GH_TOKEN=$(security find-generic-password -s gh-token-studioc-co-jp -w) gh repo view studioc-co-jp/claude-usage-display`。2026-10-05 にこの形で読み取りと、Administration の権限が要る読み取り（デプロイキーの一覧）が通ることを確かめた
  - 期限が切れたら、同じ条件で作り直し、`security add-generic-password -U -a blacksawa -s gh-token-studioc-co-jp -w` で入れ替える
  - **push は SSH の remote で行う**（`git@github.com:studioc-co-jp/claude-usage-display.git`）
- `.venv/` は `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` で作れる（2026-10-05 に新しい venv で作り、テストが通ることを確認）
- ディスプレイ未接続の状態で、`run` が「接続を待っています」と記録して待機し、SIGTERM で正常に終わることを確認済み
- **別の Mac（MacBook）で使う場合**（2026-10-09 にユーザーが質問）: プログラムとログは、ディスプレイをつないだ Mac の上にある。ディスプレイには何も残らない。MacBook では README の「別の Mac（MacBook など）で使う」の手順（clone・venv・Claude Code のログイン・自動起動の登録）を行い、ログは MacBook の `~/Library/Logs/claude-usage-display.log` で見る。ディスプレイがつながっていない Mac は API を呼ばない（10 秒ごとに接続を確かめるだけ）
- **利用枠の API の 429（取得の間隔を空けています）**: 2026-10-09 22:15:03（22:18:28 に戻る）と 22:56:29（22:59:57 に戻る）に出た。このツールの間隔は 120 秒のままで、同じ API を同じトークンで呼ぶ Orca（`/Applications/Orca.app`、10 月 7 日から起動中。`app.asar` の中で `https://api.anthropic.com/api/oauth/usage` を呼ぶことを確認）が動いていた。VS Code は起動しておらず、Claude Usage Meter は呼んでいない。どちらが上限に触れたかは、このときのログに Retry-After を残していなかったため分からない。ユーザーの指示で、429 は毎回「Retry-After の値・秒数・名前に ratelimit を含む応答の見出し・次の取得の時刻」を、戻ったときは止まっていた長さを、ログに残すようにした（2026-10-09 23 時台）。Orca が呼ぶ頻度は、`app.asar` の API の呼び出しの前後からは見つからなかった

### ファイル

| パス | 役割 |
|---|---|
| `claude_usage_display/usage.py` | Keychain からトークンを読み、利用枠 API を呼び、`limits` 配列から 3 本を取り出す |
| `claude_usage_display/gauge.py` | 既定の画面（ゲージ型）を描く。480×320 の寸法を `Layout` が高さの比で拡大し、1280×720（5.2 インチ、2.25 倍）でも描く |
| `claude_usage_display/render.py` | 横棒の画面（`--theme classic`）と、画面に共通の部品（フォント、リセット時刻の書式）。確認画面（`render_test_pattern`）もここにある |
| `claude_usage_display/turing.py` | rev A のコマンド組み立て、RGB565（リトルエンディアン）への変換、libusb での送信 |
| `claude_usage_display/server_monitor.py` | サーバーの状態の画面（`monitor`）の取得と判定。設定（`monitor.toml`、git に入れない）を読み、CloudWatch の `GetMetricStatistics` と S3 の監視の状態ファイルを、Keychain の読み取り専用の鍵で読む。赤にするか（`alerts`）・見出しにオレンジで出すか（`warnings`）を決める |
| `claude_usage_display/monitor_screen.py` | サーバーの状態の画面を描く（横置き 480×320・縦置き 320×480 の 2×2。配置は `LANDSCAPE`・`PORTRAIT`。異常のときは画面全体を明るい赤） |
| `claude_usage_display/turzx_usb.py` | 5.2 インチ（TURZX の新しい世代、`1cbe:0050`）への送信。暗号化した 512 バイトの見出し（DES-CBC、鍵 `slv3tuzx`）と PNG（1 MiB を超えると JPEG）を 1 回で書き、応答を確かめる。横向きの画像を縦長に回して送る。PNG は RGBA。2026-10-15 に実機で確かめた（§4-11） |
| `claude_usage_display/__main__.py` | `preview` / `probe` / `test-pattern` / `run` の 4 コマンド。`run` は常駐ループ |
| `tests/` | 単体テスト 97 件。`fixtures/usage_response.json` は実際の応答から必要な項目だけを残したもの |
| `launchd/jp.co.studioc.claude-usage-display.plist` | 自動起動のひな形（`@…@` をパスに置き換えて使う） |
| `scripts/install-launch-agent.sh` / `uninstall-launch-agent.sh` | 自動起動の登録（登録し直し）と解除 |
| `README.md` / `CLAUDE.md` | 使い方と、このリポジトリで作業するときの規則 |
| `docs/images/` | README の画像（`preview --demo` の見本の値。実際の利用枠は載せない） |

使い方:

```
.venv/bin/python -m claude_usage_display preview -o preview.png   # 実際の値で画像だけ作る
.venv/bin/python -m claude_usage_display preview --demo -o demo.png  # API を呼ばず見本の値で描く
.venv/bin/python -m claude_usage_display probe                    # ディスプレイの USB 情報とインターフェース確保の可否
.venv/bin/python -m claude_usage_display test-pattern             # 向きと色の確認画面（左上が赤で「左上」）
.venv/bin/python -m claude_usage_display run                      # 常駐（--brightness 30 --interval 300 --flip --save-png --theme）
scripts/install-launch-agent.sh [run のオプション]                 # 自動起動の登録（登録し直し）
scripts/uninstall-launch-agent.sh                                 # 自動起動の解除
```

## 4. 調べて分かったこと（記事の素材。出典つき）

### 4-1. 記事で紹介されている token-dashboard は Mac では使えない

- `nuitsjp/token-dashboard`（MIT、Go）は **Windows 11 と TURZX 9.2 インチ（`1CBE:0092`）専用**。「Windows 以外の OS」「9.2 インチ以外の機種」は対象外と明記（同リポジトリ `docs/project.md` 12・16 行目）
- 配布物は Windows 用の `token-monitor-turzx-0.1.6-amd64-setup.exe` だけ（v0.1.6、2026-10-04）
- 9.2 インチは USB バルク転送で、DES-CBC（鍵 `slv3tuzx`）で暗号化した 512 バイトのヘッダーと JPEG/PNG を送る方式。**3.5 インチ rev A とは通信方式がまったく違う**

### 4-2. 利用枠 API の応答（2026-10-05 にこの Mac で取得）

- tokscale（`junhoyeo/tokscale`、MIT、Rust）の `crates/tokscale-cli/src/commands/usage/claude.rs` と同じ呼び方（18 行目 `USAGE_URL`、412〜415 行目のヘッダー）
- Keychain の読み取りで確認画面は出なかった。ログイン情報の `subscriptionType` は `max`、`rateLimitTier` は `default_claude_max_5x`
- `limits` 配列に 3 件あった。**Fable 週次は `kind: "weekly_scoped"`、`scope.model.display_name: "Fable"`（`id` は null）で返る**

| kind | group | 当時の値 | 表示名 |
|---|---|---|---|
| `session` | session | 26%（`is_active: true`） | 5時間 |
| `weekly_all` | weekly | 3% | 週次 |
| `weekly_scoped` | weekly | 0%（model `Fable`） | Fable週次 |

- 各要素に `severity`（観測値は `normal` だけ）と `is_active`（いま効いている枠が 1 つだけ true）がある。色はこの `severity` を使わず、自前のしきい値（80% で注意色、90% で危険色。2026-12-05 に注意色を 70% から変えた。§4-38）で決めている。`normal` 以外の値を観測できていないため
- 旧来の `five_hour` / `seven_day`（`utilization`）も返る。`seven_day_opus` / `seven_day_sonnet` は null だった。トップレベルには用途不明の項目が多数ある。社内コード名と見られる名前が並ぶため、**fixtures にも記事にも載せない**
- **`resets_at` は、同じ時刻のリセットでも取得のたびに 1 秒未満前後する。**2026-10-15 に 3 回取ると、週次（`weekly_all`）は 01:00:00.38・01:00:00.22・01:00:00.02（UTC）、Fable 週次（`weekly_scoped`）は 3 回とも 01:00:00 ちょうどだった。2026-10-05 の取得（fixtures）では週次が 00:59:59.96。週次の秒の端数は、同じ応答の 5 時間の枠（09:40:00.38 など）とほぼ同じで、取得した時刻の端数に合わせて動いていた。分を切り捨てて表示していたため、同じ 10:00 のリセットが週次だけ 9:59 と出た（5.2 インチを見たユーザーの指摘）。表示は最も近い分に丸める（`render.nearest_minute`。ゲージ型・横棒の画面とも。「あと…」も丸めた時刻から数える）
- **トークンは読むだけで、リフレッシュしない。**tokscale は更新結果を書き戻して Claude Code のログインを壊した（`claude.rs` 265〜273 行目のコメント、tokscale #1001）。期限切れ（401/403）のときは「ログイン切れ（Claude Code を起動すると戻ります）」と表示する

### 4-3. macOS ではシリアル経由だと画像が崩れる

- `mathoudebine/turing-smart-screen-python`（GPL-3.0）の README は macOS に「major bug」の注記を付けており、issue #7「Screen displays corrupted images on Mac」は 2022 年から open のまま
- issue #7 のコメント（amarok30、Mac mini M4・macOS 26.5.2・`1a86:5722`・`USB35INCHIPSV2` で検証）で原因と回避策が示された
  - パネルのファームウェアは **USB 転送の単位で動く**。転送の先頭からコマンドを読み、その転送の残りは捨てる
  - `DISPLAY_BITMAP` の後は、幅×高さ×2 バイトの画素を数え終えるまで、届いたものをすべて画素として扱う
  - macOS の CDC ドライバーは、転送を任意に分割・結合する。そのためコマンドが画素に混ざり、一度ずれると電源を入れ直すまで崩れ続ける
  - 回避策: libusb でバルク OUT `0x03`（インターフェース 1）に直接書く。コマンドは 1 つずつ別の転送で送り、`SET_ORIENTATION` は 11 バイトにする。画素は 64 バイトの倍数で区切り、合計をちょうど幅×高さ×2 バイトにする。画素を送っている途中に、ほかのものを書かない
  - 実装: https://gist.github.com/amarok30/cddaa9a9818d6830a74d9332f501047e （GPL-3.0）
  - 同じ挙動の記述: `tanakamasayuki/EspUsbHost` の `examples/Serial/EspUsbHostDisplayTuring/TuringDevice.hpp`
- **GPL-3.0 のコードは流用していない。**コマンド番号・バイト配置・転送の規則という「仕様」だけを使い、`turing.py` は自前で書いた。公開するときもこの線を守る

### 4-4. rev A の仕様（`lcd_comm_rev_a.py` から）

- コマンド: RESET 101、CLEAR 102、SCREEN_OFF 108、SCREEN_ON 109、SET_BRIGHTNESS 110、SET_ORIENTATION 121、DISPLAY_BITMAP 197
- 6 バイトの形式: x・y・ex・ey を 10 ビットずつ詰め、最後の 1 バイトがコマンド番号
- 向き: PORTRAIT 0、REVERSE_PORTRAIT 1、LANDSCAPE 2、REVERSE_LANDSCAPE 3（送る値は +100）。横向きでは幅 480・高さ 320
- 明るさ: 0 が最も明るく 255 が最も暗い（`255 - 割合×255/100`）
- 画素: RGB565 のリトルエンディアン。Pillow の組み込み変換（`BGR;16` 等）は RGB から使えないため手計算（480×320 で約 0.04 秒）

### 4-5. 画面のデザイン（2026-10-05）

- 経緯: 最初の横棒の画面を見たユーザーが「全体的にいい感じだが、もう少しおしゃれに。元に戻す可能性がある前提で、Apple のデザインパターンを参考に」と依頼。A（設定アプリのグループ化リスト風）と B（ウィジェットのバッテリー風の円形ゲージ）の 2 案を作り、**B を採用**。続けて「カード内の要素が上に寄っている → 縦の中央に」「『あと◯時間』と上の要素の隙間を空け、そのうえで中央に」の 2 点を直した。横棒の画面は `--theme classic` で残した
- 色は HIG の Color（https://developer.apple.com/design/human-interface-guidelines/color 。ページのデータ `https://developer.apple.com/tutorials/data/design/human-interface-guidelines/color.json` から取得。2025-06-09 に値が更新された版）のダークモードの値

  | 用途 | HIG の名前 | Default (dark) |
  |---|---|---|
  | 通常（80% 未満） | Blue | 0, 145, 255 |
  | 注意（80% 以上） | Orange | 255, 146, 48 |
  | 危険（90% 以上） | Red | 255, 66, 69 |
  | 補足の文字 | Gray | 142, 142, 147 |
  | さらに控えめな文字 | Gray (2) | 99, 99, 102 |
  | カードの面 | Gray (6) | 28, 28, 30 → **33, 32, 33 に置き換え**（下記） |

- **RGB565 では中間の灰色が緑に寄る。**赤・青は 5 ビット、緑は 6 ビットなので、Gray (6) の (28, 28, 30) は (24, 28, 24) になる（送信データを画像に戻して確認）。RGB565 でそのまま表せる無彩色のうち、液晶で黒地との差が見えやすい明るい側 (33, 32, 33) を使い、テストで固定した
- 文字の大きさは HIG の Typography（https://developer.apple.com/design/human-interface-guidelines/typography 、「iOS, iPadOS Dynamic Type sizes」の Large (default)）の pt をそのままピクセルで使った。Title 1 28・Headline 17・Subhead 15・Footnote 13・Caption 1 12
  - 根拠: iPhone 3GS の技術仕様（https://support.apple.com/kb/SP565）に「3.5-inch (diagonal) … 480-by-320-pixel resolution at 163 ppi」とある。このパネルも 3.5 インチ・480×320（計算で約 165 ppi）なので、iPhone で見る文字とほぼ同じ物理的な大きさになる
- 数字は SF Pro Rounded（`/System/Library/Fonts/SFNSRounded.ttf`。太さの軸を持つ可変フォントで、Pillow の `set_variation_by_name("Semibold")` で太さを選ぶ）。日本語はヒラギノ角ゴシック。この Mac の Pillow は raqm が有効（`features.check("raqm")` が True）。**2027-01-03 に確かめると False**（raqm が使う fribidi が Homebrew に入っていない。いつ無くなったかは調べていない）。Pillow 13.0.0 でも 13.1.0 でも同じで、文字は Pillow の基本の並べ方で描いている
- 図形は 4 倍で描いて LANCZOS で縮め、文字は縮めた後に等倍で書く（縮めると文字がかすれるため）。描画と RGB565 への変換は 1 回 38 ミリ秒
- 時刻は iOS の日本語表記にならい、時の先頭に 0 を付けない（「9:55」）
- 2026-10-09、実機を見たユーザーの指示で文字の色を変えた（§4-8）。右上の更新時刻と「あと…」は Gray → 白（Label）、「リセット」は Gray (2) → Gray。Gray (2) は使わなくなった。13 ピクセル以下になりうる文字は W4 で書く（§4-8）

### 4-6. launchd で分かったこと（2026-10-05、macOS 27.0.1）

- launchd は `LANG`・`LC_ALL` を渡さない。Python 3.14 は C ロケールで UTF-8 モードに自動で入る（launchd 経由で `sys.flags.utf8_mode = 1`、`sys.stderr.encoding = utf-8` を確認）。plist では `PYTHONUTF8=1` を明示している
- launchd から `security find-generic-password` で Keychain を読んでも確認画面は出ず、利用枠の取得まで通った（使い捨てのジョブで `preview` を動かし、終了コード 0）
- **`launchctl bootout` はサービスの終了を待たずに戻る。**直後の `launchctl print` ではまだ読み込まれており、プロセスも残っていた。登録・解除のスクリプトは、`launchctl print` が失敗する（消える）まで待つ
- `KeepAlive` が true なので、`kill -9` で落としても約 3 秒で起動し直した
- macOS 27 の `system_profiler` には `SPUSBDataType` が無く、`SPUSBHostDataType` を使う（`system_profiler -listDataTypes` で確認）

### 4-7. 実機: 電源と USB の認識（2026-10-09、Mac mini M4・Mac16,10、macOS 27.0.1）

ディスプレイが届いた。つないだ時点では自動起動が登録されたままだったが、ログでは接続待ちのままで、ディスプレイには何も送っていない。認識を待つ前に自動起動を解除した（§5-6 の 1）。

| つなぎ方 | ケーブル | 電源 | USB の認識 |
|---|---|---|---|
| USB ハブの USB-A 端子 | 付属の USB-A⇔USB-C（ディスプレイ側に L 字アダプターを挟んでいた。下記） | 入る。画面に「PLEASE RUN THE APP」 | されない。`ioreg -p IOUSB`・`system_profiler SPUSBHostDataType` に `1a86` の機器が無く、`/dev/cu.usbmodem…` も無い。06:53〜07:03 に 0.5 秒ごとに USB の機器の出入りを記録し、出入りは 0 件 |
| Mac mini 本体の USB-C 端子（本体に USB-A 端子は無い） | 別の USB-C⇔USB-C（08:39〜08:40 に L 字アダプターなし・ディスプレイ側のプラグを上下両方の向きで再試験） | 入らない | されない |
| （比較）本体の USB-C 端子に iPhone | 上と同じ USB-C⇔USB-C（08:58） | — | される。`iPhone@02210000`、10 Gb/s |

- **電源の違いは USB Type-C の仕様どおり**（USB Type-C Cable and Connector Specification Release 2.0、USB-IF、2019-08。https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019.pdf ）
  - §4.4.2（PDF 141 ページ）: USB-C の端子の電源側は、受電側がつながるまで VBUS を出さない。USB-A などの従来の端子の機器は、この要件から除かれる（つないだだけで 5V を出す）
  - §4.5.1.3.1（PDF 154 ページ）: 電源側は CC 端子の Rd（プルダウン抵抗）で受電側を検出し、検出してから VBUS を出す
  - したがって、本体の USB-C 端子で電源が入らないのは、ディスプレイ側の USB-C 端子が Rd を示していないか、USB-C⇔USB-C ケーブルの CC の線が通っていないか、のどちらか。USB-A の端子からは CC の判定なしに 5V が来るので点く。2026-10-09 08:39:29〜08:40:26 に、L 字アダプターなしでディスプレイ側のプラグを上下両方の向きで試しても、電源は入らず（ユーザーが目視）、USB の機器としても現れなかった（`ioreg -p IOUSB` の 0.5 秒ごとの記録）。**アダプターは原因ではない。**そのうえで、**原因はディスプレイ側の USB-C 端子が Rd を示していないことと確定した**（§5-6 の 8）。2026-10-09 08:58:49 に、同じ USB-C⇔USB-C ケーブルで iPhone（ロック解除済み）を本体の USB-C 端子につなぐと、USB の機器として認識された。経路は `AppleT8132USBXHCI@02000000`（本体内蔵のコントローラー）→ `USB3 Gen2 Hub@02200000`（ベンダー ID `0x05ac`、端子 2 つ）→ `iPhone@02210000`、Link Speed 10 Gb/s（`ioreg -p IOUSB`・`system_profiler SPUSBHostDataType`）。USB-C 同士では、電源側が CC の線で Rd を検出しないと VBUS が出ず、通信も始まらないので、認識されたことはケーブルの CC の線と本体の端子が正常であることを示す。アダプター・ケーブル・本体の端子がどれも正常なので、残るのはディスプレイ側だけである。このケーブルは USB 3 の信号線も通る（10 Gb/s で接続した）
- **対処の候補**: Mac 本体の USB-C 端子に「USB-C（オス）→ USB-A（メス）」の変換アダプターを付け、付属の USB-A⇔USB-C ケーブルでつなぐ。仕様 §3.6.1 の表 3-19 の注 1（PDF 86 ページ）で、この変換アダプターは CC を Rd（5.1kΩ）で GND につなぐと定められているので、Mac は受電側を検出して 5V を出す
- **ディスプレイが要求する電流と速度**（2026-10-09 09:00 ごろ、Mac mini で読んだ）: 構成記述子の `bMaxPower` は 250（500 mA）、`bmAttributes` は `0xa0`（バスパワー）、`bcdUSB` は 2.00（pyusb で読んだ）。macOS の割り当ては `UsbPowerSinkAllocation = 500`（`ioreg -p IOUSB -r -n UsbMonitor -l`）。速度は Full Speed（12 Mb/s）。いまつないでいるハブは 2 段とも Genesys Logic `05e3:0610` で、どちらもセルフパワー（`bmAttributes` `0xe0`）
  - USB 2.0 仕様 §7.2.1（USB-IF の配布物 `usb_20_20250603.zip` の `usb_20.pdf`、PDF 199 ページ・印刷上 171 ページ。https://www.usb.org/document-library/usb-20-specification ）: 1 unit load は 100 mA。バスパワーのハブの外部端子は、1 端子 1 unit load（100 mA）までしか出せない。外部から電源を取るハブは、1 端子 5 unit load（500 mA）を出さなければならない。高電力（5 unit load まで）を使わせる前に電力が足りることを確かめるのは、ソフトウェアの責任
  - したがって、ハブを選ぶ条件は 3 つ: (1) USB-A 端子があること。ディスプレイは Rd を示さないので、ハブの下流の USB-C 端子でも電源は入らない（ハブの下流の端子も電源側で、Type-C 仕様 §4.4.2 が当たる）(2) AC アダプターなどで外部から電源を取る（セルフパワーの）ハブであること (3) 速度は USB 2.0 で足りる。外部モニターの USB-A 端子（モニターの電源で動くハブ）も (2) を満たす
- **認識されなかった原因は、ディスプレイの USB-C 端子に挟んでいた L 字アダプターだった**（2026-10-09 07:10〜07:54、`ioreg -p IOUSB` を 0.5 秒ごとに取って機器の出入りを時刻つきで記録し、ユーザーの付け替えと突き合わせた）
  - アダプター: サンワサプライ `AD-USB38CCFL`（USB-C オス⇔USB-C メス、L 字。最大 40Gbps・240W・DisplayPort Alt Mode をうたう。https://www.sanwa.co.jp/product/syohin?code=AD-USB38CCFL 。USB 2.0 の配線の記載は無い）
  - **アダプターのメス側に挿すケーブルの向きで、USB 2.0 の信号が通るかが決まる。**片方の向きでは、iPhone（付属ケーブル）もディスプレイ（付属ケーブル・手持ちの USB-A⇔USB-C ケーブル）も認識されず、ケーブルを裏返すと認識される。アダプターをディスプレイに挿す向きは結果に関係しない
  - アダプターを外すと、付属ケーブルはディスプレイにどちらの向きで挿しても認識される。手持ちのケーブルも認識される。ハブの端子（Location ID `0x00111000`）・ケーブル 2 本・ディスプレイはどれも正常
  - USB Type-C 仕様 §3.2.3 表 3-4 の注 1（PDF 68 ページ）: メス側は D+/D- を 2 つの位置（Dp1/Dn1・Dp2/Dn2）のどちらでも受けなければならない。ケーブルのプラグは片側の 1 組しか持たない。このアダプターのメス側はこれを満たしていない。§3.6（PDF 85 ページ）は「Only the adapter assemblies defined in this specification are allowed」とし、定めているのはUSB-C → Standard-A メス・USB-C → Micro-B メスの 2 種類だけで、USB-C のオス⇔メスの延長アダプターは定めていない
  - アダプターを使うなら、通る向きでケーブルを挿す（プラグに上下の印を付ける）
  - 切り分けで分かった注意: iPhone は Wi-Fi 経由でも Mac に見える（`usbmuxd` のログの `[com.apple.usbmux:bonjour]`）ので、USB で認識されたかは `ioreg -p IOUSB` で見る。ロック中の iPhone はコンピュータと通信しない（Apple サポート https://support.apple.com/en-us/111806 ）ので、ロックを解除してから挿す
  - zsh では `log` が組み込みコマンドと重なるので、システムログは `/usr/bin/log show` で読む

### 4-8. 実機: 確保・向き・色・転送時間・文字（2026-10-09）

- `probe`: `1a86:5722`、製造元 `Turing`、製品名 `UsbMonitor`、シリアル `USB35INCHIPSV2`（rev A）、Full Speed（12 Mb/s）。interface 0 は class 0x02（0x81 IN、割り込み、8 バイト）、interface 1 は class 0x0a（0x82 IN・0x03 OUT、バルク、64 バイト）。「インターフェースを確保できました」。macOS は `/dev/cu.usbmodemUSB35INCHIPSV21` も作るが、このプログラムは使わない
- `test-pattern`: `--flip` なしで向きが正しく、赤と青の入れ替わりも無い
- 1 画面（307,200 バイト）の転送: 5 回で 1867〜1884 ミリ秒。区切りを 1024・4096・16384・65536 バイトに変えても1865〜1873 ミリ秒で変わらないので、ディスプレイ側の受け取りの速さ（約 164 KB/秒）で決まる。120 秒ごとの描き直しには支障が無い
- `run`: 接続して実際の利用枠を表示した。保存した画像と、ユーザーが撮った実機の写真の配置・色は同じ
- 抜いたとき: 常駐表示は次に画面を送るとき（今回は抜いて 31 秒後）に ENODEV の `USBError` で気づき、接続待ちに戻る。以前は毎回 30 行ほどのトレースバックをログに残していたので、ENODEV のときは「ディスプレイが外れました。接続を待ちます」の 1 行にした（`turing.is_disconnected`。ほかの送信の失敗はトレースバックを残す）
- 文字の調整（ユーザーの指示。実機の写真つき）
  - 「右上の更新時刻と、各カードの一番下の『あと…』が薄くて見えないので、リセット日時と同じ色に」→ 白（Label）
  - 「『リセット』はそこまで見やすくする必要はないが、全く見えないのでもう少し明るく」→ Gray (2)（99）から Gray（142）
- **ヒラギノ角ゴシック W3 は 12・13 ピクセルで「4」の横棒が消える**（実機の写真の「あと3時間40分」でも崩れていた。Pillow 12.3.0・FreeType 2.14.3）。4 倍で描いて縮めると崩れないので、ヒンティングが原因。W3 の 9〜11・14〜16 ピクセルと、W4 の 10〜13 ピクセルは崩れない。縮めて描くと文字がかすれる（§4-5）ので採らず、13 ピクセル以下になりうる文字（「あと…」、更新時刻、取得失敗の文言。横棒の画面の取得失敗の文言も）を W4 にした（`render.SMALL_WEIGHT`）
  - テスト `test_small_weight_keeps_crossbar_of_four`: 「4」の各行で濃い画素が続く幅の最大が、字幅の 0.7 以上。崩れた W3 は 0.33〜0.44、崩れていない字は 0.86 以上。W3 に戻すと 12・13 ピクセルで失敗する

### 4-9. 5 インチへの買い替え（2026-10-09 調査）

ユーザーが「3.5 インチは思っていたより画面が小さい」として、5 インチの購入を決めた（2026-10-09）。5 インチには通信方式の違う 2 種類がある。以下は turing-smart-screen-python（commit `2b33ab4f`、2026-09-04。行番号はこの版）を仕様として読んだもので、コードは流用しない

- 見分け方（wiki「Hardware revisions」 https://github.com/mathoudebine/turing-smart-screen-python/wiki/Hardware-revisions ）: Turing 5" は SD カードの差し込み口があり、USB-C は 1〜2 個。UsbPCMonitor 5" は側面に USB-C が 2 個で、SD カードの差し込み口が無い
- 通信方式（`configure.py` 101〜105・134・141 行目）: Turing 5" は rev C、UsbPCMonitor 5" は rev A
- rev C（`library/lcd/lcd_comm_rev_c.py`）
  - 解像度は 800×480（本来の向きは 480×800。129・237〜238 行目）
  - つないだ直後は休止した状態（シリアル `USB7INCH`、または `1a86:ca21`）。シリアルポートを開く（115200 bps、RTS/CTS）と起き、別の ID（`1d6b:0121`・`1d6b:0106`・`0525:a4a7`、またはシリアル `20080411`）でつながり直す（140〜181 行目）
  - HELLO（`01 ef 69 00 00 00 01 00 00 00 c5 d3`）を送り、23 バイトの応答を読む（43〜48・67 行目）。送るデータは 250 バイトの倍数に詰める（200〜201 行目）
  - 5 インチの画面全体の画像の命令は `c8 ef 69 00 17 70`（87 行目）。画素は BGRA または BGR（35 行目）
- rev A の 5 インチ（UsbPCMonitor 5"）: HELLO（6 バイト）の応答で 3.5・5・7 インチを見分け、5 インチは 480×800（`lcd_comm_rev_a.py` 95〜120 行目）。いまの `turing.py` は応答を読まない
- そのまま使えるもの: `usage.py`（Keychain と利用枠の取得）、`launchd/`・`scripts/`。作り直すもの: 通信部（rev C なら新しく書く）と、画面の配置（480×320 前提の画素の値を 800×480 に。5 インチ・800×480 は計算で約 187 ppi）
- macOS では、rev A はシリアル経由だと画面が崩れたので libusb でじかに書いている（§4-3）。rev C は起こすのにシリアルポートを開くので、macOS でどう送れるかは実機で確かめる
- **購入候補の商品（2026-10-09 調査）**: AliExpress の商品 ID 1005011742654881（「5インチ IPS Type-C モニター 800x480 ブラック」。ユーザーが共有した短縮リンク `https://a.aliexpress.com/_c34x7IpT` の行き先）。ページは JavaScript で描くため、HTML から取れたのは商品名と商品画像 6 枚だけ（仕様の表とストア名は取れなかった）
  - 商品画像の内容: 画面に TURZX の表示、側面に「Type-C port」と「TF card slot」、背面に「TURING SMART SCREEN」のラベル、800×480、122×78×10 mm、アルミの筐体、SD カードの動画・写真を PC なしで再生、付属品に「5Pin to USB-C」「9Pin Cable」「USB cable」（マザーボードの USB 端子につなぐもの）と卓上・ファンのブラケット
  - ユーザーがアプリで開いた商品ページの画面（2026-10-09 11:02〜11:03 のスクリーンショット）: 商品名は「TURZX 5インチ IPS Type-C サブディスプレイ コンピューター LCD ディスプレイ USB ダイナミック ミニモニター 800x480 AIDA64非対応 Windows 10/11用」。説明の「Interface introduction」は「Type-C port ×1、SD card slot ×1、PH port ×1（PH port: hidden interface on the back）」、TF カードは 256 GB まで。「Dynamic background: Support setting dynamic video as theme background」。明細はバッテリー付属 no・主な用途 その他の分野・懸念される化学物質 なし
  - **wiki「Hardware revisions」の Turing Smart Screen 5" に当たる**（SD カードの差し込み口、USB-C が 1〜2 個、マザーボード用の MX-1.25 のコネクター、黒と白、公式ソフトは Windows 用の `UsbMonitorL.exe`）。UsbPCMonitor 5"（rev A）は USB-C が 2 個で SD カードの差し込み口が無いので違う。したがって **rev C**
- **rev C の 5 インチの通信（issue #1030・#1075 とそのコメント。どちらも Linux）**
  - USB には 2 つの姿で現れる。休止中は CH552T のブリッジ（`1a86:ca21`・シリアル `CT21INCH`、または `1a86:ca50`・`CT50INCH`、製品名 `UsbMonitor`）。起こすと別の機種（`1d6b:0106`、ときに `0525:a4a7`、製品名 `Android`、シリアル `20080411`）として現れ、通信はこちらのバルク OUT `0x01`・IN `0x81` で行う（#1030 の Windows の通信の記録）
  - HELLO の応答は `chs_5inch.dev1_rom1.88` または `.89`。画面全体は 800×480 の BGRA（1 画面 1,536,000 バイト）で、命令 `c8 ef 69 00 17 70` と大きさ `0x0E10` の後に、249 バイトごとに `0x00` を挟んで送る（`lcd_comm_rev_c.py` 87・352〜363・393〜395 行目、#1075 のコメント）。送り終えて 1〜3 秒後に `full_png_sucess` が返る
  - 画素を途中で途切れさせると、USB をつなぎ直すまで HELLO も通らなくなる（#1075・#1030 のコメント、Goliohs、2026-09-24）
  - Linux では、シリアル（`cdc_acm`）経由だと約 250 バイトの 1 回で詰まり、libusb で同じ端点に直接書くと動いた、という報告がある（#1075、1 台で検証、open）。同じ機種がシリアル経由でも動いたという反論もある（同 issue の Goliohs のコメント。紹介された実装のリポジトリ `Goliohs/turzx-native-monitor` は 2026-10-09 に GitHub が 404 を返した）
  - 明るさは `SET_BRIGHTNESS`（`0x7b`）、向きはソフトで画像を回す。画面の一部だけを書き換える `UPDATE_BITMAP` もある（`lcd_comm_rev_c.py`）。ライブラリの `auto_detect_com_port` が起こす対象に挙げるシリアルは `USB7INCH`・`CT21INCH`・`CT88INCH` と `1a86:ca21` で、`CT50INCH`（`ca50`）は含まない（142・144 行目）
- **macOS で rev C を動かした報告は見つからなかった**（2026-10-09。issue #7 の全 46 コメントは 3.5 インチ rev A の話だけ。題名に mac を含む issue 3 件（#7・#516・#776）も rev C に触れていない。`USB7INCH`・`ca21`・`rev C`・`5 inch`・`5inch`・`5"` で issue を検索した結果も、macOS の報告は無し）。届いたら、(1) ブリッジのシリアルポートを開いて起こせるか (2) 起きた機種のインターフェースを libusb で確保できるか (3) 全画面を送って `full_png_sucess` が返るか、の順に確かめる
- **ライブラリの外も調べた結果（2026-10-09）**: ウェブ検索と、GitHub のコード検索（`chs_5inch` を含むリポジトリ約 20 件）でも、macOS で rev C を動かした例は見つからなかった。プロトコルの文書を持つ `alexwbaule/turing-screen`（Go、README は「Linux Driver」）と `slipalison/bezel`（Rust、GPL-3.0、Linux と Windows。rev C は「serial + wake MCU」で、実機で確かめたのは 8.8 インチ）は、どちらも macOS に対応していない。ライブラリのリリースノートで macOS に触れた 3.9.2（2025-04-01）は issue #7（3.5 インチ rev A）の修正で、3.10.0（2026-04-12）の「USB で通信し libusb を使う新しい機種」は 5.2 インチ（1280×720）などの新しい世代の話で、800×480 の 5 インチ（rev C、3.0.0 から対応）ではない
- **rev A の 5 インチの購入先**: ライブラリの README が UsbPCMonitor 3.5"/5" として紹介する AliExpress の商品 1005003931363455 は、2026-10-09 の時点で商品名が「3.5 インチ」だが、商品画像に 5 インチの品（800×480、77×121 mm、USB-TYPEC、金属、黒と白。側面に USB-C が 2 つで SD カードの差し込み口なし）が載っている。選べる種類（SKU）はページの HTML からは取れなかった
- **TURZX 公式サイトの製品一覧（2026-10-09 に https://www.turzx.com/en/ で確認）**: 4.6"（960×320）・5.2"（1280×720、127×71 mm、USB-C と PH 1.25、デスクトップモード ✓）・12.3"・9.2"・8.8"・8"・3.5"・2.1" の 8 機種。**対応 OS はすべて Windows**（3.5" は Windows 7-11、ほかは Windows 10, 11）。5"（800×480、rev C）は一覧に無い。5.2" の詳細ページに仕様の文章は無く、購入先は Taobao と JD の公式店
- **5.2 インチ（新しい世代）**: ライブラリ 3.10.0（2026-04-12）が対応した「シリアルではなく USB で通信する」世代で、5.2" は作者が実機で試したとある（リリースノート）。`lcd_comm_turing_usb.py`: VID `0x1cbe`、5.2" は PID `0x0050`（720×1280）。命令は 512 バイトの見出し（先頭 504 バイトを DES-CBC、鍵と IV は `slv3tuzx`）で、画像は PNG（1 MB を超えると JPEG）を 1 枚ずつ送る（JPEG 101・PNG 102、明るさは 14）。ドライバーを外す処理は Linux のときだけ（490 行目）。同じ方式の 9.2"（`1CBE:0092`）を、元の記事の Token Dashboard（MIT）は Windows で WinUSB、ほかでは libusb のバルク転送（IN・OUT 各 1 本）で扱う（`docs/turzx-architecture.md`）。WinUSB を使う＝ベンダー独自のインターフェースなので、macOS はドライバーを当てず libusb で確保できる種類。1 枚ごとに完結した画像を送るので、rev A のような画素の数え違いは起きない。**macOS での報告は見つからなかった**（issue #727・#1007・#1008 は Linux。phstudy/turing-smart-screen-cli（MIT）は README に macOS の手順があるが対象は 8.8"）。#727 には、8.8" V1.1 で `1cbe` ではなく `1a86:ca88`・`0525:a4a7` で現れる個体の報告があり、同じ機種名でも中身の世代が違う個体がある。AliExpress には TURZX 5.2" の出品が 10 件以上ある（例: 1005009897099893・1005010058380485。ユーザーが見た出品は 5,474 円・252 点販売・評価 4.6）。商品説明の「デスクトップモード（拡張画面）」は Windows のドライバーによるもので、Mac では使えない
- **ユーザーが見つけた 5.2 インチの出品（2026-10-09）**: AliExpress 1005010058380485（短縮リンク `https://a.aliexpress.com/_c4lVHa5L`）。商品名「TURZX 5.2インチセカンダリースクリーン 1280x720 USB-C拡張スクリーン … Windows 10/11対応」、画像に「USB 5.2-INCH Secondary Screen」「Resolution 1280x720」「Support Extended Screen」「NO HDMI」。公式の 5.2" と同じ新しい世代
  - 新しい世代（`1cbe`）が macOS で画像を表示した報告は、2026-10-09 の時点で見つからなかった。鍵 `slv3tuzx` を含むコードを GitHub で検索した結果、近いものは次のとおり。`RexPhoe/open-turzx`（MIT、TURZX 2.8" `1CBE:0028`）は README に「macOS untested but structurally compatible」。`hieubui2409/pc-screens` は Lian Li 8.8"（`1cbe:a088`）を「bulk vendor-specific, EP 0x01/0x81」と書く（この系統がベンダー独自のインターフェースであることの別の出典）。`suraj-lab/lianli-hydroshift-macos` は macOS で PyUSB を使い、Lian Li の液晶（`1CBE:A034`・`A021`）のインターフェース 0 を確保して、同じ 512 バイトの暗号化した命令を送る（`scripts/lcd-reboot.py`）。ただし送るのは画面の切り替えの命令で、画像の送信ではない
- **5.2 インチ 1005010058380485 の購入条件（2026-10-09 に商品ページで確認）**: 販売者 Elec-Zone Store、6,074 円（クーポンで 5,474 円）、252 点販売、レビュー 56 件（星 5 が 47・星 1 が 4）。保証の表示は「送料無料」「30 日までに届かない場合は返金」「90日以内返品無料」で、詳細は「ご満足いただけませんでしたか？商品到着日から90日以内にご返送ください。各注文の最初の返品送料は無料です（月に最大5回）」。Mac で動かなかった場合は、到着から 90 日以内に返品できる
- **TURZX 以外の 5 インチ前後（2026-10-09 に AliExpress を検索）**
  - WeAct Studio の表示機は 3.5"（320×480）と 0.96"（80×160）だけ（`WeActStudio.SystemMonitor` の README）
  - ブランドの無い「5 インチ IPS Type-C セカンダリスクリーン 800x480 AIDA64非対応」の出品が多数ある（例: 1005006664141782・1005012568167019・1005011900698264）。TURZX と同じ種類の表示機だが、rev A か rev C かは出品からは決められない
  - 「USB ケーブル 1 本・1024x600・デスクトップ拡張」の出品（1005010120850264・1005008288478787）は、モニターとして映すタイプで、説明は「Windows 10/11用」。Mac の記載は無く、映像の方式も書かれていない
  - HDMI で映す 5 インチ（LESOWN の 800×480 など）は、macOS がモニターとして認識する種類だが、デスクトップの一部になる
  - Waveshare 5inch USB Monitor（1005011785357476）は、ライブラリが「ファームウェアを変えないと使えない」とする機種
  - BeadaPanel は AliExpress に無い。メーカーの販売サイト（NXElec store、cjcsh.com）の一覧ページの価格は 5C が $30.00、5S が $73.00（ほかに 2・2W・3・4・6・6P・7・8）。日本への発送と返品の条件は、一覧ページに記載が無かった
- **NXElec BeadaPanel 5 / 5C / 5S**（800×480 または 854×480）: メーカーが通信の仕様書（Panel-Link v1.0・Status-Link v1.1）を公開。USB の ID は `4E58:1001`（手引きのレジストリのキー）、ベンダー独自のバルク端点で PNG・JPEG を送り、`SET_BACKLIGHT` で明るさを変える。メーカーのウェブ版ツール（www.nxelec.com/service/beadatools）は WebUSB（`claimInterface`・`transferOut` など）で通信する。製品ページの対応 OS は Linux と Windows。AliExpress の日本語版で「beadapanel」を検索しても出品は無く、購入先はメーカーサイトの Store（cjcsh.com）
- **普通の小型モニター**: AliExpress には HDMI の 5 インチ（800×480、Raspberry Pi 向け）や 5.5 インチのカメラ用モニターがある。macOS がモニターとして認識するが、デスクトップの一部になり（ウィンドウが移る）、映像出力を 1 つ使い、プログラムも「全画面のウィンドウに描く」形に作り替えることになる
- 電源: USB-C⇔USB-C で電源が入るか（ディスプレイ側が Rd を示すか）は、商品画像と issue からは分からなかった。3.5 インチと同じく、USB ハブの USB-A 端子と USB-A⇔USB-C ケーブルなら給電できる（§4-7）

### 4-10. Claude 以外の利用枠（2026-10-11 調査）

5.2 インチに Claude 以外も載せられるかを調べた。

- Claude: 利用枠 API の `limits` は 3 つ（5 時間・週次・Fable 週次）で、画面に出しているものがすべて
- Gemini CLI（公式 `docs/resources/quota-and-pricing.md`）: Google アカウントでは 1 日の回数（無料 1,000・Google AI Pro 1,500・Ultra 2,000）。5 時間の枠は無い
- Antigravity（公式 https://antigravity.google/docs/plans ）: Pro・Ultra は「5 時間ごとに回復」で週の上限もある。量は公表していない
- この Mac で Orca から使っているのは Antigravity（`agy` 1.3.1）。Gemini CLI（`gemini`）は入っていない。Orca 1.4.222 は Gemini と Antigravity を別々に読む（`app.asar` の `out/main/index.js`）
  - Gemini: `~/.gemini/oauth_creds.json` のトークンで内部 API（`cloudcode-pa.googleapis.com/v1internal:loadCodeAssist`・`retrieveUserQuota`）を呼ぶ。トークンの更新に Gemini CLI 本体の OAuth クライアントを使い、更新したトークンをこのファイルに書き戻す
  - Antigravity: `agy -p /usage --output-format json --print-timeout 20s` を実行して結果の JSON を読む。`agy` 1.1.11 以上が条件で、それより古い版は `/usage` をプロンプトとして扱い枠を使ってしまう（Orca は応答の `num_turns` が 1 以上か `conversation_id` があると取得をやめる）
- `agy` 1.3.1 で `/usage` を実行した結果（2026-10-11）: `status` は `SUCCESS`、`num_turns` は 0（枠を使っていない）。`command.data.groups` に「Gemini Models」と「Claude and GPT models」の 2 グループがあり、それぞれに `window` が `5h` と `weekly` の枠（`remaining_fraction`・`reset_time`）がある。`description` の文言は「Within each group, models share a weekly limit and a 5-hour limit. … your weekly limit is tied directly to your individual tier.」
- **5.2 インチに Gemini の枠を足した**（2026-10-11、ユーザーの指示。`antigravity.py`・`gauge.render_with_gemini`、`run`・`preview` の `--gemini`）。画面はユーザーが見本の 2 案から「案 B」（上の段に Claude Code の 3 枚、下の段に Gemini の 2 枚を横長のカードで）を選んだ。見本は `docs/images/gauge-gemini-1280x720.png`
  - **下の段の名前**（2026-10-13、ユーザーが選んだ）: 見出しを「Gemini」から出どころの「Antigravity」に変え、カードを「Gemini 5時間」「Gemini 週次」にした。値は Antigravity の Gemini のモデルのグループの枠で、Gemini アプリや Gemini CLI の枠ではない（Gemini CLI の上限は公式の `quota-and-pricing.md` に 1 日の回数で書かれている）。「Gemini」だけでは、その区別が付かないため
  - **見出しと明るさを 3.5 インチに合わせた**（2026-10-13、ユーザーの指示「Claude Code・Antigravity の表記と更新時刻は、3.5 インチの表記と文字・明るさを合わせて」）。3.5 インチのサーバー監視の画面（縦置き）は名前 15・時刻 16 ピクセルで、どちらも白。5.2 インチの見出しの時刻を、同じ比になるよう 29→36 ピクセルにした（`gauge.GEMINI_STAMP`。名前は 34 ピクセルのまま。`render_with_gemini` だけで、Gemini を出さない画面は変えていない）。文字の色はもともと同じ白なので、「明るさ」は画面の明るさとして、5.2 インチの自動起動も 3.5 インチと同じ `--brightness 25` にした。パネルが違うので、同じ 25% で同じ明るさに見えるかは実機で見比べることにした（5.2 インチの明るさの命令は 0〜102 の値、3.5 インチは 255 − 明るさ × 255 ÷ 100）。**2026-10-15 に見比べ、5.2 インチは 40% にした（§4-11）**。このときの登録は `scripts/install-launch-agent.sh --device 5.2 --gemini --brightness 25`（同日 15:25 に `--gemini` を外した。次の項目）
  - **5.2 インチに Antigravity の枠を出すのはやめた**（2026-10-13 15:25、ユーザーが決定。自動起動の登録から `--gemini` を外し、`scripts/install-launch-agent.sh --device 5.2 --brightness 25` にした。機能とテストは、横棒の画面と同じく戻せるように残す）。理由: Antigravity は別のプロジェクトの画像生成にしか使っておらず、これまでにかかった上限は画像生成の上限だけ。**`/usage` に画像生成の枠は無い**（グループは「Gemini Models」「Claude and GPT models」の 2 つで、枠は 5 時間と週の 4 つだけ）。画像生成が週の上限に近い時刻に `/usage` を読んでも Gemini の週の枠は 6% で、画面に出しても役に立たない。加えて、15 分ごとの `agy` の起動（約 6 秒）と `implicit/` のファイルの増加が無くなる
  - **5.2 インチの 3 枚の画面のカードの中身を大きくした**（2026-10-13、ユーザーの指示「3.5 インチはサークルなどの表示を大きくした。5 インチでも余白が大きいので同じように表示する情報を大きく」）。`gauge.LARGE`（`layout_for`）で、1280×720 のときだけカードの中身（リング・数字・文字・行の間）を 1.2 倍にした。リングの直径は 225→270 ピクセル。1.3 倍も試したが、中身の高さ 606 に対してカードの高さが 612 で、上下の余白が 3 ピクセルしか残らず、文字がカードの縁に付いた。1.2 倍では上下に 27 ピクセルずつ残る。3.5 インチの大きさ（480×320）の画面は 1 ピクセルも変わっていない（変更前と描き比べた）。見本は `docs/images/gauge-1280x720.png`
  - **「あと…」を「リセット」の見出しと同じ書き方にした**（2026-10-13、ユーザーの指示「あと x 分の表記はリセットと同じように」）。「リセット」には灰色の小さい見出しと白く太い時刻の 2 つがあるので、見本の 2 案を見せ、ユーザーが灰色の見出しのほう（Gray 142・Caption 1・W3）を選んだ。1280×720 のときだけ（`gauge.LARGE` の `quiet_remain`）。3.5 インチの大きさは、2026-10-09 に「薄くて見えない」として白にした経緯があり、12 ピクセルの W3 は「4」の横棒が消えるので、白の W4 のまま（1 ピクセルも変わっていない）。使っていない 2 段の画面も同じ書き方にした
  - **見出しの時刻の大きさを 3 枚の画面にも入れた**（2026-10-13）。3.5 インチに合わせた時刻の大きさ（16 pt 相当、36 ピクセル）を 2 段の画面だけに入れていたため、Antigravity の表示をやめたときに 29 ピクセルに戻っていた。`gauge.LARGE` の `stamp` に移し、1280×720 では 3 枚の画面も 2 段の画面も 36 ピクセルにした
  - **使っていない枠のリセット時刻は出さない**（2026-10-13）。15:19 に `/usage` を読むと、使用 0% の枠の `reset_time` は「取得した時刻＋枠の長さ」だった（5 時間の枠は 20:19、Claude・GPT の週の枠はちょうど 7 日後）。取得のたびに先へずれるので、`remaining_fraction` が 1 の枠はリセット時刻を無し（画面は「--」）にした
  - 内部 API を自分で呼ばず、`agy` の `/usage` を読む。版が 1.1.11 より古ければ呼ばない。応答に `num_turns` が 1 以上か `conversation_id` があれば、起動し直すまで取得をやめる（Orca と同じ止め方）
  - 1 回の実行で `agy` は言語サーバーを起動し、内部 API（`loadCodeAssist`・`fetchAvailableModels`・`retrieveUserQuotaSummary` など）を呼ぶ。約 6 秒かかる（2 回測って 6 秒前後）。キーチェーンの自分のトークンで認証する（このプログラムはトークンを読まない）
  - `--log-file` を付けないと、1 回 21 KB のログが `~/.gemini/antigravity-cli/log/` に増え、`cli.log` の向きがその新しいファイルに変わる（2026-10-11 01:54 の 1 回目で起きた。Orca で動いている agy のログは別のファイルに書き続けていた）。付けると、どちらも起きない。ただし `implicit/` に 450 バイトほどのファイルが毎回 1 つ増える（01:54 と 02:16 の 2 回で 1 つずつ）
  - 実行したフォルダが作業場所になるので、専用の `~/Library/Application Support/claude-usage-display/agy/` で実行し、ログもそこに直近の 1 回分だけ置く。取得は既定で 15 分ごと（`--gemini-interval`、300 秒以上）。launchd は PATH を渡さないので、`agy` は `/opt/homebrew/bin` なども探す（PATH を `/usr/bin:/bin:/usr/sbin:/sbin` に絞って読めることを確かめた）
- **見出しのアイコン**（2026-10-11、ユーザーの指示）: `--icons フォルダ` で `claude.png`・`gemini.png` を見出しの左に出す。Anthropic の Trademark Guidelines（https://www.anthropic.com/legal/trademark-guidelines 、2024-08-01 発効）はロゴの使用に事前の承認を求め、改変を禁じる。Google の商標の指針（https://partnermarketinghub.withgoogle.com/brands/google/trademarks-and-terms/trademark-guidelines-for-proper-usage/ ）は承認された素材だけを使い、製品のアイコンをまねないよう求める。どちらにも個人で使う場合の例外は書かれていない。そこでユーザーが「ロゴは手元だけ」と決めた: 画像は git に入れず、この Mac の `~/Library/Application Support/claude-usage-display/icons/` に置く。README の画像は `--icons` を付けずに作る
  - **アイコンは使わないことにした**（2026-10-11 2:33、ユーザーの指示）。アイコン付きの画面を見たうえで「情報量が多くて見づらくなる」として、自動起動の登録から `--icons` を外した。機能（`--icons`）と、この Mac の画像のフォルダは、戻せるように残している（横棒の画面を残しているのと同じ考え）
  - **5.2 インチの見出しに Claude のマークを出すことにした**（2026-10-15 08:45、ユーザーの指示「5.2 インチの左上に Claude Code のアイコンを付けたい。アイコン＋Claude Code の状態に」）。候補 4 つ（A: Claude.app のアイコン、B: Claude Code の VS Code 拡張機能のアイコン `claude-logo.png`、C: Claude Code のキャラクター `clawd.svg`、D: 拡張機能の `claude-logo.svg` のオレンジのマークだけ）を見出しに入れて実機で順に見せ、ユーザーが D を選んだ。登録は `scripts/install-launch-agent.sh --device 5.2 --brightness 40 --icons "$HOME/Library/Application Support/claude-usage-display/icons"`。Gemini の枠は出していないので、`gemini.png` は使われない。コードは変えていない（2026-10-11 に作った `--icons` のまま。見出しのアイコンは 20 × 2.25 = 45 ピクセル角）
  - **その後、見出しのアイコンを Claude Code のキャラクター（Clawd）に変えた**（2026-10-15 15:11、ユーザーの指示「いまのアイコンとキャラクターのアイコンをもう 1 回比較したい」）。いまのマーク（D）とキャラクター（C）を、5.2 インチに 6 秒ずつ交互に出し（15:10:44 から）、ユーザーがキャラクターを選んだ。45 ピクセルの枠では横 45・縦 35 ピクセルになり、目（約 4 ピクセルの穴）は残る。`claude.png` を差し替え、それまでのマークは `claude-mark.png` に名前を変えて残した。コードは変えていない
  - Gemini アプリ（`/Applications/Gemini.app`、`com.google.GeminiMacOS` 1.128.7.1072、署名の TeamIdentifier `EQHXZ8M8AV`）を入れたあとに調べた結果: `AppIcon.icns` は最大 256×256。`Assets.car` に 1024×1024 のアプリのアイコン（白い角丸の四角に星）と、星の印だけの `AppIcon_Assets/gemini`（1024×1024）がある。`assetutil --info` で一覧を出し、AppKit の `Bundle.image(forResource:)` で PNG に書き出せた。使うことになったら、PDF から切り出した星よりこちらのほうが解像度が高い
  - この Mac の画像の出どころ: `claude.png` は、Claude Code の VS Code 拡張機能の `resources/clawd.svg`（47×38 の枠に `#D97757` の 1 色。目は穴）を、macOS の `NSImage` で 1024×827 の透明の地の PNG に描いたもの（2026-10-15 15:11）。`claude-mark.png`（15:11 まで `claude.png`）は、同じ拡張機能（`~/.vscode/extensions/anthropic.claude-code-2.1.288-darwin-arm64/resources/claude-logo.svg`。SVG の題は「Claude」、色は `#D97757`）を、macOS の `NSImage` で 1024×1024 の透明の地の PNG に描いたもの（2026-10-15）。それまでの `claude.png`（Claude.app のアイコン。`Contents/Resources/electron.icns` を `sips` で PNG にしたもの。1024×1024）は、戻せるよう `claude-app.png` に名前を変えて残した。`gemini.png` は Google Cloud のアイコンのページ（https://cloud.google.com/icons ）の手引きの PDF（`google-cloud-product-icons.pdf`）の 4 ページ目にある Gemini の画像（星の印と「Gemini」の文字の組）から、星の印を切り出したもの（341×340）。配布の ZIP（コアプロダクト・カテゴリ・以前のアイコン）には Gemini の画像は無かった（2026-10-11 に確認）

### 4-11. 実機: 5.2 インチ（2026-10-15、Mac mini M4・Mac16,10、macOS 27.0.1）

2026-10-15 の朝にユーザーがつないだ。§5-9 の手順で確かめた。

- **USB**: `1cbe:0050`、製造元 `TURZX`、製品名 `TURZX1.0`。USB ハブ経由で 480 Mb/s（High Speed）、電源の割り当ては 120 mA。シリアル番号は個体ごとの値なので記録しない。インターフェースは 0 の 1 つだけ（class `0xff`、カーネルのドライバー無し）で、バルクの IN `0x81`・OUT `0x01`（どちらも 512 バイト）。`probe` で「インターフェースを確保できました」。3.5 インチと違い、macOS はシリアルポートを作らない
- **電源を入れただけの画面**: 紫と青の背景の画像に、右上に「TURZX V2」
- **応答**（`test-pattern` の表示。3 つとも `turzx_usb.check_response` の想定どおり「命令番号・`c8`・見出しの時刻 4 バイト」）
  - 命令 10（同期）: 512 バイト。9 バイト目から ASCII で `turzx_0001_0015`（0 でないバイトは 23 バイト目まで）
  - 命令 14（明るさ）・102（PNG）・101（JPEG）: 時刻の後は 0
- **PNG は RGBA で送らないと正しく映らない。**最初に送った RGB の PNG（色の型 2）は、応答は正常なのに、既定の背景が透けたうえで、明るい文字と白の部分だけが縦に 4 回繰り返して描かれた（赤・緑・青の面は出ない）。ライブラリは画面の状態を RGBA の画像として持ち、それを PNG にして送っている（`lcd_comm_turing_usb.py` の `LcdCommTuringUSB.__init__`・`_encode_png`。消去の命令で送る固定の PNG も色の型 6）。同じ確認画面を RGBA（全面不透明）の PNG にして送ると、正しく映った。`encode_image` を RGBA にした
- **画面は 2 つの層でできている。**次の順に送って確かめた
  1. RGBA の PNG（確認画面）→ 正しく映る
  2. JPEG（命令 101。右下に「JPEG」と書いた確認画面）→ 応答は正常だが、画面は変わらない
  3. 全面が透明の RGBA の PNG（720×1280）→ 2 の JPEG の画面が現れる
  JPEG は下の層（既定の背景の画像がある層）に描かれ、PNG は上の層に透明度つきで重なる。1 の不透明の PNG が 2 の JPEG を隠していた。token-dashboard は 9.2 インチで JPEG だけを送っていて（`internal/turzx/protocol.go`）、PNG を送らないので隠れない。このプログラムは PNG で送り、1 MiB を超えて JPEG にしたときだけ、続けて透明の PNG を送る（`TurzxUsb.show`。上の 2→3 の順）
- **向き**: 横置きで、ケーブルを左側に出す置き方のとき、`--flip` 無しで正しい（左上が赤で「左上」）
- **転送時間**（5 回）: 確認画面（RGB の PNG、29,255 バイト）は PNG にする時間を含めて 63〜76 ミリ秒。ゲージ型（見本の値、RGBA の PNG、142,450 バイト）は、PNG にする 20 ミリ秒を含めて 102〜114 ミリ秒。3.5 インチ（約 1.87 秒）の 1/17 ほど
- **常駐**: 自動起動を登録したままつないだ（§5-9 の手順では先に止めることにしていた）。利用枠の常駐は `--device 5.2`、サーバーの状態の常駐は `--device 3.5` なので、同じパネルに 2 つのプロセスが書くことは無い。07:46:29 に「ディスプレイに接続しました」（同期と明るさの応答が想定どおりだった）。このとき送ったのは RGB の PNG で、その画面をユーザーは見ていない
- **`probe` を直した**: 3.5 インチをサーバーの状態の常駐が使っていると、3.5 インチを確保できずに（`USBError(13, 'Access denied (insufficient permissions)')`）その場で終わり、5.2 インチまで確かめなかった。確保できない機器があっても残りを確かめ、最後に終了コード 1 を返すようにした
- **明るさを 40% にした**（ユーザーが実機で決めた）。25%（3.5 インチと同じ値）では「3.5 インチと比べて少し暗い」。上部に「明るさ ○%」と書いた見本の画面で 30・35・40・50% を 6 秒ずつ切り替えて見比べ、ユーザーはいったん 30% を選び、次のリングの地の見比べ（35%）のあとで 35% にした。続けて「あと 5% 明るくしたい」で 40% にした（08:24）。パネルの値は 40 × 102 ÷ 100 = 40（0〜102）
- **色**: ユーザーが「青いリングの色が 3.5 インチよりくすんで見える」と指摘した。調べた結果
  - リングの青い弧（使った分）は同じ色。5.2 インチへ送る PNG は `(0, 145, 255)`、3.5 インチは RGB565（`0x049f`）で `(0, 146, 255)` 相当。見え方の違いはパネルの差
  - リングの地（まだ使っていない分の輪）は、コードの上でも違う。利用枠の画面は青をカードの灰色へ 75% 寄せた `(25, 60, 88)`（`gauge.TRACK_MIX`）、サーバーの状態の画面は青を黒へ 78% 寄せた `(0, 32, 56)`（`monitor_screen.py`）。そのときの 5.2 インチは 2%・13%・0% で、リングのほとんどが地の色だった
  - 地を `(0, 32, 56)` の作り方にした画面と今の画面を、5.2 インチに 5 秒ずつ交互に出して見比べ、**ユーザーは今の地を選んだ**（コードは変えていない）
  - **続けて、弧の青を 5.2 インチだけ `(0, 105, 255)` にした**（08:30 ごろ、ユーザーの指示「3.5 と比べるとリングの現在の値の青がちょっと暗い色に見えるから、もう少し鮮やかな色に」）。3 枚のカードに候補を並べて実機で見比べた。明るい方向（緑を増やした `(0, 165, 255)`・`(0, 185, 255)`）は選ばれず、「いまの色のまま、もう少し濃い色に」で緑を減らした `(0, 125, 255)`・`(0, 105, 255)` を並べ、ユーザーが `(0, 105, 255)` を選んだ。赤 0・青 255 のままなので、彩度は最大のまま。`gauge.LARGE` の `blue` で、3.5 インチ（480×320）の画像は 1 ピクセルも変わっていない（直す前後で 3 種類の画像を比べた）。地は今の `BLUE` から作るので変わらない。3.5 インチのサーバーの状態の画面も `BLUE` のまま
  - **5.2 インチのカードの面をやめ、黒地に縦の区切り線にした**（08:50、ユーザーの指示「3.5 と 5.2 の色が違って見える原因の 1 つが、カードの背景に薄い色が付いていること。カードの面を消して黒背景にし、3.5 と同様に薄く縦に区切り線を」）。`gauge.LARGE` の `cards: False`。区切り線はカードの間の中央に、カードと同じ高さ（CARD_TOP から下の余白まで）で、色は `CARD`（33, 32, 33）、幅は 1 × 2.25 を丸めた 2 ピクセル（サーバーの状態の画面は 1 ピクセル・同じ色）。リングの地は、黒へ寄せる作り（`DARK_TRACK_MIX` 0.22。サーバーの状態の画面と同じ値を定数にした）と、いままでのカードの灰色へ寄せる作りを実機で交互に見せ、ユーザーが前者を選んだ。480×320 の画像・Antigravity を足した画面（カードのまま）・サーバーの状態の画面は 1 ピクセルも変わっていない（直す前後の画像を比べた）。常駐の送り先の向きのテストは、カードの面の色で確かめていたので、左のリングの弧の色で確かめるように直した（逆に回すと落ちることを確かめた）
  - **リングを 1.15 倍にし、「あと…」を日時に寄せた**（09:00 ごろ、ユーザーの指示「カードが無くなった分、下の隙間が気になる」→「リングのサイズを少し大きく。その分リセット以降を下に」→「1.15 倍にしたうえで、あと x 時間の表記を少し上に（リセット時刻との隙間を縮める）」）。リングは 1.00・1.05・1.10・1.15 を、「あと…」の位置は日時との間 27（いま）・22・18 を実機で順に見せ、ユーザーが 1.15 と 22 を選んだ。`gauge.LARGE` の `ring`・`remain_gap`。名前の位置は変えない（`gauge.content_top` が、リング等倍・間 27 のときの中身をカードの高さの中央に置く位置を返す）。結果: リングの直径 270→310 px、日時と「あと…」の隙間 38→24 px（「リセット」と日時の隙間と同じ）、下の余白 54→27 px（左右の余白と同じ。区切り線の下端とも揃う）。名前とリセット時刻は、どちらも Subhead 15 pt × 1.2 × 2.25 = 40 px の W6（ユーザーの質問に答えた）。480×320 の画像・Antigravity を足した画面・サーバーの状態の画面は変わっていない（同じ分に描いて比べた）
  - **両方の画面の、状態ごとの色を実機で見てもらい、すべて今のままにした**（ユーザーの指示「3.5、5.2 ともに全てのアラート状態の色を確認したい」）。見本の値の画面を順に出した（AWS も利用枠の API も呼んでいない）。5.2 インチ: 通常 40%（青）・注意 75%（オレンジ）・危険 95%（赤）／取得の失敗（前回の値のまま、見出しにオレンジの「!」と文言）／値が無い（最初の取得に失敗）。3.5 インチ（左上の名前を状態の名前に差し替え）: 正常／注意（しきい値の 15 ポイント手前からオレンジ）／しきい値超えが 1 回だけ（リングだけ赤）／画面全体が赤（続けて超えた・サイトの異常）／値が届かない（画面全体が赤）／ジョブ障害（見出しにオレンジ）／AWS からの取得失敗（見出しにオレンジ、時刻は「時点」）。監視の停止も画面全体が赤で、同じ色
  - 見比べのスクリプトが 5.2 インチを開いたまま常駐を登録すると、常駐は「ディスプレイを開けません」（`USBError(13, 'Access denied …')`）を 1 回だけ記録し、10 秒ごとに開き直して、スクリプトが終わった後に接続した（08:34:08 → 08:34:28）。背景で起動したスクリプトは SIGINT を受け付けないので、止めるときは SIGTERM を送る
- **Antigravity の枠も実機で一度出した**（ユーザーの指示「取りやめにした Antigravity も表示してみて」）。`--gemini` を付けて登録し直し、08:06:16 に接続、`agy` の取得も失敗なく通った（ログは専用のフォルダの `agy.log` の 1 回分だけ）。実際の値の 2 段の画面を見たうえで、**ユーザーは出さないに戻すと決めた**。08:07 に `--gemini` を外して登録し直した
- 縦置き（`TurzxUsb` の `portrait`）は実機で試していない（この日は横置きだけを確かめた）

### 4-12. 焼き付き対策（消灯）と、確かめる途中の Mac のフリーズ（2026-10-15）

> 無操作の時間を読む間隔は、2026-12-25 に 5 秒から 1 秒にした（§4-41）。

- **きっかけ**: 元の記事の作者（nuits_jp）から、token-dashboard に焼き付き防止を足したので参考に、と返信があった（ユーザーが X のスクリーンショットを共有）
- **token-dashboard の焼き付き対策**（2026-10-12 の PR #42、コミット `8ccc63c`。`docs/usecases/USBディスプレイの焼き付きを防ぐ/`、`internal/display/service.go`・`away.go`、`internal/presence/watch_windows.go`）
  - ずらし: 3 分ごとに、送る画像全体を (0,0)→(4,0)→(4,4)→(0,4)→(-4,4)→(-4,0)→(-4,-4)→(0,-4) の順にずらす。空いた所は画像の左上の角の色で埋める。間隔と量は固定
  - 消灯: 無操作が `Away time`（既定 10 分、1〜240 分。`GetLastInputInfo` を 1 秒ごと）、モニターの電源オフ（`GUID_CONSOLE_DISPLAY_STATE`）、スリープ、ロックなど（`WTSRegisterSessionNotification`）のどれかで、黒の JPEG を送る。消灯中も取得は続ける
- **ずらしは入れない**（ユーザーが決定）。ユーザーの「ずらすのは焼き付き防止に本当になると思う？」に、調べて答えた
  - 液晶の残像は、同じ表示を長く続けると液晶の中にイオンがたまり直流の電圧が残ることで起きる（米国特許 10883049、UCF の論文 https://api.creol.ucf.edu/Publications/9435.pdf ）。一時的で、消せる（Apple https://support.apple.com/en-hk/100952 。対策としてスリープとスクリーンセーバーだけを挙げ、ずらしには触れない）
  - Orient Display（https://www.orientdisplay.com/?p=414321 ）は、静止画を 20 分より長く出さない、動くスクリーンセーバー、表示の定期的な切り替えを挙げるが、ずらしの効き目の説明は無い。NEC の業務用液晶（LCD5710 の説明書）には「画像をゆっくり動かす」機能があるが、量と効果の記述は抜粋に無い。Samsung の Pixel Shift は有機 EL の焼き付きの対策として説明している
  - 4 ピクセルずらして表示が変わるのは、色の境目から 4 ピクセル以内の画素だけ（黒地やリングの内側は変わらない）。画面の端との余白が ±4 ピクセル変わり、2026-10-15 にそろえた余白（左右・下とも 27 ピクセル）が崩れる
  - 3.5 インチは IPS 液晶（CNX Software の 2022-04-29 の記事）。5.2 インチのパネルの種類は、記録した商品情報に無く、商品ページは本文を取得できず確定しなかった
- **消灯の条件**: ユーザーは最初「Mac の画面が消えたとき」を選んだが、確かめる途中で次のことが起き、「無操作 10 分」（`HIDIdleTime`）に変えた（ユーザーが決定）
  - `ioreg -r -c IOMobileFramebufferShim -d 1` の `CurrentPowerState` は、`pmset displaysleepnow` で Mac の画面（3 台）を消しても 1 のままだった（09:14:35〜09:15:01 に 1 秒ごとに記録。ユーザーの同意を得て消した）。Apple シリコンのこの Mac には `IODisplayWrangler` が無い（`pmset -g powerstate IODisplayWrangler` が失敗する）
  - CoreGraphics の `CGDisplayIsAsleep`（SDK の `CGDisplayConfiguration.h` 285〜288 行目「Return true if the display is asleep」）は、ctypes で呼べて 3 台とも false を返した（09:15:58〜59。1 回目 35 ms）
  - **その直後に Mac がフリーズし、ユーザーが再起動した**（起動 09:19:46）。記録（`/Library/Logs/DiagnosticReports/WindowServer-2026-10-15-091656.ips` と `WindowServer_2026-10-15-091720_Mac-mini.userspace_watchdog_timeout.spin`）から分かったこと:
    - WindowServer のメインスレッドが 40 秒応答せず、watchdog が止めた（09:16:16 ごろから。記録の時点で画面の状態は OFF）
    - メインスレッドは TCC の問い合わせ（`com.apple.tcc.preflight.kTCCServiceListenEvent`）で `tccd`（09:16:09 ごろ起動）を待ち、`tccd` は署名の確認で `trustd` を待っていた
    - `trustd` は自分のデータベースのファイルを開く許可を、ESET の Endpoint Security の拡張（`com.eset.endpoint` 10.0.2100.0、「ESET Real-time File System Protection」）に求めて待ち、その ESET は同じ `trustd` を待っていた（互いに待つ行き詰まり）
    - 新しいプロセスの起動（`xpcproxy` 145 件）とファイルを開く処理が EndpointSecurity の順番待ちで止まった。サーバーの状態の常駐の 09:16:22 の「Keychain に鍵がありません」もこの間の失敗
    - 2 つの常駐は待ち状態で、この連鎖に入っていない。`CGDisplayIsAsleep` を問い合わせたスクリプトは、止まった時点では終わっていた。WindowServer の TCC の問い合わせがどのプロセスのためのものかは記録に無く、問い合わせとの関係は確定しなかった
    - ESET の公式情報で、この組み合わせを扱ったものは見つからなかった（ESET の Mac 版でのフリーズの報告は、古い版でフォーラムに複数ある）
  - `HIDIdleTime` は `ioreg -c IOHIDSystem -d 4` で読め、1 回 10 ms ほど。WindowServer にも TCC にも問い合わせない。この Mac は `pmset -g` の `displaysleep 10` なので、10 分で Mac の画面とほぼ同じ時に消える。ずれるのは、Safari などが画面のスリープを止めているとき（USB の 2 台だけが消える）と、ホットコーナーなどで画面をすぐに消したとき（USB の 2 台は 10 分まで点いたまま）
- **作ったもの**（`presence.py`、`turing.py`・`turzx_usb.py` の `blank`・`unblank`、`__main__.py` の `_Resident`、`run`・`monitor` の `--away-minutes`（既定 10、0 で消灯しない））
  - 5 秒ごとに無操作の時間を読む（`POLL_SECONDS`）。読めないときは消灯せずに表示を続け、警告を 1 回だけ記録する
  - 3.5 インチは `SCREEN_OFF`（108）・`SCREEN_ON`（109）（ライブラリの `lcd_comm_rev_a.py` の `ScreenOff`・`ScreenOn` は、この命令を値 0 で送るだけ）。5.2 インチは消す命令が無いので、黒一色の不透明の PNG と明るさ 0。黒の JPEG は前の PNG に隠れる（§4-11）。どちらも実機で真っ暗になり、点け直しも正しく戻ることをユーザーが確かめた（09:33）
  - 利用枠の常駐は、消灯中は取得しない（戻ったときに、止まっていた取得から始める）。サーバーの状態の常駐は取得を続け、画面全体が赤の異常のときは点灯して赤を出す（ユーザーが決定）
  - 消灯までを 1 分にして launchd で動かし、ユーザーが実機で確かめた。ログ: 利用枠 09:53:38 消灯・09:56:01 点灯、サーバーの状態 09:53:40 消灯・09:56:05 点灯。その後、既定の 10 分で登録し直した（09:56:24・09:56:26 に接続）

### 4-13. サーバーの状態の画面の見出しのロゴ（2026-10-15）

- **3.5 インチのサーバーの状態の画面の見出しに、サイトのロゴを出すことにした**（2026-10-15 15:10、ユーザーの指示「5 インチの左上に Claude のアイコンを表示するようにしたけど、3.5 インチの左上に（サイトの）ロゴを表示するようにしたい」）。用意する画像を聞かれ、白一色・背景透明の PNG、一辺 256 ピクセル以上の正方形と答えた（地は普段は黒、異常のときは赤になり、黒や赤のロゴはどちらかで見えなくなるため）。ユーザーが用意した画像は 512×521 の RGBA で、不透明の部分は白（255, 255, 255）だけだった
- `monitor.toml` の `logo` に画像のパスを書く（`~` と、設定ファイルからの相対パスが使える。無ければ設定の誤りとして止める）。画像はアイコンと同じフォルダに置き、リポジトリには入れない。大きさと縦の位置は、利用枠の画面の 3.5 インチのアイコンと同じ（`gauge.ICON_SIZE` の 20 ピクセル角の枠、名前の基準線から 5.5 ピクセル上が中心）。名前はその分（20＋6 ピクセル）右から始まる。`gauge.py` の見出しのアイコンを置く処理を `load_mark`・`paste_mark` に分けて共用した（利用枠の画面は、3.5 インチ・5.2 インチ、Antigravity を足した画面とも、1 ピクセルも変わらないことを確かめた）
- **横置きでは、名前が監視の状態の帯にかかっていた**（ロゴを付ける前から）。横置きは名前と監視の状態が同じ行にあり、帯は 116〜364 ピクセルの固定だった。見本の `example.com`（15 ピクセルの W6 で幅 106 ピクセル、20〜126）は、赤の状態で末尾が帯に隠れ、取得に失敗したときの文言とも重なっていた（README の `monitor-alert.png` に「example.co」まで写っていた）。名前の右端＋8 ピクセルが帯の左端を越えるときは、帯と文言を右へ寄せるようにした（`monitor_screen.TITLE_GAP`）。名前が短いときと縦置き（帯は名前の下の行）は 1 ピクセルも変わらないことを確かめ、README の横置きの 2 枚を作り直した

### 4-14. サーバーの状態の画面の横置きを、数字をリングの中に入れる形にした（2026-10-15）

- **きっかけ**: ユーザーが「縦画面は変えずに、横画面にした場合の画像を」と求め、数字をリングの中に入れた見本を 2 通り描いた（いまの値と、`--demo alert` の値）。案 1 は 2×2 のまま、リングの右に名前としきい値。案 2 は 5.2 インチと同じ 4 つの縦の列（上から名前・リング・しきい値。列の幅が 120 ピクセルなのでリングは半径 47 に縮む）。**ユーザーが案 1 を選び、実機の画面を書き換えるよう指示した**（17:07）
- `monitor_screen.LANDSCAPE` の値だけを変えた。リングは区画の (58, 69) を中心に半径 52・太さ 11（前は (52, 68)・48）。数字はリングの中に 30 ピクセル（% は 14）で中央にそろえる（前はリングの右に 40 ピクセル）。名前は 18 ピクセル（前は 15）、しきい値は 14 ピクセル（前は 12）で、どちらも縦置きと同じ大きさ。左の列の「しきい値 80%」の右端は 238 で、区切り線（240）の 2 ピクセル手前（2 桁の整数のしきい値まで収まる）
- 確かめたこと: 新しい横置きが見本の案 1 と、縦置きが変更前のコードと、正常・異常・ジョブの障害の見本の値で、架空の設定・実際の設定のどちらでも 1 ピクセルも違わない。テストは 144 件すべて通過。足したテスト（`test_landscape_puts_the_number_inside_the_ring`）は、変更前の配置に戻すと落ちる。README の横置きの 3 枚を作り直した（縦置きの 1 枚は、描いた時刻の数字のほかは同じだったので変えていない）
- この時点では横置きの見出しの行は変えず、監視の状態と右上の時刻は 13 ピクセルのままだった（縦置きは 2026-10-11 に 18・16 ピクセルにしてある）。見本を出したときにユーザーへ伝えた
- 常駐を横置きで登録し直した（17:08。`scripts/install-launch-agent.sh --monitor --device 3.5 --brightness 25`。縦置きの `--portrait --flip` を外した。3.5 インチの横置きは `--flip` 無しで正しい向き（§5-6 の 4））
- **実機を見たユーザーが「ヘッダーの監視状況、更新時刻のフォントサイズが小さくて読みづらい」と指摘した。**見本を 2 案描いた。案 A は見出しを 1 行のまま文字だけを縦置きと同じ大きさにする。案 B は縦置きと同じく監視の状態を名前の下の行に移し、2×2 を 28 ピクセル下げる（リングの半径 52→50）。案 B ならアラートも横幅いっぱいの帯に 18 ピクセルのまま収まると伝えて案 B をすすめたが、**ユーザーは案 A を選んだ**
- 案 A: 監視の状態 13→18 ピクセル、点の半径 4.5→6、帯の中のアラート 15→18 ピクセル、右上の時刻 13→16 ピクセル、帯は 6〜32 → 4〜34。帯の幅（116〜364）は変えていないので、長いアラートは帯に合わせて縮む（見本の「トップ HTTP 503（期待 200）　ほか 1 件」は 18 ピクセルでは収まらない）。時刻（「00:00 更新」の幅 84）の左端は 376 で、帯の右端との間は 12 ピクセル（テスト `test_landscape_stamp_stays_right_of_the_pill`）。見本の案 A と、正常・異常・ジョブの障害・取得の失敗の見本の値で 1 ピクセルも違わず、縦置きは変わらないことを確かめた。README の横置きの 3 枚を作り直した
- ユーザーが実機を見て「サーバー監視状況のモニターはこれでOK」と確定した（17:15 ごろ）

### 4-15. この Mac の状態の画面（2 台目の 3.5 インチ）の設計で決まったこと（2026-10-15）

ユーザーが 2 台目の 3.5 インチを注文した（16:12）。この Mac（Mac mini M4・`Mac16,10`、メモリ 32 GB）の状態を出す画面で、まだ作っていない。設計で決まったことを残す。

- **リングは 4 つ: CPU・メモリ・ディスク（内蔵）・SSD（外付けの `/Volumes/SSD`、4 TB）。**4 つ目をスワップにするか SSD にするかを聞かれ、SSD をすすめた。理由は次のとおり
  - Apple が判断の基準にしているのは、スワップの量ではなくメモリプレッシャーの色（緑・黄・赤。黄は「いずれ RAM が足りなくなる可能性」、赤は「RAM が足りない」。https://support.apple.com/guide/activity-monitor/check-if-your-mac-needs-more-ram-actmntr34865/mac ）。メモリプレッシャーはスワップの頻度などから決まる（https://support.apple.com/guide/activity-monitor/view-memory-usage-actmntr1004/mac ）ので、スワップのリングはメモリのリングと重なる
  - 赤のときに Apple が示す対処は RAM を足すことだけだが、M4 の Mac mini はメモリを購入時に選び、32 GB が上限（https://support.apple.com/en-us/121555 ）。この Mac はすでに 32 GB なので、できるのはメモリを多く使うものを閉じることだけ
  - 10/10〜10/15 のメモリ不足の報告（`JetsamEvent-*.ips`）9 件は、どれも `stickersd` が自分の上限を超えた（`per-process-limit`）もので、Mac 全体の不足ではない。一方、今朝の再起動の前の約 7.4 日で、スワップへの書き出しは 10,204,950 ページ（約 167 GB。`WindowServer-2026-10-15-091656.ips` の `swapouts`）。今朝のフリーズの原因はスワップではない（§4-12）
  - スワップはリングにせず、見出しの下の行でメモリの逼迫を警告するときに量を添え、常駐のログに記録し続ける案を出した
- **向きは横置き。配置は `monitor_screen.LANDSCAPE` と同じ**（数字をリングの中、名前と下の行をリングの右。見出しは §4-14 の案 A の大きさ）。ユーザーが見本で、2×2 の案（案 1）を選んだ。5.2 インチと同じ 4 つの縦の列の案（案 2）は選ばれなかった
- **下の行はしきい値ではなく量**（15:56 にユーザーが選んだ）。表記はスラッシュの前後に空白を入れない（「14.1/32 GB」「327/494 GB」「1.6/4.0 TB」）。空白を入れると、左の列の「327 / 494 GB」（14 ピクセルで幅 98）が区切り線（240）を越える（右端 244）。詰めると右端 235
- **CPU の下の行は「性能 N%」「効率 N%」の 2 行**（ユーザーが「今のままでいい」と決めた）。性能は高性能コア 4 つ、効率は高効率コア 6 つの使用率の平均（`host_processor_info` の CPU ごとの値。デバイスツリーの `cluster-type` で cpu0〜5 が E、cpu6〜9 が P であることを確かめた）。1 行の「性能 31%・効率 32%」は区画に収まらず縮むので 2 行にした
- **名前と 1 行目の位置は、サーバーの画面と同じ**（`LANDSCAPE.label`・`threshold`。CPU の 2 行目は 18 ピクセル下）。CPU だけ 2 行あるため、区画ごとに文字のまとまりを縦の中央にそろえると、CPU とメモリの名前の高さがずれた（ユーザーが指摘）。名前を 9 ピクセル上げる案も見せたが、2 台を並べたときに高さがそろうこの案をユーザーが選んだ
- 値の取り方（どれも管理者権限なしで読める。見本を描いたときに使った）: メモリは `100 - kern.memorystatus_level`（量は 32 GB×割合）。ディスクと SSD は `volumeAvailableCapacityForImportantUsage`（スナップショットなど自動で空く分を空きとして数える。内蔵は 494 GB 中 327 GB で 66%、空きをそのまま数えると 77%）。**スナップショットを消した直後は、実際より低く出る（§4-39）**
- 見出しの下の行は、最後のバックアップの時刻（「バックアップ 8:33」、緑）。読み方と、異常のときに出す候補（メモリの逼迫の段階、熱による性能の制限、SSD の状態）は、同じ日に別の会話で調べてユーザーが了承した（16:23）
- **リングの色を変えるしきい値**（ユーザーが推奨どおりに決めた。17:2x）。見本ではサーバーのアラームの値（CPU 80・メモリ 85・ディスク 90）を仮に借りていたので、項目ごとに根拠を調べ直した。オレンジはしきい値の 15 ポイント手前から（サーバーの画面と同じ）
  - CPU: 80%。更新の間隔（1 分）の平均で判定する（一瞬の値だと短い山でも赤になる。サーバーの CPU も 1 分の平均で 80%）。Apple に CPU の使用率の目安の資料は無い
  - **メモリ: 割合のしきい値を使わず、`kern.memorystatus_vm_pressure_level` で色を変える**（2 警告でオレンジ、4 危険で赤。弧の長さは使用率のまま）。macOS（圧縮が有効）の逼迫の段階は、圧縮されずに残っているメモリが圧縮のしきい値を下回るかで決まり（xnu-12377.1.9 の `osfmk/vm/vm_pageout.c` の `VM_PRESSURE_NORMAL_TO_WARNING`・`VM_PRESSURE_WARNING_TO_CRITICAL`、10300〜10335 行目）、`memorystatus_level`（画面の割合の元）は使われていないため、固定の割合は macOS の判定と一致しない。アクティビティモニタのメモリプレッシャーの色（緑・黄・赤）と同じ考え方にそろう
  - ディスク（内蔵）: 90%（自動で空く分を空きとして数えた値で、赤は空き 49 GB 未満、オレンジは 124 GB 未満）。macOS のアップデートに要る空きは Apple の「How to download and install macOS」（https://support.apple.com/en-us/102662 ）に書かれておらず、Apple 以外の資料では 35〜60 GB（大学の案内で 50 GB など）。赤の境目はその範囲に入る
  - SSD: 90%（赤は空き 400 GB 未満、オレンジは 1 TB 未満）。データを置くだけなので OS としての必要量は無く、使い方で決める値。95% も選べると伝えた
- 2 台目は USB のシリアル番号が 1 台目と同じ `USB35INCHIPSV2` なので、挿す USB の位置で見分ける作りになる（別の会話が `ioreg` で確かめた）。届いたら、2 台目のシリアル番号を `system_profiler SPUSBHostDataType` で確かめる
- **実装した**（2026-10-15、ユーザーの指示「元のセッションが行方不明。実装はこのセッションで進めて」。設計を決めた会話のプロセスが 16:44 に止まったため、この会話で作った）
  - `local` コマンドと常駐（`__main__.LocalRunner`。`MonitorRunner` を土台に、取得と描画の呼び出しだけを差し替える）、値の取得と組み立ては `local_monitor.py`。`monitor_screen.render` に、下の行の文言（`MetricValue.detail`。2 行目は `DETAIL_LINE`＝18 ピクセル下）、リングの色の決め打ち（`MetricValue.tint`）、異常が無いときの見出しの文言（`note`）を足した。どれも省けば前のとおりで、サーバーの画面は、見本の値・向き・取得の失敗の組み合わせ 26 通りで変更前と 1 ピクセルも違わないことを確かめた
  - 同じ機種の 3.5 インチを USB の位置で選ぶ `--location`（`test-pattern`・`run`・`monitor`・`local`）。位置は macOS の Location ID（上の 8 ビットがバス、続く 4 ビットずつが端子の番号）で、pyusb の `bus`・`port_numbers` から組み立てた値が、この Mac の 17 台で `ioreg -p IOUSB` と一致した。`probe` が位置を出し、3.5 インチは位置ごとに確保を試す
  - CPU の番号と種類の対応を実測で確かめた: `taskpolicy -b`（バックグラウンドの優先度。高効率コアで動く）で `yes` を 4 つ動かすと、`host_processor_info` の 0〜5 番だけが 87% 前後に上がり、6〜9 番は 27% 前後のままだった。デバイスツリーの `cpu0`〜`cpu5` が E であることと一致する
  - `host_processor_info` の結果はカーネルが割り当てたページに入るので、`vm_deallocate` で返している（返さないと 1 分ごとに 1 ページずつ増え続ける）
  - TimeMachineEditor の「Last run」は、成功したときだけ更新される（`/Library/Logs/TimeMachineEditor/scheduler.log`。10/15 の夜中の 5 回の失敗の間は 10/14 9:19 のままで、8:35 に更新された）。失敗した試行は「Last try」
  - 熱の段階は、公開ヘッダー `libkern/OSThermalNotification.h` の通知（`kOSThermalNotificationPressureLevelName`）で読む。macOS の値は 0 Nominal・1 Moderate・2 Heavy・3 Trapping・4 Sleeping で、2 から見出しに出す（Moderate で出すかは決めていなかったので、性能の制限がはっきり起きている Heavy からにした）。バックアップが古いとみなすのは 36 時間（毎日のバックアップが 1 回抜けたら気付けるように）。この 2 つはユーザーに確かめていない値で、README に書いた
  - テストは 165 件すべて通過（足したのは、`tests/test_local_monitor.py` の 13 件、描画 3 件、USB の位置 1 件、常駐 2 件、引数 1 件）
  - launchd から `local --preview` を 1 回だけ動かして確かめた（18:08。確かめ用の LaunchAgent は、終わってから外した）。Time Machine の設定ファイルは `PermissionError` で読めず、`tmectl info` の時刻（8:35）が見出しに出た。`run`・`monitor` の常駐も新しいコードで起動し直し、どちらも接続を待つ状態で動いている（新しいモジュールは起動時に読み込まれるため）
  - 実機ではまだ表示していない。2026-10-15 17:31 に 2 台のディスプレイ（3.5 インチと 5.2 インチ）がどちらも USB から外れ（ログ「ディスプレイが外れました」）、実装を終えた時点でもつながっていなかったため
- **最後のバックアップの時刻の読み方を、`tmectl` からバックアップ先のスナップショットの名前に変えた**（2026-10-16）。ユーザーが TimeMachineEditor をアンインストールし、macOS の自動バックアップ（1 時間ごと）に戻すと決めたため
  - きっかけ: 夜中（3:00〜）のバックアップは毎晩失敗し、朝に Mac を使い始めた後の試行だけが成功していた。10/16 の Time Machine のログでは、3:28〜3:47 に「ロック中は読めない項目」（`unreadable while device locked`。位置情報の学習・LINE・音声認識の一時ファイル）の記録があり、4:07:12 に `Backup failed: BACKUP_FAILED_DEVICE_LOCKED (80)` で失敗した。TimeMachineEditor の記録では 3:00〜4:59 に操作が無く、5:07 の試行（操作のある時間に重なった）は 6:29 に成功した
  - launchd から読めるかを、確かめ用の LaunchAgent で確かめた: `tmutil latestbackup` は「requires Full Disk Access」で読めない。`tmutil destinationinfo`（バックアップ先の Mount Point）と `diskutil apfs listSnapshots /Volumes/backup`（`com.apple.TimeMachine.2026-10-16-062646.backup` のような名前。この Mac の時刻）は読める。設定ファイルの `SnapshotDates` と同じ時刻（6:26:46）が得られ、launchd から `local --preview` を動かすと見出しに「バックアップ 6:26」が出た
- **見出しの Apple のロゴ**（2026-10-20、ユーザーの指示「apple のロゴを入れたい」）。`local` に `--logo`（画像のパス。無ければ引数の解析で止める）を足し、サーバーの状態の画面の `logo` と同じ描き方（20 ピクセル角の枠、名前の字の高さの中ほど）で名前の左に出す
  - 画像は、macOS の SF Pro（`/System/Library/Fonts/SFNS.ttf`）の U+F8FF（Option-Shift-K で打てる Apple のロゴの文字）を、512 ポイントで白一色・背景透明に描き、周りの透明な余白を切って作った（316×388 ピクセル）。`~/Library/Application Support/claude-usage-display/icons/apple.png` に置いた。この文字を持つフォントは、SFNS・SFNSRounded・SFCompact・Helvetica・HelveticaNeue・LucidaGrande だった（ヒラギノ角ゴシック・Apple Symbols・Menlo は、存在しない文字と同じ形になる）
  - **画像はリポジトリに入れない**（Claude・Gemini のロゴと同じ扱い）。Apple の「Guidelines for Using Apple Trademarks and Copyrights」（https://www.apple.com/legal/intellectual-property/guidelinesfor3rdparties.html 、Unauthorized Use の 2）は、Apple のロゴやアイコンを、書面による商標のライセンス（販売店契約など）による場合を除き、どの目的にも使えないとしている。ユーザーに伝えた。README の画像・テストは `--logo` を付けずに作る（テストは白い四角の見本を使う）

### 4-16. 利用枠の常駐が `run --help` に置き換わり、5.2 インチが一晩点いたままだった（2026-10-17）

- **気付いたこと**（05:00 ごろ、起きたユーザーが報告）: Mac の画面は消え、3.5 インチも消えていたが、5.2 インチは点いたままだった。3.5 インチは正しく動いていた（ログ: 00:46:20「席を離れたので消灯しました（無操作 10 分）」、05:04:11「操作が戻ったので点灯しました」）
- **原因**: 2026-10-16 22:16:21、別の会話（サーバーの画面の確認済みの障害を足した作業。`d2e7c11`）が、テストの後に `scripts/install-launch-agent.sh --help >/dev/null 2>&1` を実行した。スクリプトは登録の前に本物の引数解析を通してオプションを確かめるが、argparse は説明を出すと 0 で終わるため、誤りなしとみなして `run --help` を常駐として登録した（`~/Library/LaunchAgents/jp.co.studioc.claude-usage-display.plist` の更新時刻 22:16）。出力を捨てていたので、その会話は気付いていない
  - 前の常駐は 22:16:24 に SIGTERM で終わった。終わるときに画面を消さない作りだったので、5.2 インチは 22:16 の画面を明るさ 40 で約 6 時間 50 分出し続けた
  - `run --help` は説明を出して 0 で終わり、launchd（`KeepAlive`）が約 10 秒ごとに起動し直した（ログに説明が 2,406 回）。ディスプレイを開かないので、席を離れたときの消灯も効かなかった
  - `DRY_RUN=1` で再現した: 直す前のスクリプトは `--help` でも省略形の `--he` でも plist を作った
- **ユーザーの指示で次を行った**
  - 前の登録（`scripts/install-launch-agent.sh --device 5.2 --brightness 40 --icons "$HOME/Library/Application Support/claude-usage-display/icons"`）に戻した（05:12:45 に接続）
  - 登録スクリプト: 引数の確かめで `SystemExit(0)`（コマンドの本体まで進まずに説明を出した）を見分け、「説明を表示しただけで、登録は変えていません」と出して 0 で終わる（`tests/test_install_script.py`。`DRY_RUN=1` で動かすので登録はしない）
  - **3 つの常駐とも、終わるときに画面を消してから閉じる**（`_Resident._shutdown`。消灯中なら消し直さない。外れていれば黙って閉じる）。ユーザーが推奨どおりに決めた
  - 3.5 インチの初期化（`TuringRevA.initialize`）で `SCREEN_ON` も送る。前のプロセスが終わるときに `SCREEN_OFF` で消すため。`SCREEN_OFF` の後に明るさの命令だけで点くかは確かめていない
- **確かめたこと**: テストは 173 件すべて通過。終わるときに消すテストは、直す前の閉じ方に差し替えると落ちる。実機では、05:15〜05:16 に 2 つの常駐を `launchctl kickstart -k` で 2 回ずつ起動し直した（1 回目で新しいコードを読み込み、2 回目で「終わるときに消す → 次の起動で点ける」を通す）。2 回目の停止で 5.2 インチの常駐の終わりまでが 17 ミリ秒から 92 ミリ秒に延び（黒の画像と明るさ 0 の分）、どちらもエラーなく接続し直した。05:16:31 に利用枠の常駐を `launchctl bootout` で外すと、5.2 インチは真っ暗になり、3.5 インチは（消してから起動し直した後に）サーバーの状態の画面を出していることを、ユーザーが実機で確かめた。05:16:59 に同じ plist で読み込み直した
- **登録スクリプトを確かめるときは `DRY_RUN=1` を付ける。**付けずに実行すると、`--help` 以外は本当に登録し直す

### 4-17. 監視の障害の見出しに、件数だけでなく名前と理由を出した（2026-10-22）

- きっかけ: ユーザーの指摘「実際に障害じゃないのに出てるケースが多い。このままだと表示されても見なくなる」。サービス側で過去 15 日の障害の表示 8 回を調べると、サービスが実際に壊れていたのは 1 回だけで、残りは監視の設定の配り直し待ちや、ジョブの中身の様子だった。見出しは「監視の障害 1 件」としか出さないため、毎回状態ファイルを読まないと見分けられなかった
- 見出しの注意: 1 件なら「名前: 理由の最初の文（括弧の中を除く）」、複数なら「件数（先頭の名前 ほか）」。名前は `state.names` → 状態ファイルの項目の `name` → ID の順で選ぶ（サービス側の監視が 2026-10-22 から `name` を書く）。20 文字を超えたら切る（480×320 では長い名前で文字が最小まで縮み、右の時刻に重なった）
- サービス側の是正（監視の設定の配り直しの自動化・ジョブの失敗の区分）は、そのサービスの非公開のリポジトリに記録した


### 4-18. 異常のときだけ、見出しの名前を出さず、異常の文言を大きくする設定（2026-10-22）

> ロゴと右上の時刻も、異常の間は出さないように変えた（§4-23）。

- **経緯**: 実機のサーバーの状態の画面（3.5 インチ・横置き）で、監視の障害の見出し（「名前: 理由」）が、名前の右の帯（幅 248 ピクセル）に収めるため 10 ピクセル前後まで縮み、読めなかった（ユーザーの指示「エラーが小さくてかなり読みづらい。もっと大きいフォントサイズでエラー表示したい」）。最初は名前を常に消す形（`show_title`）で作ったが、ユーザーが「通常時はアイコンの隣の名前を出しておき、エラー発生時だけ名前を出さず大きい文字で出す」へ直した（同日。設定名を `large_alerts` に改めた）
- **決めたこと**: `monitor.toml` の `large_alerts = true`（既定 false）で、横置きに異常（赤の画面の異常・見出しの警告・取得の失敗）があるときだけ、見出しの名前を出さず、帯と文言を名前の分だけ左へ広げる（ロゴと右上の時刻は残す）。異常が無いときは名前と「監視 正常」（18 ピクセル）を従来どおり出す。異常の文言は、1 行なら 24 ピクセル、収まらなければ 2 行にして 21 ピクセルから 17 ピクセルまで収まる最大の大きさにする。2 行に分ける位置は、「名前: 理由」・「…　ほか N 件」・「件数（名前 ほか）」の順に探し、どこでも収まらなければ字数で折り返して 2 行目を「…」で切る（`monitor_screen._big_lines`）。赤の画面の 2 行は、白い帯を 2〜54 ピクセルに広げる（区切り線の始まり 56 ピクセル・リングの上端 61 ピクセルの手前）
- **縦置きには効かない**（縦置きは見出しの行が別の配置で、2026-10-11 に大きくした経緯がある）
- テストは `tests/test_monitor_screen.py` の `HiddenTitleTest`（分け方・異常のときだけ名前が消えること・縦置きが変わらないこと）

### 4-19. メモリの逼迫の注意を、スワップの読み書きが続いているときだけ出す（2026-10-25）

- **経緯**: 卓上の 3.5 インチ（この Mac の状態の画面）に「メモリ逼迫　スワップ 4.1 GB」が毎日出た。記録（`claude-usage-display-local.log`）では、段階 2 になった回数が 10-21 に 15 回・10-22 に 10 回・10-23 に 8 回・10-24 に 3 回で、段階 4 は 1 度も無い。段階 2 のときの 15 秒間の測定（10-23 20:03・10-25 01:13）では、スワップの読み書きは 0 で、動作は重くなっていなかった。32 GB の Mac で普段の作業をすると段階 2 は日常的に出るため、注意に慣れて、本当に重いときに気づけなくなる（ユーザーの質問「段階 2 の場合はアラートを出す程ではない？」）
- **決めたこと**（ユーザーが推奨案を選択）: 見出しの注意は、**段階 4（危険）のとき、または段階 2 でスワップの読み書きが 1 MiB/秒以上のとき**だけ出す（`local_monitor.SWAP_ACTIVE`）。**リングの色は変えない**（段階 2 はオレンジ・段階 4 は赤。10-15 の決定どおり）
- **読み書きの速さ**: `host_statistics64`（`HOST_VM_INFO64`）の `swapins` と `swapouts` の合計ページ数を、直前の取得との差と時刻の差で割る（既定の間隔は 60 秒の平均）。構造体の読み取りは `vm_stat` の値と一致することを確かめた（差 0・ページの大きさ 16,384 バイト）。**初回（前回が無い）やカウンターが戻ったときは速さが読めないので、段階 2 では注意を出さない**
- **しきい値 1 MiB/秒の根拠**: この Mac の起動後 7 日間の平均は約 50 KB/秒（`vm_stat` の `Swapins` と `Swapouts` の合計 1,672,191 ページ）で、その約 20 倍。重くなる状態の実測値はまだ無い。注意が出ない・出すぎるときは、この値を調整する
- 2026-12-24 に、この状態が 5 分続いたときだけ出すように変えた（§4-40）
- テストは `tests/test_local_monitor.py` の `test_memory_alert_needs_danger_or_swap_activity`・`test_swap_rate`（188 件すべて通過）。実機で段階 2・読み書き 0 のとき注意が出ないことも確かめた

### 4-20. 429 の後、Retry-After より早く取りに行き、もう一度 429 になっていた（2026-10-27）

- **気付いたこと**: 引き継ぎのときにログ（`claude-usage-display.log`）を読むと、2026-10-26 16:03:01 の 429（Retry-After 218 秒。「次の取得は 16:06:39」）の後、16:06:37 に取りに行き、また 429（Retry-After 2 秒）を受けていた。次の取得は 2 分後（`--interval` 120 秒が下限）になり、取得が戻るまで 5 分 37 秒かかった
- **原因**: `Runner._fetch_if_due` が、要求を送る前の `time.monotonic()` に待ち時間を足して次の取得を決めていた。Retry-After は応答の時点から数える値なので、応答にかかった時間だけ早く取りに行く。ログの「次の取得は …」は応答の後の時刻から計算していたので、記録と実際の取得がずれていた
- **これまでの回数**: ログの 429 の記録 59 件（2026-10-05 から）のうち 4 件。予定より早かった秒数と 2 回目の Retry-After は、10-21 05:46 が 1.31 秒→1 秒、10:20 が 2.42 秒→3 秒、11:02 が 2.58 秒→3 秒、10-26 16:06 が 1.26 秒→2 秒。どれも早すぎた秒数を切り上げた値で、サーバーは残りの秒数を切り上げて返している。応答を受けた時点から数えれば足りるので、余裕の秒数は足していない
- **直したこと**: 失敗したときは、応答を受けた後の `time.monotonic()` から次の取得を決める。成功したときの 2 分ごとの間隔は変えていない。テスト `tests/test_runner.py` の `test_retry_after_counts_from_the_response` は、直す前のコードでは `1218.0 != 1219.3` で落ちる（189 件すべて通過）
- サーバーの状態・この Mac の状態の常駐は、利用枠の API を呼ばないので関係しない

### 4-21. 3.5 インチ 2 台の横置きの名前を 18→22 ピクセルにした（2026-10-27）

- **経緯**: ユーザーの指示「3.5 インチモニター 2 台ともサークル右側の CPU、メモリなどの文字をもう少し大きくしたい」。2 台はどちらも `monitor_screen.LANDSCAPE` で描くので、その名前の大きさ（`label` の 4 つ目）だけを変えた。下の行（しきい値・量・性能と効率。14 ピクセル）と縦置きは変えていない
- **見本**: いまの値で、18（いま）・21・22 ピクセルの 2 画面を描いて見せ、**ユーザーが 22 ピクセル（推奨）を選んだ**。22 は、名前を左へ寄せずに入る最大の大きさ。左の列の「ディスク」（W6 で幅 87）の右端は 233 で、区切り線（240）まで 7 ピクセル。右の列の「スワップ」の右端は 463 で、その下の「しきい値 90%」の右端（468）より内側。24 ピクセルにすると「ディスク」の右端が 241 になり区切り線に触れるので、名前と下の行をそろえて左へ寄せる必要があり、見本に入れなかった。名前の基準線（区画の 65）は変えていない
- テスト `tests/test_monitor_screen.py` の `test_landscape_long_labels_fit_their_cells` を足した（左の列は区切り線の 4 ピクセルより手前、右の列は「しきい値 90%」の右端まで）
- **README の画像**: 横置きの 5 枚（`monitor-normal`・`monitor-alert`・`monitor-jobs`・`local`・`local-warning`）を、前と同じ時刻（10-15 17:11・18:06）に固定して描き直した。18 ピクセルで描くといまの画像と 1 ピクセルも違わないことを確かめたうえで、22 ピクセルとの違いが名前のところだけであることを確かめた。`monitor-jobs.png` だけは、§4-17（`e430150`）で見出しの書き方を変えたときに作り直されておらず、「ジョブ障害 2 件」のままだったので、見出しも「ジョブ障害 2 件（nightly-backup ほか）」に変わった
- **続けて、下の行の色と大きさ・リングの中の % を変えた**（§4-22）
- **テストの直し**: 同じ日に macOS が 27.2 に上がって再起動した（14:10）後、`test_local_monitor` の `test_reads_this_mac` が落ちた。スワップの読み書きの累計（`swap_pages`）を「0 より大きい」と決めつけていたが、再起動の後にスワップを一度も使っていなかった（`vm_stat` の Swapins・Swapouts も 0）。読み方は正しかったので、`vm_stat` の合計を前後の 2 回の読み取りではさむ形に直した

### 4-22. 「あと…」・しきい値を白にし、リングの中の % を外して数字を大きくした（2026-10-27）

- **ユーザーの指示**: 「5.2 インチ あと x 時間、3.5 インチ しきい値のテキストカラーを他と同じ白にしたい（視認性を上げる）」「5.2 インチの方はフォントサイズも大きくしたい」「3.5 インチはフォントサイズ大きくできない？」「サークル内の % 表記は外して数値のフォントサイズ大きくできる？」「まずはサンプル画像を作成して」
- **見本**: 5.2 インチ 2 案（「あと…」38・40 ピクセル、数字 97・108 ピクセル）と、3.5 インチ 3 案（下の行 14・15・16 ピクセル）を描いた。最初は画像の場所を書いただけで選んでもらおうとし、ユーザーから「画像が確認できてない」と言われたので、`open -a Preview` で Mac の画面に開いた。**見本を見せるときは、場所を書くだけでなく、プレビューで開く**
- **決めたこと**（ユーザーが選んだ）
  - 5.2 インチ: 「あと…」を灰色の 32 ピクセルから白の 38 ピクセルに（案 A の大きさ）、数字を 76→108 ピクセルにして % を外す（案 B の大きさ）。`gauge.LARGE` の `remain_pt`・`remain_color`・`number`・`percent_sign`。「リセット」の見出しは灰色のまま。38 ピクセルにすると字の下端が 0.55 ピクセル下がり、下の余白が左右の 27 ピクセルを下回る（`test_content_is_enlarged_and_still_fits`）ので、`remain_gap` を 22→21.75 にした（日時との間は 24→18 ピクセル）。名前の位置は変わらない（`content_top` は `remain_pt` を既定に戻して測る）
  - 3.5 インチ 2 台（案 B）: 下の行（しきい値・量・性能と効率）を灰色から名前と同じ色（赤の画面では、異常の項目は白・ほかは薄い色）にし、14→15 ピクセルにした。数字は 30→38 ピクセルにして % を外した。15 ピクセルの「しきい値 80%」（幅 99）を区切り線の手前に収めるため、名前と下の行を 126→119 へ寄せた（リングとの間は 16→9）。CPU の 2 行の間は 18→19。`monitor_screen.LANDSCAPE` の `bright_detail`・`number`（% の大きさ 0 は出さない）・`threshold`・`label`。縦置き（`PORTRAIT`）は変えていない
  - 16 ピクセル（案 C）は、リングも左へ寄せる必要があり、リングと文字の間が 7 ピクセルまで詰まるので選ばれなかった
  - **3.5 インチの下の行の白は、同じ日に灰色へ戻した。**実機を見たユーザーの指示「3.5 インチはがちゃがちゃするからやっぱりしきい値のフォントカラーは元に戻して」。15 ピクセル・左へ寄せた位置・% を外した 38 ピクセルの数字はそのまま。白にする指定（`bright_detail`）は使わなくなったので消した。テストは `test_landscape_detail_stays_gray_and_the_number_has_no_percent_sign` に書き直した。README の横置きの 5 枚も描き直した（変わったのは下の行だけ）
- Gemini の枠を足した画面（`render_with_gemini`。いまは使っていない）は、`_remain_style` を共有するので、「あと…」が白の 32 ピクセル（前は灰色の 27）になる。カードに収まることを画像で確かめた。この画面のリングの数字と % は変えていない
- 確かめたこと: 値を足す前に、既定のまま描いた 3 画面が直す前と 1 ピクセルも違わないこと。3.5 インチの実装が見本の案 B と 1 ピクセルも違わないこと。テストは 192 件すべて通過（足したのは `test_number_is_larger_without_percent_sign`・`test_landscape_detail_is_white_and_the_number_has_no_percent_sign`。`test_remaining_time_is_written_like_the_reset_caption` は `test_remaining_time_is_white_and_larger` に書き直した）
- README の画像: 5.2 インチの 2 枚（`gauge-1280x720`・`gauge-gemini-1280x720`。10-15 08:58・08:34）と、3.5 インチの横置きの 5 枚を、前と同じ時刻で描き直した。いまのコードで描くと前の画像と 1 ピクセルも違わないことを先に確かめ、3.5 インチは見出しが変わらないことも確かめた

### 4-23. 5.2 インチにサーバーの状態、3.5 インチに Claude の週次を出す見本（2026-11-02）

- **ユーザーの指示**: 「claude ultra にアップグレードしたのでそのうち 5 時間制限はなくなるはず。なので、5 インチモニターには（サービス名）の状態、3.5 インチモニターには claude の週次を表示させたい。実行はまだ実施せず、画像作成して欲しい」（サービス名はここに書かない）
- **Ultra の 5 時間の制限**（同日に調べた）: 公式の記事「What is the Ultra plan?」（https://support.claude.com/en/articles/17728952-what-is-the-ultra-plan ）は、"Verified Ultra accounts don't have a five-hour limit."・"If your account isn't verified yet, a temporary limit applies." とし、検証はアカウントと支払いの履歴で自動で行われ、Settings > Usage に Current session の欄が無ければ検証済み、と書く。検証にかかる日数は書かれていない。Max 20x は Ultra に名前が変わった。18:26 に利用枠の API を呼ぶと、`kind: "session"`（16%、`is_active: true`）が返った。Keychain のログイン情報の `rateLimitTier` は、10-05 の記録の `default_claude_max_5x` から `default_claude_max_20x` に変わっていた（同日 18:19 に更新）。検証が済んだ後に API が 5 時間の枠をどう返すかは、公式の文書に無く、まだ起きていない
- **ユーザーが選んだこと**
  - 5.2 インチ: 案 1（3.5 インチの横置きと同じ 2×2 を、高さの比 2.25 倍で 1280×720 に広げる）。横 1 列に 4 つ並べる案 2 は選ばれなかった。**エラーのときは、左のロゴと右の更新時刻も出さず、見出しの 1 行をまるごと使う。この Mac の状態の画面も同じ**
  - 3.5 インチ: 案 A（いまの利用枠の画面から 5 時間を外し、週次と Fable 週次の 2 列。中身は 1.2 倍、数字 36 pt 相当で % なし。カードの面は描かず区切り線）。リングを左に置いて上下 2 段にする案 B は選ばれなかった
- **入れたこと**（いまの画面を変えないことを確かめた）
  - `monitor_screen._Layout.k`: 配置を 3.5 インチの寸法で書き、描くときに座標と字の大きさを k 倍する（`_Shapes` は k が 1 でないとき拡大して描く倍率を下げる）。`render` に `layout` を渡せる。k が 1 のまま、サーバーの状態・この Mac の状態の 66 通り（設定 2 種・ロゴの有無・大きな文言の有無・正常/異常/ジョブ/取得の失敗・横置き/縦置き）が書き換えの前と 1 ピクセルも違わない
  - `gauge.Layout.columns`（既定 3）と `gauge.render` の `layout`。利用枠の画面 26 通り（3.5・5.2 インチ、アイコンの有無、取得の失敗、Gemini の枠、横棒の画面）が HEAD のコードと 1 ピクセルも違わない
  - **エラーの見出し**（`large_alerts`）: 名前だけを消していた（§4-18）のを、ロゴ・名前・右上の時刻を出さず、帯を左右の余白の内側いっぱいに広げる形にした。テスト `test_alert_hides_the_logo_and_the_time_and_uses_the_whole_row` を足し、行が広がって 1 行に収まるようになった文言に合わせて 2 件を直した（193 件すべて通過）。取得に失敗したときの「…時点」も出なくなることは、ユーザーに伝えた
- **ユーザーが見本を了承し、「まだ ultra の 5 時間制限が解除されていないので、現状の 3.5 インチモニターのエラー時にヘッダーいっぱいで表示する修正だけ入れて」と指示した**（同日）
  - 入れたこと: この Mac の状態の画面で `large_alerts` を常に使う（`__main__._local_config`。テスト `test_local_warnings_use_the_whole_header_row`）。サーバーの状態の画面は `monitor.toml` で `large_alerts = true` にしてあるので、上の変更が常駐を起動し直すと効く。2 台の常駐を起動し直した。README の `local-warning.png` を同じ時刻（10-15 18:06）で描き直した（変わったのは見出しだけ）
  - **5.2 インチと 3.5 インチの画面の入れ替えは、ユーザーが 5 時間の制限が外れるまで見送った**（§5 の 12）
- **エラーの文言の上下の隙間をそろえた**（同日 21 時台。ユーザーが実機の写真で「ヘッダーのエラーはテキスト上下の隙間があっていない。テキスト下の padding が大きすぎる」と指摘）
  - 原因 1: 区切りの位置（「: 」「　ほか」「（」）の無い文言（写真では「ユーザー登録 本文に「id="edit-name"」が無い」）は、字数で折り返す最後の手段に進み、17 ピクセルで 1 行に収まると、2 行目が空のまま 2 行分の帯（2〜54）になっていた。区切りが無ければ、折り返す前に 21〜17 ピクセルで 1 行に収まる最大の大きさを使うようにした（この文言は 18 ピクセルの 1 行）
  - 原因 2: 基準線を決め打ち（1 行 31、2 行 25・47）にしていたので、24 ピクセルより小さい字は帯の下へ寄った。字の実寸（1 行目の上端・最後の行の下端）から、帯の上下の隙間が等しくなる基準線を計算するようにした（`monitor_screen._centered_baselines`。帯の無いオレンジの文言も同じ範囲の中央）
  - 測った上下の隙間: 写真の文言 8・27 → 10・10 ピクセル、異常 2 件 5・4 → 4・5、ジョブの障害 5・3 → 4・4。README の画像は 1 ピクセルも変わらない。テスト `test_text_without_separators_stays_on_one_line_when_it_fits`・`test_big_text_has_equal_gaps_above_and_below` を足した
- **入れ替えの作業**（§5 の 12）
  - 5.2 インチの配置（見本では、左右の列の区画を 20 右へ寄せ、帯を中央の幅 248 にした）を `monitor_screen` に置き、`monitor` の常駐が 1280×720 のディスプレイではその配置で描くようにする
  - `run` に週次だけを出す設定を足す（見本は `gauge.Layout(480, 320, columns=2, cards=False, number=36, percent_sign=False, content=1.2)` に、週次と Fable 週次の 2 つを渡した）
  - 2 台の常駐を登録し直す（5.2 インチ: `--monitor --device 5.2`、3.5 インチ `0x00120000`: 週次）

### 4-24. 5.2 インチを「5時間」と「週次」の 2 つにし、経過の目印つきの横棒の画面にした（2026-11-03）

- **ユーザーの指示**: 「5 インチモニターで 5 時間・週次の表示だけにしたい。fable はそもそも使っていないので。まずは画像作ってみて」。いまの形を 2 列にしただけの見本では、リングは大きくならない（リングの大きさは画面の高さで決まり、外径 310 px のまま。縦は下の余白 27 px まで使っている）と伝えた。続けて「apple のデザインパターンを参考に画面作っているけど、5 時間、週次の 2 項目でもっといい見せ方はない？」
- **調べた Apple の指針**（HIG の本文は JavaScript で描かれるので、`https://developer.apple.com/tutorials/data/design/human-interface-guidelines/<ページ>.json` を取得して読んだ）
  - Widgets「StandBy and CarPlay」: iPhone の StandBy は小さいウィジェット 2 つを左右に並べて拡大し、「離れた所から読めるよう、文字を大きくして並べ替える」
  - Widgets「Best practices」: "Avoid expanding a smaller widget's content to simply fill a larger area."・"In larger widgets, you can display more data — or more detailed visualizations of the data"
  - Gauges「Anatomy」: 円形か直線の道筋に値を対応させ、容量の形は値の位置まで塗る
  - Activity rings「Best practices」: "Don't replicate or modify Activity rings for other purposes. Never use Activity rings to display other types of data." → 同心円の 2 重リングの案は作らなかった
- **見本**: 案 1（StandBy 型。リングを外径 410 px にし、数字と「あと…」をリングの中へ）・案 2（上下 2 段の太い横棒と、枠の時間の経過の白い目印）を描き、いまの 3 列・2 列と合わせて 4 つを、実機の 5.2 インチで 10 秒ずつ順に見せた（利用枠の常駐を `launchctl bootout` で止め、終わったら同じ plist で登録し直す使い捨てのスクリプト）。案 2 を推した理由（新しい情報＝使う速さを足せる、同じ物差しで比べられる＝Cleveland & McGill "Graphical Perception" 1984、横長を使い切る）と、弱い点（3.5 インチのリングの画面とそろわない、目印の意味を覚える必要がある）を伝えた
- **ユーザーが決めたこと**: 案 2。大きい数字の右に % を小さく（数字 140 px に対して 50 px。70 px の見本を見て「もう少し小さく」）。下の行は、リセットを左寄せ、「あと…」を右寄せ。「時間の経過 N%」は名前の右に「経過 N%」として出す（3 択から推奨を選んだ）
- **入れたこと**: `claude_usage_display/pace.py`（`--theme pace`）。寸法は 1280×720 のピクセルで持ち、ほかの大きさでは高さの比で縮める。見出し（取得の失敗・5 時間の枠が無いときの注意を含む）はゲージ型の画面の部品をそのまま使う。経過の割合は、リセットの時刻から枠の長さ（5 時間・7 日。API の `five_hour`・`seven_day` の名前どおり）を引いて枠の始まりを求めて出す（`pace.elapsed`）。値もリセットの時刻も無い段は、灰色の地と「--」だけで、目印を出さない。テストは `tests/test_pace.py`。README に説明と見本の画像（`docs/images/pace-1280x720.png`、アイコンなし）を足した
- 5.2 インチの常駐を `scripts/install-launch-agent.sh --device 5.2 --brightness 40 --icons "$HOME/Library/Application Support/claude-usage-display/icons" --theme pace` で登録し直した。続けて、下の残り時間の字を W3 から W6 にし、リセットと大きさ・太さをそろえた（ユーザーの指摘「フォントサイズ違うなら揃えて」。どちらも 36 px だったが、細い W3 が小さく見えた）

### 4-25. 5.2 インチにサーバーの状態、3.5 インチに利用枠を出すよう入れ替えた（2026-11-03）

- **経緯**: ユーザーが「（サービス名）・claude・mac mini の 3 つを表示させてるけど一番大切なのは（サービス名）のモニターだよね？」と聞いた（サービス名はここに書かない）。止まったときに困る人（サービスの利用者と会社か、自分の作業だけか）と、ほかに気づく手段（監視の通知・Claude Code の表示・使っていて分かる）で比べ、サーバーの状態が最も大切と答えた。その画面がいちばん小さい 3.5 インチにあるので、Ultra の 5 時間の制限が外れるのを待たずに入れ替えるかを聞き、ユーザーが「いま入れ替える」を選んだ（見本は、5.2 インチのサーバーの状態の案 1 と、`pace` を 3.5 インチの大きさにしたもの）
- **入れたこと**: `monitor_screen.LANDSCAPE_LARGE`（§4-23 の案 1 と同じ値）と `monitor_screen.layout_for`。`monitor` の常駐は、開いたディスプレイが 1280×720 ならこの配置で描く。`monitor --preview --device 5.2` もこの大きさで描く。`monitor --device 5.2 --portrait` は引数の解析で止める（縦置きの配置は 3.5 インチだけ）。テストは `test_large_layout_is_the_landscape_scaled_to_the_52_inch_display`・`test_draws_the_large_layout_on_the_52_inch_display`・`test_portrait_is_only_for_the_35_inch_display`。README に見本（`docs/images/monitor-1280x720.png`、架空の設定）を足した
- **登録**: 5.2 インチは `scripts/install-launch-agent.sh --monitor --device 5.2 --brightness 40`（明るさは、それまでの 5.2 インチと同じ）。3.5 インチの 1 台目は `scripts/install-launch-agent.sh --device 3.5 --location 0x00120000 --brightness 25 --icons "$HOME/Library/Application Support/claude-usage-display/icons" --theme pace`（明るさは、それまでのこの 3.5 インチと同じ）。2 台目（この Mac の状態）は変えていない
- **リングを大きくした**（同日、ユーザーの指示「5 インチのサークルもう少し大きくできる？」）。リングの大きさの上限は縦で決まる（上の段は異常の 2 行の帯の下端 54 の下、下の段は画面の下端 320 の手前）。半径 56（外径 252 px）と 60（270 px）の見本を描き、ユーザーが 60（推奨）を選んだ。数字は 38→44（86→99 px）、リングの太さ 11→12。上下の段を 44・182 → 48・183、横の区切り線を 182 → 184.5 に動かし、リングと文字のまとまりを左右の区画の中央に置き直した。上の段のリングの上端は 57（2 行の帯との間は 5.2 インチで約 7 px）、下の段の下端は 312（下の余白 18 px）。入れた配置が見本と 1 ピクセルも違わないことを確かめた
- **3.5 インチ 2 台の明るさを 25% → 35% にした**（同日 00:39、ユーザーの指示「2 台とも 40% にしてみて」→ 実機を見て「2 台とも 5% 下げて」）。パネルに送る値は 191 → 165（`turing.brightness_level`、255 − 35 × 255 ÷ 100 = 165.75 の切り捨て）。5.2 インチは 40% のまま
- **利用枠の画面（`pace`）の数字を小さくし、下の行を大きくした**（同日、ユーザーの指示「使用量の数値をもう少し小さくして、その分リセットとあとを大きくして」）。5.2 インチの寸法で、数字 140→110・% 50→40・下の行（リセットと残り時間）36→46。下の行の基準線は 262→270 に下げ、経過の目印との間をそのままにした。3.5 インチでは、数字 62→49 px、下の行 16→20 px
- **経過の目印と「経過 N%」を外した**（同日、ユーザーの指示「時間経過の表記と縦棒は不要」）。経過の割合の計算（`pace.elapsed`）と定数・テストも消した。画面の名前（`--theme pace`）は、登録を変えずに使えるよう残し、由来を `pace.py` の docstring に書いた
- **見出しの右の時刻を、となりのこの Mac の状態の画面にそろえた**（同日、ユーザーの指示「ヘッダー右の更新時刻が claude と macmini でフォントサイズ違くない？ macmini に合わせて」）。`pace` はゲージ型の画面の見出しを使うので、3.5 インチでは 13 px（`gauge.FOOTNOTE`）、この Mac の状態の画面は 16 px（`monitor_screen.LANDSCAPE.stamp_size`）だった。`pace.STAMP = 16` にした（5.2 インチでは、それまでと同じ 36 px）。名前（15 px）・アイコン（20 px）・基準線（25）は、もともと同じだった

### 4-26. 5.2 インチのサーバーの状態の画面に、5xx と PHP エラーの件数を足し、配置を作り直した（2026-11-03）

- **ユーザーの問い**: 「3.5 インチと同じ内容を 5 インチに表示しているのでもっと項目表示させることができる。4 項目以外に追加すべき監視項目はある？」
- **調べたこと**（サービス側の資料は読むだけ。具体の値は public の文書に書かない）
  - 4 つの値のほかに、サービス側で警報を設定している件数のメトリクス（5xx・PHP のエラーなど）があった
  - 画面の読み取り用の鍵の権限は `cloudwatch:GetMetricStatistics` なので、件数は IAM を変えずに読める（直近 24 時間の実際の値で確かめた）。CPU の余力（バースト容量）と応答時間は、いまの鍵と状態ファイルからは読めない
- **決めたこと**（ユーザーが見本を見て決めた）
  - 提案した 6 つを入れた見本から、ほかの件数のまとまりは不要
  - CPU の余力（バースト容量）は不要と答えた: 減るのは CPU の高い状態が続いたときだけで（AWS の文書「CPU utilization sustainable and burstable zones」）、それは CPU のリングが先に示す
  - 応答時間は不要と答えた: 遅すぎれば外形監視が障害と判定し、画面全体が赤になる。数字を出しても、上限の手前の遅れが見えるだけ
  - 5xx と PHP エラーは入れた方がよいと答えた: サーバー全体の値は足りていて 4 つのリングには出ず、5xx でしか気付けない障害があったため。警報の条件を満たす回数は少なく、赤が出すぎない
  - **5xx・PHP エラーが警報の条件を満たしたら画面全体を赤にする**（ユーザーの指示）
- **入れたこと**
  - `server_monitor`: 設定の `[[counters]]`（2 つまで。`CounterSpec`）。5 分ごとの合計を直近 24 時間分読み（288 点）、1 時間ごとの合計・その時間に 5 分間の合計が `alert_at` 以上になったか・いちばん新しい 5 分間（10 分より古ければ 0）を `CounterValue` にする（`counter_value`）。いちばん新しい 5 分間が `alert_at` 以上なら異常（「5xx エラー 11 件（5 分間）」。サイトの障害の次）
  - `monitor_screen.LANDSCAPE_LARGE`: 見出しは同じ。その下を「サーバー」（4 つのリングを横 1 列）と「サイト」（件数の 2 行。左に名前・中ほどに 1 時間ごとの棒グラフ・右に 24 時間の件数）に分け、灰色の小見出しを付けた。Apple の HIG の Layout（関係する項目をまとめる・重要なものを上と左に）と Lists and tables（グループ化した一覧）を手本にした（HIG の本文は `https://developer.apple.com/tutorials/data/design/human-interface-guidelines/<ページ>.json` で読んだ）。異常の文言が 2 行の帯になると「サーバー」の小見出しに重なるので、そのときは描かない。3.5 インチの配置は変えていない（件数の異常で赤になり、帯に文言が出る）。3.5 インチの 66 通りが HEAD と 1 ピクセルも違わないことを確かめた
  - `monitor.example.toml` に 2 つの例（架空の名前空間）を足した。この Mac の `monitor.toml` に、サービスの 2 つのメトリクス（アラームと同じ件数）を足した
  - テスト: `CounterTest`（3 件）・設定の件数の読み込み・取得の呼び出し方・画面（リングの列、棒と件数の赤、件数の異常で赤、2 行の帯の下の小見出し）
- **「サイト」の小見出しを消し、リングを大きくした**（同日、ユーザーの指示「サイトの文字は不要。直近 24 時間を左寄せに。それがなくなった分はサークルを大きくして」）。「直近 24 時間（1 時間ごと）」を左端（名前と同じ）にそろえ、縦の間を詰めて、リングを外径 172→200 px・太さ 20→22 px・数字 61→70 px にした（区切り線 418→430、件数の行 476〜700 → 478〜694）。2 行の異常の帯の下端（121.5 px）とリングの上端（140 px）は重ならない
- **罫線の上下の隙間をそろえて広げ、画面の下の余白を減らした**（同日、ユーザーの指示「サークルのブロックと下のブロックの間の罫線前後は隙間を。下のブロックの画面下の padding はもっと減らして OK」）。罫線 430→445、「直近 24 時間」の基準線 466→498、件数の行の上端 478→504。画素で測って、罫線の上の隙間 33 px・下の隙間 32 px（前は約 15 px ずつ）、画面の下の余白 32 px（前は約 58 px）
- **上下のまとまりの間の罫線を消し、その分リングを大きくした**（同日、ユーザーの指示）。リングを外径 200→228 px・太さ 22→25 px・数字 70→81 px にし、名前・しきい値の基準線を 380・410 → 408・438 に下げた。「サーバー」の小見出しとリングの間は 16 px（前は 17 px）、しきい値の字と「直近 24 時間」の字の間は 39 px、画面の下の余白は 32 px のまま（画素で測った）。「100」（幅 152 px）はリングの内側（178 px）に収まる
- **「サーバー」の小見出しを消し、その分リングを大きくした**（同日、ユーザーの指示）。リングの上端を 140→128 px（異常の 2 行の帯の下端 121.5 px の下）に上げ、外径 228→240 px・太さ 25→26 px・数字 81→86 px にした。名前・しきい値・下のまとまりの位置は変えていない。帯にかかる小見出しを描かない仕組みは残し、テストは帯にかかる位置に小見出しを置いた配置で確かめる形にした
- **3.5 インチの 2 台の罫線も消した**（同日、ユーザーの指示「3.5 モニターの罫線は消してその分項目を大きくして」）
  - この Mac の状態の画面（`monitor_screen.LANDSCAPE`。3.5 インチのサーバーの状態の画面と共通）: 縦横の罫線を消し、名前を 22→24 px・数字を 38→40 px にした。リングは横幅で大きさが決まる（左の列のしきい値の右端 238 と右の列のリングの左端 256 の間が 18）ので変えていない。テストの境目は、罫線の位置（240）から「右の列のリングの左端から 12 手前」に替えた。README の横置きの 5 枚を描き直した（見出しは変わらない）
  - Claude の画面（`pace`）: 2 段の間の罫線を消し、段の間と下の余白を詰めて、名前 52→56・数字 110→120・% 40→44・棒の太さ 46→56・下の行 46→50 にした（5.2 インチの寸法）。この画面は高さの比で縮めるので、横の狭い 3.5 インチでは週次の日時と残り時間がくっついた。そこで下の行は、2 段とも左右の間に 32（5.2 インチの寸法）を残して収まる大きさにそろえて縮める（下限 36）。3.5 インチでは 21〜22 px（週次の日付が長いとき 20 px）
- **続けて隙間を調整した**（同日、ユーザーの指示「claude: 5時間と週次を隙間を空けたい」「macmini: 隙間がまだある。隙間を調整してサークルを大きくしたい」）
  - Claude: 段の上端を 84・398 → 76・412、下の行の基準線を 290→284 にし、5時間の段と週次の段の間を 18→30 px（3.5 インチの画素で測った）に広げた。画面の下の余白は 11→8 px
  - Mac mini（横置き）: リングの左端を見出しの左端（20）にそろえ、リングと名前の間を 9→7、左の列の文字と右の列のリングの間を 18→12 に詰めて、リングを半径 52→56（外径 104→112 px）・太さ 11→12・数字 40→42 にした。下の段を 182→176 に上げた（上下の段のリングの間 20・下の余白 18 px）。5.2 インチの画面は変わらないことを確かめた
- **5.2 インチの 5xx エラーと PHP エラーの行の間の罫線を消した**（2026-11-04、ユーザーの指示「5 インチの 5xx エラー、PHP エラーの間の罫線不要」）。件数の行の区切り線を描く処理を外した（件数の行は 5.2 インチの配置だけが持つ）。テスト `test_no_line_between_the_counter_rows`
- **続けて行の間を詰め、その分リングを大きくした**（同日、ユーザーの指示）。件数の行の高さを 108→80（行の中身の間 56→28 px）、上端を 504→532 にし、リングを外径 240→268 px・太さ 26→29 px・数字 86→97 px に、名前・しきい値の基準線を 408・438 → 436・466 にした。リングの上端 128 px・しきい値と「直近 24 時間」の間 39 px・画面の下の余白 32 px は変えていない（画素で測った）。隣のリングとの間は 32 px、両端のリングと画面の端の間は 56 px

### 4-27. 利用枠の画面の「リセット」を、SF Symbols の記号にした（2026-11-04）

- **ユーザーの指示**: 「claude モニター: リセットの文字列じゃなくてリセットであることが分かるアイコンにしたい。どんなアイコンがあるか提案して」
- **SF Symbols の使用の条件**（調べたこと）: HIG の SF Symbols のページは、使用の条件を確かめるよう求め、アプリのアイコン・ロゴ・商標としての使用を禁じる。条件の本文は Xcode and Apple SDKs Agreement の 2.10「System-Provided Images」: "licensed to You solely for the purpose of developing Applications for Apple-branded products that run on the system for which the image was provided"（https://www.apple.com/legal/sla/docs/xcode.pdf を pdftotext で読んだ）。最初は自前で描いた図記号の 3 案を作ったが、ユーザーが「クローズで自分だけが使う。配布することもない」と伝えた。リポジトリは public なので、画像はリポジトリに入れず、Apple のロゴと同じくアイコンのフォルダに置く形にした
- **候補**: SF Symbols のアプリは入っていないが、macOS に内蔵の記号を Swift（`NSImage(systemSymbolName:)` を白一色の `SymbolConfiguration` で `NSBitmapImageRep` に描く）で PNG に書き出せた。10 個（`arrow.counterclockwise`・`arrow.clockwise`・`arrow.triangle.2.circlepath`・`arrow.circlepath`・`clock.arrow.circlepath`・`arrow.counterclockwise.circle`・`clock.arrow.trianglehead.counterclockwise.rotate.90`・`calendar.badge.clock`・`timer`・`hourglass`）の一覧と、5 つを画面に入れた見本を見せ、**ユーザーが 4 の `arrow.circlepath` を選んだ**
- **入れたこと**: `gauge.load_icons` が `reset.png` も読む。`pace` は、それがあれば「リセット」の文字の代わりに記号を時刻の左に出す（一辺は下の行の字の大きさと同じ、間は 0.3 倍。縦の中心は数字の字の高さの中ほど）。字の大きさを決める幅に記号の分も入れる。「リセット済み」は文字のまま。記号が無ければ、これまでどおり文字。テスト `test_reset_mark_replaces_the_word_when_the_icon_exists`（緑の四角の見本）
- **実機を見たユーザーが「アイコン見づらい。やっぱり 1 にして」と指示し、1 の `arrow.counterclockwise`（反時計回りの矢印）に替えた**（同日）
- 画像は `~/Library/Application Support/claude-usage-display/icons/reset.png`（白一色・背景透明）。**リポジトリには入れない**（CLAUDE.md）。書き出し直すときは、上の Swift の方法で `arrow.counterclockwise` を pointSize 160・semibold で描く
- **下の行（記号・日時・「あと…」）を少し小さくした**（同日、ユーザーの指示「バーの下のリセット関係のテキストサイズを今より少しだけ小さくしたい」）。`pace.LINE` の大きさを 50→45（5.2 インチの寸法）。3.5 インチでは 22→20 px で、週次の日時が長いとき（「11/11(水) 12:49」と「あと6日23時間」）も 20 px のまま縮めずに収まる（計算で確かめた）。5.2 インチでは 45 px。記号の一辺は字の大きさと同じ比なので一緒に小さくなる。いまの値で 22 px と 20 px を並べた見本を見せ、ユーザーが了承した

### 4-28. 利用枠の API から 5 時間の枠が消えた（2026-11-03 15:47 から）

> Max に戻る予定は取りやめ、上の段は Fable の週次にした（§4-35）。

- **観測**: 常駐のログで、2026-11-03 15:47:50 の取得から「利用枠の API の枠: weekly_all・is_active、weekly_scoped（Fable）」となり、`session` の項目そのものが `limits` から消えた（その直前の記録は同日 08:09 の「session、weekly_all・is_active、weekly_scoped（Fable）」）。同時に警告「5 時間の枠が利用枠の API の応答にありません（limits に session が無いか、使用率が空）」が出て、Claude の画面の見出しに「5時間の枠がなくなりました」が出た（§5 の 12 の「気づくための仕組み」が働いた）。2026-11-04 07:42 の時点でも戻っていない
- §5 の 12 で「そのときに確かめる」としていた、制限が外れた後の API の形は、**`session` の項目が `limits` から消える**だった（`is_active` だけが変わる形ではなかった）。公式の確かめ方（claude.ai の Settings > Usage に Current session が無いこと）は、こちらからは画面を見られないので、ユーザーに伝えた
- **ユーザーの決定**: 画面は「いまのまま」（5 時間の段は「--」のまま、見出しの注意も出し続ける。枠が戻れば値が出る）。週次だけにする案・Fable 週次を代わりに出す案は選ばれなかった
- **ユーザーの予定**（2026-11-04）: Ultra は解約し、来月から Max に戻る。5 時間の段はそのまま残す。Max に戻って `limits` に `session` が戻れば、常駐は次の取得（5 分以内）で 5 時間の値を出し、見出しの注意を消してログに「…戻りました」を残す（`_watch_session`。テスト `test_missing_session_is_shown_as_a_notice_and_logged_once`）。プログラムの変更も常駐の起動し直しも要らない
- **見出しの「5時間の枠がなくなりました」を出さないことにした**（2026-11-04、ユーザーの指示「ヘッダーの 5時間の枠がなくなりました は消して元に戻そう」）。`__main__.NO_SESSION` と `Runner.notice` を外し、見出しには取得の失敗だけを出す元の形に戻した。ログ（無くなったときの警告・戻ったときの「…戻りました」・枠の種類の記録）は残した（`Runner.session_missing`）。テストは `test_missing_session_is_logged_once_and_not_shown_in_the_header`・`test_missing_session_does_not_change_the_header` に書き直した。README の「困ったとき」の行も「5 時間のメーターが「--」のまま」に直した

### 4-29. 利用枠の画面の名前を、棒の真上に移した（2026-11-04）

- **ユーザーの指示**: 「claude モニター: 5時間・週次のテキストをバーの真上に移動してみて」
- **見本**: いまの値で、3.5 インチの画面を 3 つ並べて見せた（いま・案 A・案 B。名前と棒の間は 3.5 インチの画素で測った）。いまは名前の上端を数字の上端にそろえていて、棒との間は 35〜36 px。案 A は名前を数字と同じ基準線に載せ、棒との間は 12〜13 px（棒と下の行の間の 14〜15 px とほぼ同じ）。案 B はさらに寄せて 6 px。**ユーザーが案 A（推奨）を選んだ**
- **入れたこと**: `pace.NAME` の基準線を 70→122（5.2 インチの寸法。数字の `NUMBER` と同じ）。数字・棒・下の行は動かしていない。テスト `test_name_sits_right_above_the_bar`（数字と同じ基準線であることと、3.5 インチで名前と棒の間・棒と下の行の間の差が 3 px 以内であること）。`test_no_line_between_the_rows` の調べる範囲の下端は、名前と数字の上端の高いほうにした（名前を下げると、2 段目の数字の方が上になるため）。README の説明の行と画像も直した
- **実機での確かめ**: 5 時間の枠を取得できない間なので、ユーザーの指示「5時間に適当な値を入れたもので実際のモニターで確認したい」で、常駐を止め、5時間を仮の値（42%・2 時間 18 分後にリセット）、週次を API を 1 回呼んだ実際の値にした画面を、3.5 インチの 1 台目に 30 秒ごとに送った（使い捨ての台本。終わると常駐を登録し直す）。ユーザーが見て了承した

### 4-30. 利用枠の画面の上下を入れ替え、上を週次、下を 5 時間にした（2026-11-04）

> いまの並びは、上が Fable の週次、下が週次（§4-35）。

- **ユーザーの指示**: 「claude モニターを上が週次、下が 5時間にしたい」
- **入れたこと**: `pace.ORDER = (1, 0)`（上の段から順に、`snapshot.meters` の何番目を出すか）。`usage.parse_usage` が返す並び（5時間・週次・Fable週次）は変えていない（ゲージ型・横棒の画面と、常駐の 5 時間の枠の見張り（`Runner._watch_session`）が、この並びを使うため）。段の位置・大きさは変えていない
- テスト `test_weekly_is_on_top_and_session_below` を足し、段の番号に頼っていたテスト（棒の塗り・3.5 インチの下の行の隙間・リセットの記号）は `ORDER` から 5時間・週次の段を引く形に直した。README の説明の行と画像も直した
- **2026-11-06 に元の並びへ戻した**（ユーザーの指示「claude モニターを 5時間、週次に並び替えて」）。`pace.ORDER = (0, 1)` で、上が 5時間、下が週次。入れ替えは `ORDER` の値だけで済むので、定数は残した。テストは `test_session_is_on_top_and_weekly_below` に書き直した。README の説明の行と画像も直した

### 4-31. サーバーの状態の画面（5.2 インチ）の件数の行の、名前のそろえ方と棒グラフの両端（2026-11-04）

- **名前**: ユーザーの指示「5xx エラー・PHP エラーの表示がエラーの文字が上下で揃っていないのが気になる」。名前は左端から描いていて、5.2 インチの画素で「5xx」は 66 px、「PHP」は 76 px なので、「エラー」が 10 px ずれていた。見本を 3 案（A: 「エラー」の左端をそろえ、前は左寄せのまま／B: 名前全体を右寄せ／C: 「5XX」と大文字にして A と同じくそろえる。「5XX」は 79 px）描き、C をすすめたが、**ユーザーは案 A を選んだ**。名前を最後の空白で前後に分け、後ろの左端を、前の部分の幅のいちばん大きい行にそろえる（空白の無い名前は 1 つのまま）。「5xx」と「エラー」の間だけ 10 px 広い。テスト `test_counter_labels_align_the_last_word`
- **棒グラフの右端**: 続けてユーザーが「横棒の後ろの件数の前の空きが気になる」と指摘した。棒グラフは幅 560 px の固定（右端 890 px）で、1 桁の件数（数字の左端 1155 px）との間が約 265 px 空いていた。見本を 2 案（1: 4 桁「9999 件」が入る 1012 px で止める。ふだんは約 143 px 空く／2: 描くたびに 2 行の件数の幅の大きいほうに合わせて決め、数字との間をいつも 40 px にする。桁が増えると縮む）描き、**ユーザーが案 2（推奨）を選んだ**。1 桁のとき右端は 1115 px、値が無い（「--」）ときは 1132 px
- **棒グラフの左端**: 続けてユーザーが「エラーの右隙間と件数の左隙間が合ってない」と指摘した。左端は 330 px の固定で、字の形で測ると、「エラー」の右端（247 px）との間が 81 px、件数の数字との間が 41〜44 px だった。左端も名前の字の右端（行の間でいちばん右）から同じ間をあける形にし、間を 40 px と 60 px にした見本を描いて、**ユーザーが 40 px（推奨）を選んだ**。棒グラフは 287〜1115 px で、間は左 39 px・右 39〜42 px（「2」は「0」より字の左の余白が 3 px 広い）
- **入れたこと**: `_CounterRows.spark` を（左端・幅・高さ・下端）から（名前・件数の数字との間・高さ・下端）に替え（5.2 インチは `_px(40)`）、両端は `monitor_screen._spark_span` で求める。字の端は送り幅ではなく字の形（`getbbox`）で測る。名前の分け方は `_counter_labels`、件数の文言と右端は `_counter_numbers`。テスト `test_spark_keeps_the_same_gap_to_the_label_and_the_number`（2 行の両端がそろうこと、左の間と、件数の幅の大きい行の右の間が 40 px、1234 件で右端が縮むこと）
- 件数の行より上（リング・見出し）は 1 ピクセルも変わっていない（README の `monitor-1280x720.png` を作り直して前の画像と比べ、違いは件数の行と右上の時刻だけだった）。3.5 インチの画面には件数の行が無いので変わらない

### 4-32. サーバーの状態の画面（5.2 インチ）の、名前としきい値の間を空けた（2026-11-04）

- **ユーザーの指示**: 「（サーバーの状態の画面の）CPU、メモリなどの項目名と下のしきい値の間をもう少し隙間空けて」
- **測ったこと**（5.2 インチの画素、字の形）: リング 125〜398・名前 407〜438・しきい値 444〜468・「直近 24 時間」507〜528。名前としきい値の間は 5 px、リングと名前の間は 8 px、しきい値と「直近 24 時間」の間は 38 px
- **見本**: リングと名前は動かさず（リングとの間が狭いため）、しきい値だけを 6 px（案 A。間 11 px・下との間 32 px）と 10 px（案 B。15 px・28 px）下げた 2 案を見せ、**ユーザーが案 A（推奨）を選んだ**
- **入れたこと**: `monitor_screen.LANDSCAPE_LARGE.threshold` の基準線を `_px(466)`→`_px(472)`。しきい値は 450〜474 px。テスト `test_large_threshold_keeps_a_gap_below_the_label`（CPU の列で、名前としきい値の字の間が 10 px 以上）。README の `monitor-1280x720.png` を作り直し、見出しより下で変わったのはしきい値の行だけであることを確かめた。3.5 インチの画面（`LANDSCAPE`・`PORTRAIT`）は変えていない

### 4-33. サーバーの状態の画面（5.2 インチ）の「直近 24 時間（1 時間ごと）」を、件数の行に寄せた（2026-11-04）

- **ユーザーの指示**: 「（サーバーの状態の画面の）直近 24 時間（1 時間ごと）のテキストをもう少し下に移動して」
- **測ったこと**（5.2 インチの画素、字の形、左の名前の欄）: しきい値との間 33 px、「5xx エラー」との間 44 px で、下の件数の行の見出しなのに、しきい値の側に寄っていた
- **見本**: 8 px 下げる案 A（上 41 px・下 36 px）と 12 px 下げる案 B（上 45 px・下 32 px）を見せ、上より下を狭くして件数の行の見出しだと分かる案 B をすすめ、**ユーザーが案 B を選んだ**
- **入れたこと**: `LANDSCAPE_LARGE.headings` の基準線を `_px(526)`→`_px(538)`。テスト `test_large_caption_sits_closer_to_the_counter_rows`（下の間が上の間より狭く、24 px 以上）。README の `monitor-1280x720.png` を作り直し、見出しより下で変わったのは小見出しの範囲（507〜541 px）だけであることを確かめた

### 4-34. サーバーの状態の画面（5.2 インチ）の件数の行の棒を、すべて赤にした（2026-11-06）

- **ユーザーの指示**: 「（サーバーの状態の画面の）5xx エラー・PHP エラーのエラーの棒を赤にしたい」
- それまでは、警報の条件（5 分間の合計が `alert_at` 以上）を満たした時間の棒だけが赤（`RED` = (255, 66, 69)）で、ほかは白だった。全部を同じ赤にすると警報の時間とふだんの時間を色で見分けられなくなるとして、見本を 2 案（1: 全部を同じ赤／2: ふだんは暗い赤 (140, 36, 38)、警報の時間は明るい赤）描き、ユーザーはいったん案 2（推奨）を選んだ（commit `5eab9e7`）
- **実機を見たユーザーが「やっぱり全部同じ赤にしたい。1 件でもあれば調査すべきなので」と指示し、案 1 にした**。棒は、警報の条件を満たしたかに関わらず `RED`。暗い赤の定数（`COUNTER_BAR`）は消した。画面全体が赤のとき（異常）の棒は、これまでどおり白か薄い色
- PHP エラーは `alert_at` が 1 なので、1 件でもあればその時間は警報の条件を満たし、もともと赤で出ていた。色が変わったのは、実際には 5xx エラーの、5 分間に 5 件未満だった時間の棒
- **件数の数字は変えていない**（ふだんは白、警報の条件を満たした時間があるときだけ赤）。「1 件以上なら数字も赤」の見本を見せたが、ユーザーが「件数の数字は白のままでいい」と答えた
- テスト `test_counter_rows_show_the_total_and_red_bars_for_alarmed_hours` を書き直した（警報の時間とその前の時間の棒が、どちらも赤）。README の説明と `monitor-1280x720.png` も直した

### 4-35. 利用枠の画面の上段を Fable の週次にし、見出しを「Claude Code Ultra」にした（2026-11-11）

- **ユーザーの指示**: 「Ultra 継続することにしたので、上段は Fable にしようと思うんだけど Ultra も Fable は制限あるんだっけ？」、続けて「ヘッダーの文字を Claude Code Ultra にしよう」。§4-28 の「Ultra は解約して Max に戻る」予定は取りやめになった
- **調べたこと**: 公式の記事「What is the Ultra plan?」（https://support.claude.com/en/articles/17728952-what-is-the-ultra-plan 、2026-11-11 に読んだ）に "Ultra plans have a weekly usage limit that applies across all models, and a separate weekly limit for Fable." とある。利用枠の API（2026-11-11 17:50:52）は `weekly_all`（46%・`is_active` true・11/16 10:00 リセット）と `weekly_scoped`（Fable。0%・`is_active` false・同じ時刻）で、`session`（5 時間）は無かった
- **見本**: いまの値で、上段 5時間（「--」）のいまの画面と、上段 Fable週次（0%）・下段 週次（46%）を並べて見せ、**ユーザーが上段 Fable週次・下段 週次を選んだ**
- **入れたこと**: `pace.ORDER = (2, 1)`（`snapshot.meters` の 2 が Fable週次）。`snapshot` にその番号の枠が無ければ、`labels` の名前で「--」の段にする（それまでは番号の無い snapshot で落ちた）。見出しの名前は `pace.TITLE = "Claude Code Ultra"`（プランは API の応答から読まず、定数に書く）。`usage.parse_usage` の並びと、5 時間の枠の見張り（`Runner._watch_session`。無いことをログに残す）は変えていない。テストは `test_fable_is_on_top_and_weekly_below`・`test_title_is_claude_code_ultra` を足し、ほかを Fable の段で確かめる形に直した。README・CLAUDE.md・`--theme` の説明・README の画像も直した
- **同じ日に見つかったこと**（ユーザーに報告した）: 3 つの常駐のログ（`~/Library/Logs/claude-usage-display*.log`）が 11/8 01:32 ごろにゴミ箱へ移され、その後ゴミ箱を空にして消えていた（常駐は消えたファイルに書き続けていた。`lsof` で確かめた）。アイコンのフォルダ（`~/Library/Application Support/claude-usage-display/`。`claude.png`・`reset.png`・`apple.png`・サイトのロゴ）もフォルダごと消え、ゴミ箱にも無かった。Claude のセッションの記録でこれらに触れていたのは 2 件で、どちらも読んだだけだった。常駐は起動のときにアイコンを読むので画面は変わっていなかったが、起動し直すと、サーバーの状態の常駐はロゴが無いため「logo の画像がありません」で起動しない。**ユーザーが Time Machine で戻すことを選んだ**（最新の世代は 11/11 13:53。ここからはマウントされておらず読めなかった）。戻るまで、常駐は起動し直さない

### 4-36. ロゴの画像が無くても常駐を止めず、ロゴなしで描くようにした（2026-11-15）

- **きっかけ**: §4-35 のアイコンのフォルダの消失。誰が消したかは確定しなかった（11/7 以降に更新された Claude の各セッションの記録 `~/.claude/projects/*/*.jsonl` と、hook の記録 `~/.claude/hooks/logs/decisions.jsonl` を調べ、これらのパスを消した操作は無かった）。2026-11-15 に、また消えたときの対策を 3 案（コードを変えてロゴなしで描く／フォルダを別の場所に控える／いまのまま）とその両方から聞き、**ユーザーが「ロゴなしで描く」（推奨）を選んだ**
- **調べ直して分かったこと**: 画像が無いときに起動しないのは、サーバーの状態の常駐（`server_monitor._logo_path` の `ConfigError`）だけではなかった。この Mac の状態の常駐も、`--logo` の引数の検査（`__main__._logo_file` の `ArgumentTypeError`）で起動しなかった。利用枠の常駐は、無いアイコンを飛ばすだけで起動する（`gauge.load_icons`）。動いている間に消えても画面が変わらなかったのは、`monitor_screen._logo` が最初に読んだ画像を `lru_cache` に残していたため
- **入れたこと**
  - 設定の `logo` と `local --logo` は、画像が無くても読める（パスは絶対パスにして残す）。無いかどうかは `MonitorConfig.logo_missing()` で、描くたびに確かめる
  - `monitor_screen._logo` は、画像が無ければ None を返し、ロゴを指定していないときと同じに描く（名前は左端から）。読んだ画像のキャッシュは `_load_logo` に分けた。描くたびにファイルを確かめるので、動いている間に消えると次の描き直しでロゴが消え、戻すと次の描き直しで出る
  - `MonitorRunner._watch_logo`（`LocalRunner` も使う）が、起動のときと取得のたびに確かめ、無くなったときに警告「ロゴの画像がありません（ロゴなしで描きます）: …」、戻ったときに「ロゴの画像が戻りました: …」を 1 度ずつ残す
  - 利用枠の常駐は、`--icons` のフォルダが無いとき、起動のときに警告「アイコンのフォルダがありません（アイコンなしで描きます）: …」を残す（アイコンは起動のときにだけ読む。戻した後は起動し直す）
  - `monitor --preview`・`local --preview` は、画像が無いとき、ロゴなしで描いたことを標準エラーに出す
  - **自動起動の登録のときは、これまでどおり止める**（`scripts/install-launch-agent.sh`。「ロゴの画像がありません: …」で 1 を返し、登録しない）。パスの書き間違いで、ロゴの出ない常駐を登録しないため
- **テスト**: `test_missing_logo_draws_as_if_no_logo_was_set_and_comes_back_when_restored`（3 つの配置で、画像が無いときとロゴを指定しないときが 1 ピクセルも違わないこと、戻すと出ること）・`test_missing_logo_keeps_running_and_is_logged_once_until_restored`・`test_missing_icon_folder_is_logged_at_start`・`test_local_logo_may_be_missing_when_the_resident_starts`・`test_missing_logo_stops_before_registering`。`test_logo_is_relative_to_the_config_file_and_may_be_missing` は、画像が無いと `ConfigError` になることを確かめていたテストを書き直したもの。234 件すべて通過
- **実際の設定での確かめ**: `monitor.toml` の値で 5.2 インチの画面を描き、`logo` を存在しないパスに差し替えた画面は、`logo` を外した画面と 1 ピクセルも違わなかった。ロゴのある画面との差は、見出しの名前の範囲（47〜294 × 21〜66 px）だけだった。アイコンのフォルダには触れていない

### 4-37. 5.2 インチのサーバーの状態の画面を、リング 4 つの 2×2 にした（2026-11-21）

- **ユーザーの指示**: 「5.2 インチモニターを macmini モニターと同じく、サークルの 4 項目のみにしたい」。きっかけは、「いま 5.2 インチに表示している項目以外に表示できる監視項目を教えて」への回答（2026-11-17。メール送信・SMS・アプリ固有の件数・請求の見込み・Cloudflare の集計など。画面には足さなかった）
- **見本**: いまの画面と 2 案を、正常と異常（2 行の帯）で並べて見せた。案 1 は Mac mini の配置をそのまま 2.25 倍して中央に置く（左右に約 100 px の余白。異常の文言が 2 行になる）、案 2 は同じ並びを横幅いっぱいに広げ、リングを縦の上限（半径 60＝外径 270 px。上の段の上端は異常の 2 行の帯の下端 54 の下、下の段の下端は画面の下端 320 の手前）まで大きくし、名前・数字・しきい値も大きくする。**ユーザーが案 2 を選んだ**（推奨）
- **名前の下の行**: ユーザーが「小さい文字はしきい値ではなく macmini と同じように 100/200GB のようにしたい」と指示した。Mac mini の画面（`local_monitor.build`）は「1.8/3.7 GB」のように使用量/容量を出す。サーバーの CloudWatch（`CWAgent`）は割合しか送っておらず、容量・使用量のメトリクスは 0 点だった（`mem_total`・`mem_used`・`swap_used`・`disk_total`・`disk_used` などを 11/21 に表示用の鍵で読んで確かめた）。続けて「下にしきい値をいれてみて」「しきい値のフォントサイズは少し小さくして」と指示があり、使用量の下に一段小さいしきい値を出した（5.2 インチで使用量 38 px・しきい値 32 px と 29 px の 2 案から、**ユーザーが 32 px を選んだ**）
- **容量の出どころ**: ユーザーが「monitor.toml に書く」（推奨）を選んだ。`MetricSpec.capacity_gb`（容量 GB。使用量は割合 × 容量。10 GB 未満は小数 1 桁、以上は整数）と `note`（決まった文言。CPU は「2 vCPU」）。この Mac の `monitor.toml` には、メモリ・ディスク・スワップの容量と CPU のコア数を書いた（値と出典はサービス側の非公開の資料の 2026-11-17 の実測。具体の値はここに書かない。メモリ `server-monitor-private-sources.md`）。**サーバーのプランやディスクを変えたら、`monitor.toml` を書き直す**（書き直さないと GB の値だけがずれる。割合とリングの色は正しいまま）。本番には手を入れていない
- **件数（5xx・PHP エラー）**: 画面から外した。ユーザーが「赤にする」（推奨）を選んだので、`[[counters]]` は読み続け、5 分間の合計が `alert_at` 以上なら画面全体を赤にする（帯に「5xx エラー 11 件（5 分間）」）。理由は、4 つのリングには出ず、5xx でしか気付けない障害があったため（§4-26）
- **入れたこと**: `monitor_screen.LANDSCAPE_LARGE` を 2×2 に作り直した（リング 60・太さ 13・名前 28・数字 46・使用量 17・しきい値 `threshold_after=14`、5.2 インチで 38 px と 32 px）。それまでの配置は `LANDSCAPE_LARGE_COUNTERS` に残した（`layout_for` は使わない）。`_Layout.threshold_after` が 0 より大きく、項目に `amount_lines` があれば、使用量とその下のしきい値を出す。量の無い項目は、しきい値を使用量の位置と大きさで 1 行出す。3.5 インチの 2 つの配置は変えていない（変更前後のコードで、見本の 3 通り×横置き・縦置きが 1 ピクセルも違わないことを確かめた）
- **テスト**: `test_large_layout_is_two_by_two_like_the_mac_mini`・`test_large_layout_shows_the_amount_and_a_smaller_threshold_below_the_name`・`test_amount_lines_come_from_note_and_capacity`。件数の行のテストは `LANDSCAPE_LARGE_COUNTERS` で確かめる形にし、件数の異常で赤になるテストに 2×2 を足した。237 件すべて通過
- **README の画像**: `monitor-1280x720.png` を作り直した。同時に、3.5 インチの `monitor-normal.png`・`monitor-alert.png`・`monitor-jobs.png`・`monitor-portrait.png` も作り直した（11/3 の Mac mini の配置変更の後、描き直されておらず、いまの描画と違っていた。コードは変えていない）

### 4-38. 利用枠の画面のオレンジを、70% 以上から 80% 以上にした（2026-12-05）

- **ユーザーの指示**: 「claudeのモニターでバーが黄色、赤になるタイミングは？」への回答（70% 以上でオレンジ、90% 以上で赤）を受けて、「オレンジ80%以上にしよう」
- **入れたこと**: `render.WARNING_AT = 80`（`CRITICAL_AT = 90` は変えていない）。3 つの利用枠の画面（`pace`・ゲージ型・`classic`）が同じ定数を使う。サーバーの状態の画面とこの Mac の状態の画面は、別のしきい値なので変わらない
- **見本の値**: `preview --demo` の週次を 74% から 84% にした（74% のままだと青になり、README の画像とテストでオレンジの段が確かめられないため）。README の利用枠の画像 5 枚を作り直した

### 4-39. ディスクの使用率は、自動で空く分を「使用中」に数えないままにする（2026-12-24）

- **ユーザーの決定: 自動で消えて空く分は使用中に数えない。**全体 100・自動で空く分 40・本当に使っている分 50 なら、画面は 90 ではなく 50 と出す。90 と出すと、足りているのに「ディスクを足すか、ファイルを消すか」が要るように見えるため
- 経緯: 同じ日に一度、ユーザーの指摘を取り違えて `volumeAvailableCapacity`（自動で空く分も使用中に数える）へ変えて動かし（2585b14。画面は 66.8% → 71.3%）、すぐに `volumeAvailableCapacityForImportantUsage` へ戻した
- **弱点: macOS の「自動で空く分」の値は、すぐには計算し直されない。**2026-12-23 の朝に Time Machine のローカルスナップショット 4 個を消して実際の空きが 80 GB 増えた後も、スナップショットの分（`com.apple.TMCacheDelete`）は 52.7 GB のままで、21:09 に 8.9 GB へ更新された（`log show` の `deleted` の記録）。その間の画面の 55〜58% は低すぎる値で、更新後の 66.6% が正しい側の値だった
- 更新を起こす公開の方法は見つからなかった（非公開の `CacheDeleteCopyPurgeableSpaceWithInfo` に `SLOW` を渡しても、控えの値が返る）。スナップショットを手で消した後の値は、しばらく信用しない

### 4-40. 常駐を見直し、誤った赤・短い注意・離席中の点灯を無くした（2026-12-24）

ユーザーの依頼「作業を全体的に見直して、効率化・改善できる点を調査して」で、3 つの常駐の 2026-11-11 18:00〜12-24 のログ（43 日）と、コード・依存・文書を調べた。画面の挙動はユーザーが選んだ（どれも推奨）。

- **サーバーの状態の画面の赤 103 回のうち 72 回は「値が届いていません」で、サーバーの異常ではなかった。**CloudWatch の CPU の値は直近 14 日で 20,160 点中 20,157 点そろっていた。赤になっていた 60 のまとまりのうち、42 はこの Mac の通信の切れ、18 は通信が正常で CloudWatch に値が載るまでの遅れ（1〜2.3 分で戻った）と重なる。値はふだんから 2 分ほど遅れて載るので、2〜3 分の切れでも 5 分を超えていた。離席中に赤で点灯した 18 回のうち 13 回がこれ
  - 取得に失敗している間は、最後に取れた時点で判定する（`MonitorRunner.fetch`）。見出しはオレンジで失敗の理由。切れる前から赤だったものは赤のまま
  - 値を待つ長さを 5 分→10 分にした（`METRIC_STALE`。`period` が長いときは 2 周期→3 周期）。読む範囲（`METRIC_WINDOW`）は 10 分→15 分。サイトが落ちたときは外形監視の判定で赤になるので遅れない。監視エージェントだけが止まったときに気付くのは 5 分遅くなる
- **「メモリ逼迫」の注意は 1 日平均 22.6 回出て、883 回のうち 509 回は 1 分以内に消えていた。**段階 2 では、スワップの読み書きが 1 MiB/秒以上の状態が 5 分続いたときだけ出す（`SWAP_SUSTAINED`・`busy_since`）。同じ記録に当てはめると 1 日平均 2.9 回。段階 4 はすぐに出す
- **バックアップ先のロック**: 時刻を読めないとき、`diskutil apfs list -plist` に Roles が Backup で Locked のボリュームがあれば「バックアップ先がロックされています」と出す。ロックされた実物では確かめていない（ディスクを外す操作が要るため）。項目の名前と、ロックされていないときの値は実物で確かめた
- **バックアップ先が 2 台のうち 1 台だけ使えないとき**も注意を出す（同じ日に「片方でも注意を出す」をユーザーが選んだ）。それまでは、もう片方の時刻が緑で出続けて気付けなかった。`tmutil destinationinfo -X` で、直接つなぐ（Kind が Local）のに MountPoint が無いバックアップ先を探し、「backup2 がロックされています」「backup2 がつながっていません」と名前つきで出す（`parse_destinations`・`Sample.backup_missing`）。使えない先がある間は毎分確かめるので、つなぎ直せば 1 分ほどで消える
- **起動するコマンドは 1 日約 6 万回だった**（5 秒ごとの `ioreg` が 3 つの常駐で約 5.2 万、ほかに `security`・`tmutil`・`diskutil`）。CPU は 1 コアの 1% 未満だが、Mac が重いと `ioreg` が 5 秒で終わらず、離席中に 37 回点灯していた。`security` も終わらず「Keychain に鍵がありません」が 3 回出ていた
  - 無操作の時間は IOKit で直接読む（`presence.idle_seconds`。1 回 41 マイクロ秒。`ioreg` の値と一致）。WindowServer に問い合わせないことは同じ
  - AWS の鍵は最初に 1 度だけ読み、AWS に断られたら読み直す。最後のバックアップの時刻は 5 分ごとと、バックアップが終わったときに読む
- **利用枠の「通信できません」277 回のうち 227 回は、同じころにサーバーの画面の取得は切れていなかった。**boto3 は中で取り直し、利用枠の取得は 1 度の失敗で見出しに出していた。1 度だけ 5 秒後に取り直し、理由（例外の種類と文言）をログに残す（`Runner.retried`・`UsageError.transient`）
  - 原因は確定しなかった。いまの経路は、ルーターと 1.1.1.1 への ping が 20 回とも欠落なし、`api.anthropic.com` への接続が 8 回とも成功。12-23・12-24 に切れた時刻の `configd` とカーネルの記録に、リンクの切れは無い。Mac が重くて `ioreg` が終わらなかった時刻との重なりは 339 件中 1 件
- **不具合 2 件**（どちらも再現してから直した）: 応答が途中で切れると `http.client.IncompleteRead` を捕まえられず常駐が落ちる。サーバーとこの Mac の画面で、初期化に失敗したディスプレイを閉じない（接続の処理を `_Resident._connect` の 1 つにまとめた）
- **Pillow 12.3.0 → 13.0.0**: OSV に登録された既知の脆弱性（GHSA で 40 件あまり。1 件を除き 13.0.0 で修正済み）。このプログラムは外から来た画像を開かない。見本 13 枚のうち 8 枚は同じで、5 枚は文字か線の縁の色だけが変わる（README の画像は作り直していない）
- **Pillow 13.0.0 → 13.1.0**（2027-01-03）: 重大 1 件・高 6 件を含む修正（公式の変更点の一覧）。このプログラムは外から来た画像を開かないので、どれも当たらない。3 台の画面を新旧で 417 枚描いて比べ、違いは 35 枚、色の差は最大 2/255・1 枚に 12 か所以内で、見て分かる差は無い。全テストも通った
- 通信が切れたときの動きは、確認用のプロセスだけに、つながらない中継先を指定して確かめた: 値が 40 分前のままでも赤にならず、見出しの理由が「通信できません」になる。利用枠の取得も「取り直す」の扱いになり、理由は `ConnectionRefusedError` と残る
- **調べて、変えなかったこと**: 描画（39〜66 ミリ秒）と RGB565 への変換（24 ミリ秒）は十分に速い。`diskutil apfs listSnapshots` はバックアップ先のディスクを読まない（前後の読み取り回数の差が 0）。3 つの常駐を 1 つにまとめるとメモリは減る（合計約 140 MB）が、1 つの失敗で全部の画面が止まる。公式のステータスラインの `rate_limits` には、いまも Fable の週次が無い
- 公開文書にあったサービスの名前と構成の記述を一般化した（元の文は非公開の控えにある）

### 4-41. 送信・点灯・取り直しを速くし、通信の失敗の理由を宛先ごとに残した（2026-12-25）

ユーザーの依頼「生成の速度・仕組みの改善などの点で、あらゆる角度から調査と修正を繰り返して」（期限 2027-01-03）で調べ、直した。

- **3.5 インチは、変わった区画だけを送る**（`turing.changed_regions`・`TuringRevA.show`）。全画面の転送は約 1.87 秒で、速さはディスプレイの側で決まる（§4-8）。1 分ごとに変わるのは時刻や数字だけなのに、毎回全画面を送っていた。2026-12-25 に実機（USB の位置 `0x01120000`）で測った時間:

  | 変わったところ | 送る区画 | 時間 |
  |---|---|---|
  | 全画面（最初・点けた後・約 1 時間に 1 回） | 1 | 1,948 ミリ秒 |
  | 時刻だけ | 1 | 27 ミリ秒 |
  | 時刻・CPU | 6 | 159 ミリ秒 |
  | 時刻・CPU・メモリ | 16 | 366 ミリ秒 |
  | 4 つの値すべて | 25 | 692 ミリ秒 |

  - 区画は 32×16 画素で調べ、隣どうしをまとめる。幅を 32 画素（64 バイト）の倍数にするので、「画素は 64 バイトの倍数で区切る」規則は守られる。違いが画面の 6 割を超えたら全画面を送る
  - 接続したとき・点けた後・送信に失敗した後は、何が出ているか分からないので全画面を送る。区画だけの更新が 60 回続いたときも、念のため全画面を送る
  - 5.2 インチは PNG を 1 枚送る方式で、もともと約 0.1 秒なので変えていない
- **操作が戻ってから点くまでを、最長 5 秒から 1 秒にした**（`presence.POLL_SECONDS`）。5 秒にしていたのは確かめるたびに `ioreg` を起動していたためで、直接読む形（§4-40。1 回 41 マイクロ秒）では間隔を空ける理由が無い
- **「通信できません」の理由が、IPv6 のエラーに隠れていた。**12-25 の 6 回はどれも「No route to host」で、5 秒後の取り直しで戻った。`api.anthropic.com` は IPv4 と IPv6 の宛先を持ち、この Mac には IPv6 の経路が無い（IPv6 へは必ず 0.1 ミリ秒で「No route to host」、IPv4 へは 8 ミリ秒でつながる）。`socket.create_connection` は最後に試した宛先の理由だけを返すので、先に失敗した IPv4 の理由が残らなかった。宛先ごとの理由を並べて残す（`usage._connect`）
- **取り直しても通信できない間は、30 秒ごとに試す**（`TRANSIENT_INTERVAL`。それまでは 2 分）。12-24・12-25 の 2 回は、どちらも見出しに 4 分 16 秒「通信できません」が出ていた。429 の待ち方は変えていない
- **利用枠の API の応答の形が変わっても常駐を落とさない**（`fetch_snapshot`）。`scope` が文字列になるなどの形で例外になり、launchd が起動し直すたびに API を呼ぶところだった。見出しに「応答を読めません」と出す
- **赤の画面で取得が失敗しているときは、帯の 2 行目に「14:05 時点・通信できません」を出す**（ユーザーが見本を見て決定）。`large_alerts` の赤の画面は右上の時刻を出さないので、取得に失敗しても画像が 1 ピクセルも変わらず、復旧済みの異常かどうかが分からなかった
- **バックアップ先の 1 台だけが 3 日を過ぎて古いときも注意を出す**（ユーザーが決定。`DESTINATION_STALE`）。2 台ともつながっていると、片方の失敗が続いても、もう片方の時刻が緑で出続けた。この Mac は 24 時間動いていて、11-25 からの 1 台ごとの間隔は最長で 51 時間（backup）・52 時間（backup2）だった（`diskutil apfs listSnapshots`。古い記録は間引かれるので、実際の間隔はこれ以下）。36 時間や 2 日では、正常でも出る
- **CloudWatch の値と監視の状態ファイルを、別々に扱う**（`AwsReader.fetch`・`FetchError.status`）。状態ファイルだけを読めないときも値をすべて捨てていて、CPU などが上がっても赤にならなかった
- **コード全体を、書いた者とは別のエージェントに通読させて見つけた弱い所**（実際のログには 1 度も出ていない。再現してから直した）
  - 接続はできるのに送信だけが失敗し続けると、休みなく接続し直し、毎回トレースバックを残す → 2 度目からは 10 秒待ち、同じ失敗は 1 度だけ残す
  - 3.5 インチの転送が途中で時間切れになると、pyusb は例外を出さずに送れた長さを返す。画素の数がずれたまま続く → 長さが足りなければ接続し直す（`IncompleteWrite`）
  - 取得の途中で終了の合図を受けると、通信が切れているときは数十秒かかり、launchd に強制終了されて画面を消せない → 取得の間だけは、すぐに打ち切る（`_Stopping`）
  - この Mac の値を読めないとき、前回の値を緑のまま出し続ける → 見出しに「値を読めません（14:05 時点）」を出す。途中で切れた plist（`ExpatError`）でも例外にしない
  - 状態ファイルがオブジェクトでない・`since` が時刻でない・使用率が NaN のときに常駐が落ちる → 読めない扱いにする
  - 登録のスクリプトが `--preview`・`--incidents` を常駐として登録する（1 回で終わるので、10 秒ごとに起動し直す） → 登録の前に止める
- **上の変更を、もう一度別のエージェントに通読させて直したこと**（7 件。どれも模擬の環境で再現した）
  - 赤の帯の時刻は、先頭の異常を読んだ時刻にする（`Assessment.alert_at`）。値と監視の状態を別々に読むようにしたため、6 時間前の停止が「現在の時点」と出る場合があった
  - 値をどの理由で読めないときも、監視の状態は読みに行く。CloudWatch だけに通信できないときと、起動してから値を 1 度も読めていないときに、サイトの停止を見逃していた。S3 の待ち時間は、接続 5 秒・応答 10 秒に縮めた（続けて失敗したときに長く待たないため）
  - 長い異常では、2 行目へ「ほか N 件」を移し、括弧の中を省く（`_stale_lines`）。末尾と件数が切れていた
  - 送信中に終了の合図を受けたら、その後の取得を始めない。名前を調べる処理（`getaddrinfo`）の間だけは、戻るまで合図の処理が動かない（Python の仕組み）
  - 1 度もバックアップに成功していない先と、時刻を読めなくなった先も、3 日で注意を出す（前に読めた時刻か、初めて見た時刻から数える。常駐を起動し直すと、初めて見た時刻は数え直しになる）
  - ログ: backup と backup2 の入れ替わりを残す。送信だけが失敗し続ける間は「接続しました」を繰り返さない
- **利用枠の画面のアイコンも、フォルダの中身が変われば読み直す**（`Runner._watch_icons`）。起動のときだけ読んでいて、戻した後に常駐の起動し直しが要った。書き込みの途中などで画像を読めないときは、アイコンなしで描く（それまでは常駐が落ちた）
- **部分送信の画面は、2 台とも正しく見えている**（2026-12-25 ユーザーが実物で確かめた。上下を反転した `--flip` の画面を含む）
- **利用枠の画面は、起動し直しても最後に取れた値から始める**（`Runner._restore`・`usage.save_snapshot`）。この日の作業で 14:57:31 と 14:59:21 に起動し直したら、最初の取得が HTTP 429（Retry-After: 0）になり、値をメモリにしか持っていないので、画面が「取得の間隔を空けています」だけになった（ユーザーが気付いた）。取得の間隔も前回の取得から数えるので、起動し直しても取得の回数は増えない。保存するのは画面に出す値と取得の時刻だけ（`~/Library/Caches/claude-usage-display/usage.json`）。6 時間を過ぎた値と、枠のリセットを過ぎた値は使わない
- **常駐が固まったら、自分で終わって起動し直される**（`_Watchdog`）。launchd の KeepAlive は、プロセスが終わったときしか起動し直さない。処理が 10 分進まなければ、全スレッドの止まった場所をログに残して終わる。固まったことはまだ無く、時間切れの無い OS の呼び出し（名前の解決・`statvfs`・IOKit・USB を開く処理）への備えである
- **3 回目の通読で直したこと**（別のエージェントが再現した 3 件）
  - `tmutil`・`diskutil` が 1 度だけ時間切れになると、「バックアップの時刻を読めません」か、古い方のディスクの「N 日前」が出た → 前に読めた時刻を保つ。ログの「時刻を読めません」は 11-11 から 6 回あり、3 回は 1〜3 分で消えている（この原因だったかは、ログからは確定しない）
  - 監視の状態の理由が数千文字あると、行に収める計算に何分もかかる（3,000 文字で 43 秒） → 読むときに 200 文字で切る（`TEXT_LIMIT`）
  - 壊れた PNG は `OSError` ではなく `SyntaxError` などになり、アイコンとロゴで常駐が落ちる → どの例外でも、画像なしで描く
- **取得に失敗している間の時刻は、今日の値でなければ日付も付ける**（「12/22 15:22 時点」。`render.as_of`。ユーザーが見本を見て決定）。何日も前の値が、今日の値に見えていた。長い理由（ログイン切れ）は、日付の分だけ字が小さくなる
- **4 回目の通読で直したこと**（別のエージェントの報告。常駐が落ちる不具合と、見張りが正常な常駐を終わらせる場面は無かった）
  - サーバーの状態の画面の 3.5 インチ横置き（`large_alerts` が false）で、日付の付いた時刻が帯と文言に重なった → 帯と文言を時刻の手前まで詰める（ユーザーが見本を見て決定。「時点」を省く案は選ばなかった）。いまの 3 台では起きていない
  - 起動の直後に新しい方のディスクの時刻だけを読めないと、古い方の「N 日前」が 5 分間出た → 初めて見た先を読めないときは、1 度だけ次の取得で読み直す
  - 戻しても落ちるテストが無かった直しに、テストを足した（ディスプレイが無い間と消灯中の見張りへの合図、見張りの開始、時刻の日付など）。直しを 1 つずつ戻し、11 通りとも落ちることを確かめた
  - `test_reads_this_mac` が、Mac が重いときに 1 度落ちた → `host_statistics64` は、続けて読むと最長で約 1 秒前の値を返す（5 秒間に 1,496 回読んだ実測で、値が変わったのは各秒の最初の約 0.04 秒だけ）。テストで追いつくまで待つ。常駐は 1 分ごとに読むので影響しない
- **5 回目の通読で直したこと**（別のエージェントの報告。いまの 3 台では、どれも起きていない）
  - 4 回目の直しで帯を時刻の手前まで詰めたため、長い異常が帯の外へはみ出し、赤い地に赤い字で消えた → 括弧の中を省き、それでも収まらなければ「…」で切る（`_fit_line`。「ほか N 件」は切らない）。長い名前も切る（帯の幅が負になり、描画の例外で落ちる場合があった）。収まっている画面は、36 通りで前と 1 ピクセルも変わらない
  - Time Machine のバックアップ先などのボリュームは、空きがあっても `ImportantUsage` の空きが 0 で返り、`--ssd` に指定すると 100% の赤になる → 0 のときは `statvfs` の空きを使う
  - `agy` の応答の形が変わると常駐が落ちる（`--gemini` のときだけ） → 「agy の応答を読めません」と出す
  - 長く動かしたときの増え方（メモリ・ファイル記述子・Mach ポート・子プロセス）は、数百〜5,000 回の繰り返しで増え続けるものが無かった。AWS の鍵が合わない間の接続の作り直しは、287 回で約 330 MB まで増えて落ち着く（150 回で 336 MB）
- **文書とコードを照らして直したこと**: `--theme classic` に `--icons` を付けると落ちた。`--model` をコマンドの後ろでも受けるようにした（自動起動の登録では、後ろにしか置けない）。README のオプションの表・バックアップの時刻の読み方・送り方・「困ったとき」を、いまの動きに合わせた
- **GitHub の脆弱性の通知（Dependabot alerts）を有効にした**（ユーザーが決定。版を上げる提案の自動作成は無効のまま）。12-24 に直した Pillow の約 40 件に、調べるまで気付けなかったため。この組織用のトークンでは、通知の一覧は読めない（HTTP 403。GitHub の画面の Security で見る）
- **「見出しの注意」のログは、数字だけが変わったときは残さない**（逼迫が続いた 12-25 に、7 時間で 33 行出た）

### 4-42. この Mac の状態の画面のメモリを、本当の使用率に直した（2026-12-25）

- **ユーザーの指摘**: 「メモリが 50% になってるけど本当？ 他セッションではメモリほぼ使い切っていてスワップ発生しているということだけど」
- **原因**: `100 - kern.memorystatus_level` を使用率として出していた（§4-15）。`memorystatus_level` は、空けられる見込みのメモリの割合で（xnu-12377.1.9 の `osfmk/vm/vm_pageout.c` の `vm_pressure_response` と 3850 行目。元は `AVAILABLE_NON_COMPRESSED_MEMORY`）、アプリが使っているメモリも「空けられる分」に入る。`vm_stat` の active・inactive・free・speculative の合計が 54.7% のとき、`memorystatus_level` は 55 だった。残るのは確保と圧縮だけなので、アプリのメモリが増えても、圧縮されるまで数字が上がらない
- **直したこと**: アクティビティモニタの「使用済みメモリ」（アプリ＋確保＋圧縮。https://support.apple.com/ja-jp/guide/activity-monitor/actmntr1004/mac ）で数える（`local_monitor.used_pages`）。アプリのメモリは、`host_statistics64` の `internal_page_count - purgeable_count` とした（この式は Apple の資料に書かれていない）。15:48 に 8 回、`vm_stat` ではさんで比べ、差は 0.6 ポイント以内だった。このとき前の数え方では 48〜51%、直した値は 73〜76%
- **スワップの量を、使用量の下に出す**（「Swap 4.3 GB」。ユーザーが見本を見て決定）。「スワップ 4.3 GB」は画面の右端を越える
- **色は、使用率（80% からオレンジ・90% から赤）と逼迫の段階の、重い方で決める**（ユーザーの指摘「メモリ80%で青っておかしくない？」。見本を見て決定。境目は利用枠の画面と同じ）。10-15 の「割合を使わない」を改めた。50 秒間の実測で、使用率は 74〜85%（中央 81%）、段階はずっと 1（正常）だった。判定は、画面の数字と同じ丸めた値で行う。見出しの注意の条件（§4-19・§4-40）は変えていない
- **CPU の 100% は正しい値だった**（ユーザーの質問で確かめた）。同じ 20 秒間に、画面と同じ読み方で 98.0%、`top` で 97.2%、`iostat` で 98%

- **ほかの数字も、意味が名前と合っているかを突き合わせた**（6 回目の点検。別のエージェントに、画面のすべての値を `top`・`vm_stat`・`diskutil` などと比べさせた）。この Mac の CPU・メモリ・Swap・ディスク・SSD・バックアップの時刻・熱・SMART は合っていた。直したもの:
  - リングと棒の色を、画面の数字と同じ丸めた値で決める（ディスク 74.6% は「75」と出て青だった。画面全体の赤は、アラームと同じく丸める前の値のまま）
  - CloudWatch から読む終わりの時刻を、分に切り下げる。区間は `StartTime`（分に切り下げ）から区切られ（12-25 に実測。15:37 から読むと 15:37・15:42・…）、いまの分の値がすぐ届くと、5 分間の合計や平均が数十秒分だけの値になる。57 秒間の実測では、いまの分の値は分が終わるまで載らず、起きていなかった（載るまで、件数は約 16 秒以内、スワップは約 28 秒以内）
  - 「監視が止まっています（15:22 から）」にも、今日でなければ日付を付ける
  - サーバーのディスクの「使用量/容量」は、予約分だけ多めに出る計算だが、本番の実測（2026-11-17）では使用と空きの合計が全体とほぼ同じで、ずれは出ない

- **異常のときの画面を、71 通り描いて見た**（7 回目の点検）。切れ・重なりは無かった。ユーザーが見本を見て、次の 4 点を決めた
  - 赤の帯は、サイトの停止を証明書より先に、同じ種類の中では新しい順に出す（古い順だったので、証明書の警告の間に起きた停止が「ほか 1 件」に隠れた）
  - この Mac の注意が 2 つ以上あれば「ほか N 件」を添える（先頭だけが出て、メモリの注意の間は SMART の異常が隠れた）
  - 黒の画面でも、取得に失敗している間は 2 行目に「14:05 時点」を出す（`large_alerts`。§4-23 で消えることを伝えていた時点を、戻した）
  - 利用枠は、リセットの時刻を過ぎたら次に取れるまで「--」にする（`render.current`。取得に失敗したままだと「93%」の赤と「リセット済み」が並んだ。取得が正常でも、リセットの直後は、次の取得まで「--」になる。間隔を 5 分にした 2026-12-27 からは最長で約 5 分）
- **終わりの時刻を分にそろえた変更で、件数の赤が 5 分ではなく 10 分続くようになっていた**（7 回目の点検。入れてから 6 分で直した）。5〜10 分前の区間がちょうど `COUNTER_FRESH` になり、いまの件数に数えていた

- **8 回目の点検では、直す価値のある問題は見つからなかった。**今日の変更の前（`a787554`）と後（`ba7763d`）を、模擬の時計と読み取りで同じ 12 通りの時系列（正常な日・しきい値の前後・通信の切れ・日付の変わり目・枠のリセット・サイトの停止と復旧など）に通し、文言・色・赤の時間・点灯と消灯・ログの行数を比べた。違いは、意図した変更だけだった。画素の目視はしていない

### 4-43. 利用枠の取得の間隔を、2 分から 5 分にした（2026-12-27）

- **きっかけ**: 2026-12-26 の 12:39〜14:50 に HTTP 429 が 15 回出た（どれも Retry-After: 0 で、次の取得で戻った）。ユーザーの質問「頻発するとまずくない？ 短期間で繰り返して BAN されたという記事も見た。間隔を空けることも検討すべき？」で調べ、ユーザーが 5 分を選んだ
- **429 は、このツールだけでは無くせない。**公式リポジトリの issue（anthropics/claude-code #77477。利用者の報告）は、10〜15 個のセッションがそれぞれ利用枠を取りに行き、アカウント単位の上限に触れるとする。モデルの利用には影響しないとも書かれている。この Mac では Claude Code が 19 個と Orca が動いていた。15 回の最初は Orca の起動の 14 秒後だが、Orca が呼んだ記録は無く、原因とは確定しない
- **減る回数**: 点灯していた 10.6 時間（2026-12-26）で、約 320 回から約 130 回。消灯中は、前から取得していない
- **BAN の事例**: WinBuzzer（2026-02-19）が、使用量を追跡する Mac アプリを作った後に止められたという利用者の申告を紹介している。理由は書かれておらず、元の投稿は見つからなかった。取得の間隔が理由だとする記述も見つからなかった。README の「止められたという報告は見つかりませんでした」を直した
- **残るリスク**: ログイン用のトークンを Claude Code の外から使う方式が、規約の文言に当てはまる（README「規約上の位置づけ」）。間隔を長くしても変わらない。無くすには、公式のステータスラインの `rate_limits` に替える（5 時間と週次だけで、モデル別の週次は無い。2026-12-27 に公式の文書で確認）か、利用枠の表示をやめる
- **引き換えに遅くなるもの**: 数字の更新、429 の後の取り直し、リセットの直後の「--」が、最長で約 5 分になる。通信の失敗の取り直し（5 秒後、その後 30 秒ごと）は変わらない

### 4-44. 利用枠を、Claude Code 自身のコマンドで読むようにした（2026-12-27）

- **きっかけ**: §4-43 の後、ログイン用のトークンを Claude Code の外から使うリスクについてユーザーと相談した。同じ方式のツール（getpaseo/paseo #12595）の issue で、`claude -p "/usage" --output-format json` ならモデル別の週次も取れると分かり、ユーザーが「公式コマンドに変えよう」と決めた。§4-43 の「無くすにはステータスラインに替えるか、表示をやめる」は、これで古くなった
- **変わったこと**: 既定の `--source cli` は、Keychain を読まず、API を直接呼ばない。画面・5 分の間隔・色は同じ。`--source api` は比べるために残した
- **確かめたこと**（2.1.358、2026-12-27）: 同じ時刻の API の値と一致。モデルの呼び出し 0・費用 0。launchd と同じ最小の環境変数でも動く（`USER` が無いと、ログインを読めないまま終了コード 0 で費用の文だけを返す）
- **失敗が見えない**: このコマンドだけ通信を止めて試すと、終了コード 0 で、保存された値を何の印も無く返した（公式の文書は、失敗すると 60 分以内に保存した値を出すとしている。端末の画面で出る「Showing last-known usage」は `-p` では出ない）。`~/.claude.json` の `cachedUsageUtilization.fetchedAtMs` は実際に取れたときだけ進むので、それを見出しの時刻にし、15 分より古ければ「利用枠を更新できません」を出す。429 と通信の失敗は区別できない
- **重さ**: そのままでは 1 回に約 10 秒・CPU 約 8 秒で、Mac が重いときに 90 秒でも終わらなかった。ほとんどは会話の記録の集計で、この画面では使わない。`sandbox-exec` で `~/.claude/projects` の中身だけを読ませないと、1.2 秒・CPU 約 0.3 秒になり、値は同じ。`sandbox-exec` は macOS の説明書で非推奨とされているので、無ければそのまま実行する
- **テストの誤り**: 作る途中で、テストの差し替えが効かず、本物の API を数回呼んだ（1 回は 429）。差し替えを忘れたテストは失敗するようにした（`tests/test_runner.py` の `setUpModule`）
- **使わなかった案**: ステータスラインの `rate_limits` を受け取る方法（モデル別の週次が無く、全セッションの設定を書き換える）

- **9 回目の点検で直したこと**（2026-12-28。別のエージェントが、変更の前 `76be77e` と後 `dad1bd3` を同じ模擬の時系列で比べた。ほかの違いは、意図した変更だけだった）
  - 日付の無いリセットの時刻（「resets 10am」）を、今ではなく、値が取れた時刻から数える。1 時間以内に過ぎた時刻を「過ぎたばかり」と読んでいたため、週次のリセットの 24 時間前から 1 時間、「--」と「リセット済み」になるところだった。**いまの版（2.1.358）では起きない**（リセットの約 6 時間前でも「Dec 28 at 10am」と日付が付くことを、実行して確かめた）。2.1.100 のコードは、24 時間以内の日付を省く
  - 時間切れと終了の合図では、SIGKILL の前に SIGTERM を送り、最長 3 秒待つ（`claude_cli._run`）。`subprocess.run` はすぐに SIGKILL を送るので、Claude Code がログインの更新を書き込む途中でも止まる。本物の `claude` は SIGTERM を受けると、1 秒以内に自分で終わった（終了コード 0 か 143）。ログインが壊れたことは無い
  - 出力に壊れた文字が混ざっても、常駐を落とさない。壊れた文字は置き換えて読み、JSON として読めなければ「応答を読めません」と出す（実際のログには出ていない）
  - 直した版をもう一度点検し（10 回目）、動きを壊す不具合は無かった。軽い 3 点（後始末の待ち方・この文書の 1 文・テストの時間の余裕）を直した
  - その 3 点も別のエージェントが点検し（11 回目。2027-01-02）、直す価値のある不具合は無かった。終了の合図の道筋にテストが無かったので足した

### 4-45. 5.2 インチに利用枠、3.5 インチの 1 台目にサーバーの状態を出すよう、入れ替えた（2027-01-03）

- ユーザーの指示。2026-11-03 の入れ替え（§4-25）の逆で、コードは変えず、自動起動の登録だけを変えた（§5 の「登録」）。明るさは、それぞれのディスプレイでそれまで使っていた値（5.2 インチ 40%・3.5 インチ 35%）のまま。この Mac の状態の画面は変えていない
- 利用枠は同じ画面（`--theme pace`）を 1280×720 で描く。サーバーの状態は 3.5 インチの横置き（`monitor_screen.LANDSCAPE`）になり、名前の下は「使用量/容量」ではなく「しきい値」になる。赤・注意の条件、件数（画面に出さず、多ければ赤にする）は変わらない
- 5.2 インチのサーバーの状態の配置（`LANDSCAPE_LARGE`）は残してある。戻すときは §4-25 の登録を使う（3.5 インチの明るさは 35）

### 4-46. 5.2 インチに Codex・Claude・Antigravity の週の枠を並べた（2027-01-03）

- ユーザーの指示。見本の 3 案（横棒 3 段・リング 3 つ・Claude を大きく）からリング 3 つを選び、名前の左にそれぞれのアイコンを出すことにした。並びは、左から Codex・Claude・Antigravity。名前の右の「週次」は出さない（どちらも同じ日のユーザーの指示）。Codex の枠が週次でないときだけ、「月間」などと添える。`--theme agents`（`agents.py`）。Fable の週次は、この画面には出ない。色の条件は変えていない（80% からオレンジ、90% から赤）
- **Codex**（`codex_cli.py`）: `codex` のコマンドは、ChatGPT のアプリの中（`/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex`）にある。`codex app-server` に `initialize`・`initialized`・`account/rateLimits/read` を送ると枠が返る（[公式の文書](https://developers.openai.com/codex/app-server)。コマンドの説明では experimental）。codex-cli 0.180.0-alpha.5.1 で確かめたこと:
  - 無料のプランでは `primary` が 30 日（43200 分）だけで、`secondary` は null だった。同じ日に Plus へ変えると、`primary` が 5 時間（300 分）、`secondary` が 1 週間（10080 分）になった。位置ではなく長さで選ぶ
  - Plus の枠は 5 時間と週の 2 つで、ChatGPT と共通（[公式のヘルプ](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits)）。画面には週だけを出すので、5 時間の枠を使い切って止まっていることは分からない
  - 1 回 0.7〜1 秒。launchd と同じ最小の環境でも動く。標準入力を閉じるとすぐに終わり、時間切れの後もプロセスは残らない。3 回読んでも、Codex 自身のログ（`~/.codex/logs_2.sqlite`）の行は増えなかった
  - ログインしていないと、エラー -32600「codex account authentication required to read rate limits」が返る
- **Antigravity**: 2026-10-13 に表示をやめていた枠（§4-10）を、週次だけ戻した。画像生成の枠は、今も応答に無い。agy 1.6.4 の週の枠は、残りが 1 のままでも動かないリセット時刻（1/7 15:06）を返したので、「使用 0% ならリセットを出さない」をやめ、「取得した時刻＋枠の長さ」と 5 分以内で一致するときだけ出さないようにした
- 取得は 1 回に 1 つずつ行う（席に戻ったときの描き直しを遅らせない）。Claude 以外は、失敗したら 60 秒後に 1 度だけ画面に出さずに取り直し、それでも失敗したら見出しに名前つきで理由を出して、5 分ごとに取り直す（`_Extra`）。`--gemini` の画面も同じ扱いになった
- アイコンは、Codex が ChatGPT のアプリの中の `icon-codex-dark-color.png`、Antigravity が公式サイトの `antigravity-logo.png`。この Mac のアイコンのフォルダに `codex.png`・`antigravity.png` として置いた（リポジトリには入れない）
- 既存の画面は、変更の前後で 96 枚を比べ、1 画素も変わっていない。前の画面に戻すときは、§5 の登録の `--theme agents` を `--theme pace` にする

## 5. いまの登録と、残っていること

終えた作業の記録は `docs/setup-history.md` に移した（2026-12-24）。この文書のほかの節にある「§5-6」「§5 の 12」などは、そこの番号を指す。

### 登録（2027-01-03 から）

挿す端子を変えると USB の位置が変わり、3.5 インチの画面は出なくなる。`probe` で位置を見て登録し直す。コードを変えたときは `launchctl kickstart -k gui/$(id -u)/<ラベル>` で起動し直し、ログに「ディスプレイに接続しました」が出ることを確かめる。

- 5.2 インチ（Codex・Claude・Antigravity の利用枠）: `scripts/install-launch-agent.sh --device 5.2 --brightness 40 --icons "$HOME/Library/Application Support/claude-usage-display/icons" --theme agents`
- 3.5 インチ 1 台目 `0x00120000`（サーバーの状態。ラベルの末尾 `.monitor`）: `scripts/install-launch-agent.sh --monitor --device 3.5 --location 0x00120000 --brightness 35`
- 3.5 インチ 2 台目 `0x01120000`（この Mac の状態。ラベルの末尾 `.local`）: `scripts/install-launch-agent.sh --local --brightness 35 --flip --location 0x01120000 --logo "$HOME/Library/Application Support/claude-usage-display/icons/apple.png"`

### 残っていること

1. **外への通信の切れと、応答待ちの切れの原因**（調べた範囲は §4-40・§4-41。2026-12-26 16:28 から 2027-01-02 08:40 まで、接続の数も残す見張りを動かした）。どれも画面を誤った赤にはせず、見出しに理由が出るか、何も出ないまま戻る
   - **外への新しい接続の切れは 9 回。**8 回は、この Mac の接続が約 800〜1,120 本のとき（多くはブラウザ）で、Mac の負荷が低いときにも起きた。ルーターは応答し、その先だけが切れる。5 分ごとの記録の直後 3 分以内に切れた割合は、800 本未満で 1,913 回中 6 回、800 本以上で 6 回中 4 回。ルーターが 1 台あたりに許す接続の数の上限に当たった、という仮説と合うが、ルーターの設定は見られないので確定しない。残る 1 回は接続が少なく、この仮説では説明できない。9 回の間、画面に取得の失敗は出ていない
   - **サーバーの状態の `ReadTimeoutError` は、夜間バックアップの間に集中している。**2026-12-24 からの 15 回のうち 14 回が、毎朝のバックアップの実行中だった。見張りでも、この Mac から家の中への通信まで含めて 8〜17 秒止まる場面が、この時間に 3 回あった。回線ではなく、この Mac の側の遅れである。1〜7 分で戻る
   - 利用枠の画面は、2026-12-27 から Claude Code 自身のコマンドで読むので、失敗が出るときは「通信できません」ではなく「利用枠を更新できません」になる（§4-44）。2027-01-02 まで 0 件
2. **組織用の GitHub のトークン（§3）は、作成から 90 日の 2027-01-03 に期限が切れる。**push は SSH なので止まらない。組織の設定を `gh` で変えるときに作り直す

## 6. 公開するときに確かめること

- **認証の扱い（2026-10-05 に調査。公開の可否を左右する）**: このツールは、Claude Code が Keychain に置いた OAuth のアクセストークンを読み、文書化されていない `/api/oauth/usage` を呼ぶ。Claude Code の「Legal and compliance」（https://code.claude.com/docs/en/legal-and-compliance 、「Authentication and credential use」）は次のように定める
  - OAuth 認証は、サブスクリプションの購入者が Claude Code と Anthropic 純正のアプリを普通に使うためのもの（"designed to support ordinary use of Claude Code and other native Anthropic applications"）
  - 製品やサービスを作る開発者は API キーを使う。第三者の開発者が、Free・Pro・Max の資格情報で利用者の代わりにリクエストを流すことは認めない。開発者は Claude.ai の資格情報やセッショントークンを収集・保存・仲介してはならない
  - Anthropic は、これらの制限を予告なく執行できる（"may do so without prior notice"）。用途ごとの可否は sales への問い合わせを案内している
  - このツールは、利用者本人の Mac で本人のトークンを読むだけで、保存も他人への提供もしない。ただし、Anthropic 純正ではないアプリが OAuth のトークンを使う点について、上の文書は許可も禁止も明示していない
  - 公式に渡される別の経路がある: ステータスラインのスクリプトに渡る JSON の `rate_limits.five_hour` / `rate_limits.seven_day`（`used_percentage` と `resets_at`）。https://code.claude.com/docs/en/statusline の「Rate limit usage」。**モデル別の週次（Fable 週次）は含まれない。**Claude Code のセッションが動いているあいだだけ更新される（`refreshInterval` で定期的に更新できる）
  - 2026-10-09 に同じページを読み直し、上の文言が変わっていないことを確かめた。原文: "Anthropic does not permit third-party developers to offer Claude.ai login into their own applications, or to route requests through Free, Pro, or Max plan credentials on behalf of their users. Moreover, developers may not collect, store, or intermediate Claude.ai credentials or session tokens"
  - **Consumer Terms（Free・Pro・Max に適用。https://www.anthropic.com/legal/consumer-terms 、2025-10-08 発効）§3「Use of our Services」**の禁止事項に、"Except when you are accessing our Services via an Anthropic API Key or where we otherwise explicitly permit it, to access the Services through automated or non-human means, whether through a bot, script, or otherwise." がある（2026-10-09 に原文で確認）。このツールは API キーではなくログイン用のトークンで、スクリプトから 120 秒ごとに呼ぶ。`/api/oauth/usage` を外部から呼んでよいという記載は、公式の文書に見当たらない。**公開しなくても、自分で使うだけで、この文言に当てはまる**
  - ステータスライン経由なら、値を取りに行くのは Claude Code 自身で、このツールはスクリプトに渡された値を受け取るだけになる。2026-10-09 に読み直した版でも、`rate_limits` は `five_hour`・`seven_day`（と、Claude apps gateway の `spend_limit`）だけで、モデル別の週次は無い。セッションの最初の API 応答の後に現れる
  - 違反したときの措置（Consumer Terms §12「Termination」、2026-10-09 に原文で確認）: "We may suspend or terminate your access to the Services (including any Subscriptions) at any time without notice to you if we believe that you have breached these Terms"。違反による解約では返金されない。措置には、サービス側で API を止める形（使っている全員が同時に止まる）と、アカウントを止める形（そのアカウントだけ）の 2 通りがあり、どちらを使うかは文書に書かれていない
  - **同じ方式の既存のツール**（2026-10-09、この Mac に入っているもので確認）: VS Code の拡張機能「Claude Usage Meter」（shivakrishnakokkula、0.4.42。説明文は "Unofficial. Session, weekly and per-model Claude usage in the status bar, read from Anthropic's API. Needs a Claude Code OAuth token on the machine"）は、Keychain の `Claude Code-credentials` を `security` で読み、`https://api.anthropic.com/api/oauth/usage` を呼ぶ（`out/core/client.js` 58・299〜324 行目）。Orca（`/Applications/Orca.app` の `app.asar`）も、Keychain のトークンで同じ API を呼ぶ。モデル別の週次はこの API でしか取れないので、表示するツールはこの方式になる。広く使われていることは、Consumer Terms の「明示の許可」には当たらない。利用枠を読むだけのツールが止められたという報告は、2026-10-09 の検索（3 回）では見つからなかった。Anthropic 公式リポジトリの issue #31637（https://github.com/anthropics/claude-code/issues/31637 。この API が 1 つのトークンにつき 5 回ほどで 429 を返すという報告）は、作成の 1 分後にボットが「invalid」を付け、Anthropic の社員の返答が無いまま、放置で閉じられた（2026-06-01）。このツールは User-Agent を変えておらず、Python の既定（`Python-urllib/3.14`）で送る
- **名前の扱い（2026-10-09 に調査）**: リポジトリ名に `claude`、画面の見出しに「Claude Code」を使っている
  - 同じページの「Using the Claude Code name and logo」は、Claude Code を組み込んだ製品について、「Claude Code・Anthropic の名前やロゴを、自分の製品・機能・会社の名前の一部に使えない」「Anthropic が作った・推奨している・提携しているように見せてはならない」と定め、それ以外の名前の使い方は商標のガイドラインによるとしている
  - 商標のガイドライン（https://www.anthropic.com/legal/trademark-guidelines 、2024-08-01 発効）は、リポジトリ名やプロジェクト名についての個別の定めを持たない。全体として「Anthropic が許可した範囲で、事前に承認した資料でのみ使える」「後援・推奨・提携を示すように使ってはならない」と定め、問い合わせ先は marketing@anthropic.com
- **commit の作成者欄のメールアドレスは公開しない**（2026-10-05 ユーザーが決定）。GitHub のユーザー `blacksawa` の公開リポジトリは 0 件（認証なしの API で確認）で、public にすれば、commit の作成者欄に入っていた個人のメールアドレスが初めて公開されるため
  - このリポジトリの `user.email` は非公開用アドレス `75772838+blacksawa@users.noreply.github.com` にした（`git config --local`。全体の設定は変えていない）。形式は GitHub の文書「Email addresses reference」の「Your noreply email address」（2017-07-18 より後に作ったアカウントは `ID+USERNAME@users.noreply.github.com`。`blacksawa` は 2020-12-10 作成、ID 75772838）
  - 既存の commit は `git filter-repo --mailmap` で書き換えた（日時とツリーは変わらない。`origin` の設定が消えるので登録し直した）。この文書の中に書いていたアドレスも `git filter-repo --replace-text` で履歴から消した。**個人のアドレスを、ファイルにも commit メッセージにも書かない**
  - 強制 push では古い commit が GitHub に残る（「Removing sensitive data from a repository」に、SHA-1 を指定すればキャッシュから見られると書かれている。GitHub Support は機微でないデータの削除に応じない）。そのため **GitHub 上のリポジトリを削除して作り直し、書き換えた履歴を push した**（2026-10-05。作り直しはユーザーが GitHub の画面で行った）
- **リポジトリは会社の GitHub 組織 `studioc-co-jp`（表示名 studio C）に置く**（2026-10-05 ユーザーが決定・作成）
  - 理由: LICENSE の名義が会社で、記事も studioc.co.jp に載せるため。GitHub の規約（Terms of Service「A. Definitions」）で、組織は「1 つの法人に結び付けられる共有の作業場所」とされる。会社名義の個人アカウントを別に作るのは、「1 人または 1 法人が持てる無料のアカウントは 1 つまで」「1 つのログインを複数の人で共有しない」に合わない。commit の作成者は書いた個人（`blacksawa` の非公開用アドレス）のままでよい
  - 組織は Free プラン。所有者は「A business or institution」（株式会社studio C）を選び、GitHub Customer Agreement を会社として結んだ（文書「Upgrading to the GitHub Customer Agreement」によると、標準の利用規約は個人との契約、Customer Agreement は団体としての契約）
  - ドメイン studioc.co.jp を認証済み（Cloudflare の DNS に TXT レコード `_gh-studioc-co-jp-o` を追加。組織の API で `is_verified: true`）。印が付いた後は TXT レコードを消してよい（文書「Verifying or approving a domain for your organization」）
  - `blacksawa/claude-usage-display` から Transfer ownership で移した。古い URL からは自動で転送されるが、古い場所に同じ名前のリポジトリを作ると転送は消える（文書「Transferring a repository」）。記事には組織側の URL を載せる
  - 組織名の `studioc` と `studio-c` は、無関係の第三者が使っている（2017 年作成の個人アカウントと、ラスベガスの組織「Studio C」）
- ライセンスは **MIT**、著作権者は **株式会社studio C**（2026-10-05 ユーザーが決定。`LICENSE` の本文は GitHub の Licenses API の `mit` から作成）
- 履歴にトークンや API の生の応答が入っていないこと（2026-10-05 の初回 commit の前に、トークンらしき文字列・個人のパス・fixture の項目を検査済み）
- 公開範囲の変更は `GH_TOKEN=$(security find-generic-password -s gh-token-studioc-co-jp -w) gh repo edit studioc-co-jp/claude-usage-display --visibility public --accept-visibility-change-consequences` で行う（§3 の組織用のトークン）。GitHub の画面から変えてもよい。**2026-10-09 にこのコマンドで public にした**（認証なしで `https://github.com/studioc-co-jp/claude-usage-display` が HTTP 200 を返すことを確認）
- フォント: 画面は macOS に入っているフォント（SF Pro Rounded・ヒラギノ角ゴシック）で描く。リポジトリにはフォントのファイルを含めず、`/System/Library/Fonts/` のパスで参照するだけである。macOS の使用許諾契約（この Mac の `/Library/Documentation/License.lpdf`、日本語版 2 条 E「フォント」）は「Apple ソフトウェアの実行中にコンテンツを表示およびプリントするために、Apple ソフトウェアに含まれるフォントを使用することができます」「当該フォントに付属する埋め込み制限で許可されている場合のみ、コンテンツ内にフォントを埋め込むことができます」と定める。このプログラムは、macOS 上で実行中にこれらのフォントで画面を描き、ディスプレイに表示する。README・記事に載せる画像は描いた結果の画素で、フォントのデータは含まない
