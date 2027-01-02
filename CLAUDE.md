# claude-usage-display

Claude Code の利用枠（5 時間・週次・Fable 週次）を、USB でつないだ 3.5 インチのディスプレイ（Turing Smart Screen rev A、`1a86:5722`）に表示する常駐プログラム。
概要と使い方は `README.md`、経緯・調べた事実（出典つき）・いまの登録と残っていることは `docs/handover.md`、終えた作業の記録は `docs/setup-history.md` にある。
リポジトリは会社の GitHub 組織に置いている（`git@github.com:studioc-co-jp/claude-usage-display.git`、**public**。2026-10-09 から）。**作業を始める前に `docs/handover.md` の §5 を読む。**

## 規則

- 全体の規則は `~/.claude/CLAUDE.md`（GitHub `studioc-co-jp/studioc-claude-config`）に従う。ユーザーに見える文章は日本語・です/ます調で書く。README・コメント・ログの文言も日本語で書く
- **アクセストークンを画面・ログ・ファイル・commit に出さない。**例外の文言やデバッグ出力にも入れない。値を示す必要があるときは長さかマスク済みの形にする
- **利用枠は、Claude Code 自身のコマンド（`claude -p "/usage"`。`claude_usage_display/claude_cli.py`）で読む。ログイン用のトークンで利用枠の API を直接呼ばない**（2026-12-27 ユーザーが決定。`docs/handover.md` §4-44）。`--source api` は比べるために残しただけで、常駐には使わない。このコマンドは、通信に失敗しても終了コード 0 で、最大 60 分前の値を印なしで返す。値の時刻は必ず `cachedUsageUtilization.fetchedAtMs` から取る。テストが本物の API とコマンドを呼ばないよう、`tests/test_runner.py` の `setUpModule` の仕掛けを外さない
- **Keychain のログイン情報（`Claude Code-credentials`）は読むだけで書かない。**リフレッシュトークンも使わない。更新結果を書き戻すと Claude Code のログインが壊れる（junhoyeo/tokscale #1001）
- 利用枠 API の生の応答をリポジトリに入れない。fixtures には使う項目だけを残す。トップレベルにある用途不明の項目（社内コード名に見える名前）は、fixtures にも記事にも載せない
- **GPL-3.0 のコード（`mathoudebine/turing-smart-screen-python` と gist `amarok30/cddaa9a9…`）を流用しない。**使ってよいのは仕様（コマンド番号・バイト配置・転送の規則）だけで、コードは自前で書く
- macOS ではシリアル（`/dev/cu.usbmodem…`）で送らない。`claude_usage_display/turing.py` の docstring にある 4 つの規則（コマンドは 1 転送ずつ・`SET_ORIENTATION` は 11 バイト・画素は 64 バイトの倍数で区切る・画素の途中にほかを書かない）を崩さない。3.5 インチは変わった区画だけを送る（`changed_regions`。全画面は約 1.9 秒かかる）。区画の幅は 32 画素の倍数にする（`docs/handover.md` §4-41）
- 5.2 インチ（TURZX の新しい世代、`1cbe:0050`）の送信部は `claude_usage_display/turzx_usb.py`。仕様の出典はその docstring（ライブラリの `lcd_comm_turing_usb.py` は GPL なので仕様だけを読む）。2026-10-15 に実機で確かめた（`docs/handover.md` §4-11）。**PNG は RGBA で送る。**パネルは PNG を既定の背景の上に透明度つきで重ねるため、RGB の PNG は正しく映らない（`tests/test_turzx_usb.py` の `test_flat_image_is_opaque_rgba_png`）
- Gemini（Antigravity）の枠は `claude_usage_display/antigravity.py` が `agy -p /usage` で読む。**Google の内部 API を自分で呼ばない。Antigravity のログイン情報も読まない。**`agy` には必ず `--log-file` を付け、専用のフォルダで実行する（理由はその docstring と `docs/handover.md` §4-10）
- Codex の枠は `claude_usage_display/codex_cli.py` が `codex app-server` の `account/rateLimits/read` で読む。**OpenAI の API を自分で呼ばない。`~/.codex/auth.json` も読まない。**週の枠は `primary`・`secondary` の位置ではなく長さ（10080 分）で選ぶ（契約で変わる。`docs/handover.md` §4-46）
- **SF Symbols の画像もリポジトリに入れない。**利用枠の画面（`pace`）の「リセット」の記号は、macOS 内蔵の SF Symbols の `arrow.counterclockwise` を白一色で書き出し、アイコンのフォルダに `reset.png` として置いている（2026-11-04 ユーザーが選んだ。最初の `arrow.circlepath` は見づらいとして替えた。Xcode and Apple SDKs Agreement 2.10 は、SF Symbols の使用を Apple の製品のアプリを作る目的に限るため。`docs/handover.md` §4-27）
- **Claude・Codex・Antigravity・Gemini・Apple のロゴの画像をリポジトリに入れない。**README の画像・テスト・記事の写真にも写さない（`--icons`・`local` の `--logo` を付けずに作る。Apple のロゴは 2026-10-20 にこの Mac の状態の画面の見出しに入れた。`icons/apple.png`。`docs/handover.md` §4-15）。商標の指針がロゴの使用に承認を求めるため（README「アイコン」）。この Mac では `~/Library/Application Support/claude-usage-display/icons/` に置いてある。2026-10-11 にいったん使わないことにした後、2026-10-15 にユーザーの指示で利用枠の画面の見出しにアイコンを出すことにした（いまの利用枠の画面は 5.2 インチ）。いまは Claude Code のキャラクター（Clawd。同日 15:11 にマークから変えた）（常駐は `--icons` あり。`gemini.png` は出ていない）。**常駐の画面を撮るとロゴが写るので、記事用の写真は `--icons` を外して撮る**
- 焼き付き対策は、席を離れている間の消灯だけ（`claude_usage_display/presence.py`。無操作 10 分。2026-10-15 ユーザーが決定）。無操作の時間は IOKit で直接読み、5 秒ごとにコマンドを起動しない（Mac が重いと終わらず、離席中に点灯した。`docs/handover.md` §4-40）。**Mac の画面のスリープを CoreGraphics（`CGDisplayIsAsleep`）で問い合わせない。**WindowServer に接続することになり、試した直後に Mac がフリーズした（`docs/handover.md` §4-12）。画像をずらす方法は、効き目の根拠が無く、余白が崩れるので入れていない
- **サーバーの状態の画面（`monitor` コマンド。`server_monitor.py`・`monitor_screen.py`）の実際の設定は `monitor.toml`（git に入れない）に置く。**このリポジトリは public なので、AWS のアカウント ID・バケット名・IAM ユーザー名・Keychain のサービス名・監視の ID、使っているサービスの種類・障害の内容など、特定のサービスの名前と構成が分かる値をコード・文書・テスト・commit に書かない。見本（`monitor.example.toml`・テスト・README の画像）は架空の値（example.com）で作る。見出しのロゴ（`monitor.toml` の `logo`）の画像もリポジトリに入れず、アイコンと同じフォルダに置く。IAM ユーザーを作る手順は、そのサービスの非公開のリポジトリに置く
- サーバーの状態の画面は、**取得に失敗している間は値の古さで赤にしない**（最後に取れた時点で判定し、見出しにオレンジで理由を出す）。値が届くのは 10 分まで待つ（2026-12-24 ユーザーが決定。`docs/handover.md` §4-40）
- この Mac の状態の画面（`local` コマンド。`local_monitor.py`）は、管理者権限なしで読める値だけを使い、WindowServer に問い合わせない。**メモリの使用率は、アクティビティモニタの「使用済みメモリ」と同じ数え方（アプリ＋確保＋圧縮）にする。`100 - kern.memorystatus_level` は使用率ではない。リングの色は、使用率（80% からオレンジ・90% から赤）と逼迫の段階（`kern.memorystatus_vm_pressure_level`）の重い方で決める**（2026-12-25 ユーザーが決定。`docs/handover.md` §4-42）。**見出しの注意（「メモリ逼迫」）は、段階 4 か、段階 2 でスワップの読み書きが 1 MiB/秒以上の状態が 5 分続いたときだけ出す**（2026-10-25・12-24 ユーザーが決定。`docs/handover.md` §4-19・§4-40）。バックアップ先が 1 台でも使えないか、1 台だけ 3 日を過ぎてバックアップが無ければ、名前つきで注意を出す（2026-12-24・12-25 ユーザーが決定）。3.5 インチを 2 台使うときは、`--location`（USB の位置）で分ける（ID もシリアル番号も同じ）
- 記事はこのリポジトリに置かない。`~/projects/studioc` で起動したセッションが `/techblog-write` で書く。素材（調べた事実と出典、実機で分かったこと）は `docs/article-material.md` に残す。実機で分かったことは同文書の §10 に追記する
- 常駐の処理が 10 分進まなければ、止まった場所をログに残して自分で終わる（`_Watchdog`。launchd は、固まったプロセスを起動し直さない）。待つ処理を足すときは、10 分より短い時間切れを付ける
- commit は `git commit --only -m "…" -- <パス>` で行う。新規ファイルは先に `git add <そのパス>`。`git add -A` / `git add .` は使わない（hook が止める）
- **commit の作成者のメールアドレスは、GitHub の非公開用アドレスにする。**このリポジトリだけ `git config --local user.email "75772838+blacksawa@users.noreply.github.com"` を設定してある（clone し直したら設定し直す）。commit の前に `git config user.email` を確かめる。個人のメールアドレスは、ファイルにも commit メッセージにも書かない（2026-10-05 に履歴を書き換えて消した。経緯は `docs/handover.md` §6）

## 開発

```
.venv/bin/python -m unittest discover -s tests                     # 単体テスト
.venv/bin/python -m claude_usage_display preview --demo -o demo.png # ディスプレイ無しで画面を確かめる
.venv/bin/python -m claude_usage_display preview --demo --size 1280x720 -o demo.png  # 5.2 インチの大きさで確かめる
```

- 依存は `requirements.txt`（版を固定）。libusb は Homebrew で入れる
- ゲージ型は、3.5 インチ（480×320）の寸法を定数で持ち、`gauge.Layout` が高さの比で拡大する（5.2 インチの 1280×720 は 2.25 倍）。5.2 インチは、そのうえでカードの中身を 1.2 倍、見出しの時刻を 16 pt 相当にし（2026-10-13）、リングの弧の青を `(0, 105, 255)` にし、カードの面を描かずに黒地に縦の区切り線を引き、リングを 1.15 倍にして「あと…」を日時に寄せる（2026-10-15。リングの地は 3.5 インチのサーバーの状態の画面と同じく黒へ寄せる。名前の位置は `gauge.content_top` で固定）（`gauge.LARGE`・`layout_for`）。寸法を変えるときは 480×320 の値を変え、1280×720 でも `preview --size 1280x720` で確かめる。480×320 の画像は、拡大の仕組みを入れる前と 1 ピクセルも変わっていない（2026-10-09 に確かめた）
- 画面は 4 種類ある。5.2 インチで動かしているのは、Codex・Claude・Antigravity の週の枠を 3 つのリングで並べる画面（`--theme agents`。`claude_usage_display/agents.py`。2027-01-03 ユーザーが見本から選んだ。リングと下の行は `gauge.draw_rings` で、ゲージ型と共通。`docs/handover.md` §4-46）。ほかの 3 つは次のとおり。既定のゲージ型は `claude_usage_display/gauge.py`、横棒の画面（`--theme classic`）は `claude_usage_display/render.py`。ユーザーがゲージ型を選んだうえで、戻せるように横棒の画面を残している（2026-10-05）。利用枠は、2 つを太い横棒で出す画面（`--theme pace`。2026-11-11 から上が Fable の週次・下が週次、見出しは「Claude Code Ultra」。`claude_usage_display/pace.py`。寸法は 1280×720 のピクセルで持ち、3.5 インチでは高さの比で縮める）もある（2026-11-03 ユーザーが見本から選び、2027-01-03 まで動かしていた。`docs/handover.md` §4-24）
- **2027-01-03 から、5.2 インチは利用枠の画面、3.5 インチの 1 台目（USB の位置 `0x00120000`）はサーバーの状態の画面**（ユーザーの指示。2026-11-03 からはその逆だった。`docs/handover.md` §4-45・§4-25）。サーバーの状態の画面の 5.2 インチの配置は `monitor_screen.LANDSCAPE_LARGE`（2026-11-21 から、この Mac の状態の画面と同じリング 4 つの 2×2 を横幅いっぱいに広げたもの。名前の下は「使用量/容量」と小さいしきい値。3.5 インチの寸法で書き、描くときに 2.25 倍する。`docs/handover.md` §4-37）。それまでの「リング横 1 列＋件数の行」は `LANDSCAPE_LARGE_COUNTERS` に残してある（§4-26）。件数（5xx・PHP エラー）は画面には出さないが、`monitor.toml` の `[[counters]]` を読み続け、5 分間の合計が `alert_at` 以上なら画面全体を赤にする。名前の下の容量は `monitor.toml` の `capacity_gb`・`note` に書く（サーバーから読めないので、プランやディスクを変えたら書き直す）
- 画面の色は、送る前に RGB565 へ落ちる。中間の灰色は緑に寄るので、新しい灰色を足すときは RGB565 でそのまま表せる値にする（`tests/test_gauge.py` の `test_card_color_survives_rgb565`）
- 13 ピクセル以下になりうる文字は `render.SMALL_WEIGHT`（W4）で書く。ヒラギノ角ゴシック W3 は 12・13 ピクセルで「4」の横棒が消える（`tests/test_render.py` の `test_small_weight_keeps_crossbar_of_four`、`docs/handover.md` §4-8）
- README の画像（`docs/images/`）は `preview --demo` で作る。実際の利用枠が写った画像は commit しない
- 自動起動のひな形は `launchd/`、登録・解除は `scripts/` にある
