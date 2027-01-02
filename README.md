# claude-usage-display

Claude Code の利用枠 3 つ（**5 時間・週次・Fable 週次**）を、Mac に USB でつないだ 3.5 インチのディスプレイにメーターで常時表示します。

![ゲージ型の画面（見本の値）](docs/images/gauge.png)

- 画面は 480×320 の横向きです（5.2 インチの 1280×720 にも出せます。「対応機種」を参照）。カード 3 枚に、円形のゲージで使用率を、その下にリセット時刻（日本時間）とリセットまでの残り時間を出します
- ゲージの色は使用率で変わります。80% 未満は青、80% 以上はオレンジ、90% 以上は赤です
- 利用枠は 5 分ごとに取得し、画面は 1 分ごとに描き直します（残り時間の表示を進めるため）
- 取得に失敗したときは、前回の値を残したまま、上端の見出しの位置に理由をオレンジで、右にその値を取得した時刻（「16:50 時点」。今日でなければ「12/22 16:50 時点」）を出します
- まだ値が無いときは、ゲージを灰色にして「--」を出します

5.2 インチでは、Google の Antigravity の Gemini の枠（5 時間・週）も下の段に出せます（「Antigravity の Gemini の枠も出す」を参照）。Codex・Claude・Antigravity の週の枠を 3 つ並べる画面もあります（`--theme agents`。「画面のデザイン」を参照）。

最初に作った横棒の画面も `--theme classic` で使えます。

![横棒の画面（見本の値）](docs/images/classic.png)

どちらの画面も `preview --demo` で画像として作れます（「使い方」を参照）。

## 規約上の位置づけ（使う前に読んでください）

このツールは、Anthropic とは関係の無い非公式のツールです。

**既定（`--source cli`）では、ログイン用のトークンを読みません。**利用枠は、その Mac に入っている Claude Code 自身のコマンド `claude -p "/usage"` を 5 分ごとに実行して読みます（2026-12-27 から）。認証も通信も Claude Code が行い、モデルは呼ばれません（費用 0）。

- Claude Code の [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) は、改変していない Claude Code に、本人が自分のサブスクリプションでログインすることを妨げないとしています。`-p` は、スクリプトから使うために公開されている機能です（[Run Claude Code programmatically](https://code.claude.com/docs/en/headless)）
- 5 分ごとに `/usage` を読む使い方を、名指しで認める記載は見つかりませんでした。`/usage` の文の形も約束されていないため、Claude Code の更新で読めなくなることがあります

**`--source api` は、規約の文言に当てはまる方式です。**2026-12-27 までの既定で、比べるために残しています。公開文書に載っていない API（`GET https://api.anthropic.com/api/oauth/usage`）を、Keychain にある Claude Code のログイン用のトークンで、Claude Code ではないプログラムから直接呼びます。

- [Consumer Terms of Service](https://www.anthropic.com/legal/consumer-terms)（Free・Pro・Max に適用。2025-10-08 発効）の §3「Use of our Services」は、API キーを使う場合と明示の許可がある場合を除き、ボットやスクリプトなどの自動の手段でサービスにアクセスすることを禁じています（"Except when you are accessing our Services via an Anthropic API Key or where we otherwise explicitly permit it, to access the Services through automated or non-human means, whether through a bot, script, or otherwise."）。`--source api` は、ログイン用のトークンを使い、スクリプトから 5 分ごとに API を呼びます
- Claude Code の [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) の「Authentication and credential use」は、ログイン用の認証（OAuth）を、Claude Code と Anthropic 純正のアプリを普通に使うためのものとしています。そのうえで、第三者の開発者が Free・Pro・Max の資格情報を使ってリクエストを送ることを認めていません
- 違反と判断された場合について、Consumer Terms の §12「General terms」の Termination は、Anthropic が予告なく利用を停止または解約できること、違反による解約ではサブスクリプションの返金が無いことを定めています

`--source api` と同じ方式のツールは、ほかにもあります。それらの利用者がアカウントを止められたという申告は、2026-12-27 に調べた範囲で 3 件ありました（[2026 年 2 月の報道](https://winbuzzer.com/2026/02/19/anthropic-bans-claude-subscription-oauth-in-third-party-apps-xcxwbn/)、[CodexBar の issue](https://github.com/steipete/CodexBar/issues/2366)、[Orca の issue](https://github.com/stablyai/orca/issues/21583)）。どれも、利用枠の取得が理由だとは確かめられていません（Orca の件の通知は、対応国の方針を理由に挙げ、異議申し立ての後に戻っています）。取得の間隔を長くしても、この方式が規約の文言に当てはまることは変わりません。

## きっかけ（元の記事）

nuits_jp（NAKAMURA Atsushi）さんの X の記事「[AI専用ダッシュボードの作り方](https://x.com/nuits_jp/status/2106686059509883050)」（2026-10-04）を読んで作りました。

記事は、TURZX（Turing Smart Screen）の USB ディスプレイに、Claude Code・Cursor・Codex・Gemini などのトークン消費量や利用枠の残量を常時表示する「[Token Dashboard](https://github.com/nuitsjp/token-dashboard)」の作り方を紹介しています。HDMI でつなぐサブモニターと違い、ほかのウィンドウを隠さず、ほかのウィンドウに隠されることもない、という点が利点として挙げられています。

## Mac で動かすまでの経緯

作った経緯と、実機で分かったことは、記事「[Claude Codeの利用枠を3.5インチ外部モニターに出力した](https://studioc.co.jp/tech/claude-code-usage-on-mac-usb-display/)」（株式会社studio C の技術ブログ、2026-10-09）にまとめています。

記事の Token Dashboard（`nuitsjp/token-dashboard`、MIT、Go）は Windows 用で、Mac では使えません。同リポジトリの `docs/project.md` は、動作環境を Windows 11（x64）と TURZX 9.2 インチに限り、「Windows 以外の OS」と「TURZX 9.2インチ以外の機種」を対象外と明記しています。配布物も Windows 用のインストーラー（v0.1.6 では `token-monitor-turzx-0.1.6-amd64-setup.exe`）だけです。そこで、Mac で動く版を別に作りました。

| 項目 | Token Dashboard | このリポジトリ |
|---|---|---|
| OS | Windows 11（x64） | macOS |
| ディスプレイ | TURZX 9.2 インチ（1920×462、USB `1CBE:0092`） | Turing Smart Screen 3.5 インチ rev A（480×320、USB `1a86:5722`） |
| 送り方 | WinUSB で USB バルク転送。512 バイトのヘッダー（先頭 504 バイトを DES-CBC で暗号化）と JPEG・PNG の画像 | libusb で USB バルク転送。6 バイトのコマンドと RGB565 の画素 |
| 表示するもの | 複数の AI ツールのトークン数・推定コストと利用枠 | Claude Code の利用枠 3 つ（5 時間・週次・Fable 週次） |
| 利用枠の取得 | 同梱の tokscale で手元から取得するか、Token Monitor の Hub から受け取る | tokscale と同じ API を直接呼ぶ |
| 言語・配布 | Go、Windows 用インストーラー | Python、ソースのまま |

作るときに、次の 4 つを解決しました。

1. **ディスプレイの通信方式が違う。**このリポジトリでは 3.5 インチ（rev A）を使います。3.5 インチは 9.2 インチと通信方式がまったく違い、暗号化したヘッダーも画像ファイルも使いません。6 バイトのコマンドを送り、続けて画素を RGB565 のまま流します。Token Dashboard の送信部（`internal/turzx`）は使えないため、rev A の仕様を [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python) から読み取り、送信部を Python で書きました
2. **macOS では画像が崩れる。**turing-smart-screen-python 自身も、macOS では画像が崩れる問題を抱えています（[issue #7](https://github.com/mathoudebine/turing-smart-screen-python/issues/7)、2022 年 2 月から open）。issue #7 で報告された原因に従い、シリアルポートを使わずに libusb で USB 転送を直接組み立てて送ることで回避しました（「仕組み」を参照）
3. **利用枠をどこから取るか。**Token Dashboard は、手元の利用枠を同梱の [tokscale](https://github.com/junhoyeo/tokscale) で取得しています。このリポジトリは、Claude Code 自身のコマンド（`claude -p "/usage"`）で読みます（2026-12-27 までは、tokscale と同じ API を直接呼んでいました）。tokscale には以前、アクセストークンを更新してログイン情報に書き戻した結果、Claude Code のログインが切れる不具合がありました（[#1001](https://github.com/junhoyeo/tokscale/issues/1001)、修正済み）。同じことが起きないよう、このリポジトリはログイン情報を書き換えません
4. **GPL のコードを持ち込まない。**turing-smart-screen-python と、issue #7 で示された macOS 用の実装は、どちらも GPL-3.0-or-later です（各ファイルの `SPDX-License-Identifier`）。コードは流用せず、コマンド番号・バイトの並び・転送の規則といった仕様だけを使って書いています

いまの状態: 2026-10-09 にディスプレイが届き、Mac mini（M4、macOS 27.0.1）で表示と自動起動まで確かめました。2026-12-25 の時点では、3.5 インチ 2 台と 5.2 インチ 1 台を同時に動かしています。3.5 インチの 1 画面（307,200 バイト）の転送には約 1.9 秒かかり、速さを決めているのはディスプレイ側の受け取りです。そこで、変わった区画だけを送ります（時刻だけなら約 0.03 秒）。

## 画面のデザイン

ゲージ型は、Apple のウィジェット（バッテリー）とアクティビティのリングを手本にしています。

- 色は Apple の [Human Interface Guidelines の Color](https://developer.apple.com/design/human-interface-guidelines/color) にあるダークモードのシステムカラー（Blue・Orange・Red・Gray）です。カードの面だけは、RGB565 で緑に寄らない無彩色に置き換えています
- 文字の大きさは、[Human Interface Guidelines の Typography](https://developer.apple.com/design/human-interface-guidelines/typography) にある iOS の既定の文字スタイル（Title 1 28・Subhead 15・Footnote 13・Caption 1 12）の pt を、そのままピクセルで使っています。このディスプレイは [iPhone 3GS](https://support.apple.com/kb/SP565) と同じ 3.5 インチ・480×320 なので、iPhone で見る文字とほぼ同じ大きさになります
- 数字は SF Pro Rounded、日本語はヒラギノ角ゴシックです。どちらも macOS に入っているフォントを使います
- 図形は 4 倍の大きさで描いてから縮め、縁を滑らかにしています。文字は縮めるとかすれるため、縮めた後に書いています
- 5.2 インチ（1280×720）では、寸法と文字の大きさをすべて高さの比の 2.25 倍にし、増えた横幅はカードの幅に回します。そのうえで、カードの余白が大きかったので、カードの中身（リング・数字・文字）をさらに 1.2 倍にしています。見出しの右の時刻は、サーバーの状態の画面（縦置き）と同じく、名前とほぼ同じ大きさです。リセットまでの残り時間（「あと…」）は、「リセット」の見出し（灰色の 32 ピクセル）より大きい白の 38 ピクセルです。リングの中は % を省き、数字だけを大きく（108 ピクセル）出しています。どちらも、離れた所から読みやすくするためです。リングの弧の青は、5.2 インチのパネルでは 3.5 インチと同じ値だと暗く見えたので、緑を減らした濃い青（`(0, 105, 255)`）にしています。また、カードの面の薄い灰色で、黒地の 3.5 インチと色が違って見えたので、5.2 インチではカードの面を描かず、黒地に薄い縦の区切り線で 3 つに分けています（サーバーの状態の画面と同じ作り）。カードが無くなって下の隙間が目立ったので、リングを 1.15 倍にし、「あと…」を日時に寄せています。5.2 インチは約 282 ppi なので、文字は 3.5 インチより約 1.3 倍大きく見えます。表示部の高さも約 1.27 倍になるので、縦の配分は 3.5 インチと同じです

![5.2 インチのゲージ型の画面（見本の値）](docs/images/gauge-1280x720.png)

利用枠の 2 つだけを太い横棒で出す画面（`--theme pace`）にもできます。5.2 インチ向けに作り、3.5 インチでは高さの比で縮めて描きます。

- 上の段が Fable の週次、下の段が全モデルの週次です（Ultra には 5 時間の枠が無く、Fable の週次の枠があるため。どの枠をどの段に出すかは `pace.ORDER`）。見出しは「Claude Code Ultra」です（`pace.TITLE`）。2 本の棒は同じ幅・同じ左端なので、棒の端の位置で 2 つを比べられます。名前は棒の真上の左、数字は右上に、同じ高さの線に載せて出します。下の行は左にリセットの日時、右に残り時間です
- Apple の Human Interface Guidelines の [Gauges](https://developer.apple.com/design/human-interface-guidelines/gauges)（直線の容量ゲージ）を手本にしました

![Fable の週次と週次の 2 つを出す 5.2 インチの画面（見本の値）](docs/images/pace-1280x720.png)

Codex・Claude・Antigravity の週の枠を、3 つのリングで並べる画面（`--theme agents`）にもできます。この Mac では、5.2 インチをこの画面にしています。

![Codex・Claude・Antigravity の週の枠を並べる 5.2 インチの画面（見本の値）](docs/images/agents-1280x720.png)

- 色はほかの画面と同じで、80% 以上はオレンジ、90% 以上は赤です
- `--icons` のフォルダに `claude.png`・`codex.png`・`antigravity.png` があれば、名前の左に出します
- Codex の枠は、Codex のコマンド（`codex app-server`）の [`account/rateLimits/read`](https://developers.openai.com/codex/app-server) で読みます。会話を始めないので、枠は使いません。このプログラムは OpenAI の API を直接呼ばず、Codex のログイン情報も読みません。コマンドは、PATH・Homebrew・ChatGPT のアプリの中の順に探します（`--codex` で指定できます）
- Codex の枠の長さは契約で変わります。ChatGPT Plus は 5 時間と週で、画面には週を出します。無料のプランは 30 日の枠だけだったので、名前の右に「月間」と出します（週の枠のときは何も添えません）（2027-01-03、codex-cli 0.180.0-alpha.5.1 で確認）。Plus の枠は [ChatGPT と共通](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits)です。**5 時間の枠を使い切って止まっていても、この画面では分かりません**
- Antigravity は Gemini のモデルのグループの週の枠です（次の「Antigravity の Gemini の枠も出す」の注意が、そのまま当てはまります）
- 右上の時刻は、Claude の値が取れた時刻です。Codex は Claude と同じ間隔（`--interval`）、Antigravity は `--gemini-interval` の間隔で取ります
- どれかの取得に失敗したら、60 秒後に 1 度取り直します。それでも失敗したら、見出しに「Codex: ログインしていません」のように出し、前回の値は残します

## 対応機種

| 項目 | 内容 |
|---|---|
| ディスプレイ | Turing Smart Screen 3.5 インチ（rev A）。USB の ID が `1a86:5722`、シリアル番号が `USB35INCHIPSV2` のもの |
| ディスプレイ | TURZX 5.2 インチ（1280×720、USB の ID が `1cbe:0050`）。2026-10-15 に実機（Mac mini M4、macOS 27.0.1、USB ハブ経由）で確かめました。ゲージ型は 1280×720 で描きます。横棒の画面（`--theme classic`）は 480×320 だけなので、縦横比を保って拡大し、黒地の中央に出します |
| Mac | macOS。Homebrew が使えること |
| Claude Code | Claude のサブスクリプション（Pro・Max）でログインしていること。動作を確かめたのは Max（5x）です |

同じ 3.5 インチでも、XuanFang の rev B は USB の ID が同じ `1a86:5722` で、シリアル番号（`2017-2-25`）だけが違います。rev B は通信方式（命令の形、画素のバイト順など）が違い、このプログラムは rev A の通信方式だけを実装しているため、そのままでは動きません。Turing の 2.1・2.8・5・8 インチ（rev C）や、Kipye の 3.5 インチ（rev D）は USB の ID から違い、これも動きません（機種の区分は turing-smart-screen-python の `library/lcd/lcd_comm_rev_*.py` によります）。

USB の ID とシリアル番号は、つないだ状態で次のコマンドで確かめられます（`USB Vendor ID: 0x1a86`、`USB Product ID: 0x5722`、`Serial Number: USB35INCHIPSV2` が出れば対象です）。

```
system_profiler SPUSBHostDataType | grep -B8 -A2 'USB Product ID: 0x5722'
```

macOS 27 には `SPUSBDataType` がありません。`SPUSBHostDataType` を使います。

5.2 インチと 3.5 インチの両方がつながっているときは、5.2 インチを使います。

## 準備

```
brew install python libusb
git clone https://github.com/studioc-co-jp/claude-usage-display.git
cd claude-usage-display
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

確認:

```
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m claude_usage_display preview -o preview.png
```

`preview.png` に今の利用枠が描かれていれば、利用枠の取得はできています。

## 使い方

```
.venv/bin/python -m claude_usage_display preview -o preview.png    # 今の値で画像だけ作る（ディスプレイ不要）
.venv/bin/python -m claude_usage_display preview --demo -o demo.png # API を呼ばず見本の値で描く
.venv/bin/python -m claude_usage_display preview --demo --size 1280x720 -o demo.png  # 5.2 インチの大きさで描く
.venv/bin/python -m claude_usage_display probe                     # ディスプレイの USB 情報と、インターフェースを確保できるか
.venv/bin/python -m claude_usage_display test-pattern              # 向きと色の確認画面（左上が赤で「左上」）
.venv/bin/python -m claude_usage_display run                       # 常駐して表示し続ける（Ctrl+C で終了）
.venv/bin/python -m claude_usage_display monitor                   # サーバーの状態の画面（「サーバーの状態の画面」を参照）
.venv/bin/python -m claude_usage_display local                     # この Mac の状態の画面（「この Mac の状態の画面」を参照）
```

オプション:

| オプション | 使えるコマンド | 既定 | 内容 |
|---|---|---|---|
| `--theme gauge\|classic\|pace` | `preview`・`run` | `gauge` | 画面のデザイン。`classic` は横棒の画面、`pace` は利用枠の 2 つを太い横棒で出す画面、`agents` は Codex・Claude・Antigravity の週の枠を並べる画面 |
| `--model 名前` | `preview`・`run` | `Fable` | モデル別の週次上限を出すモデル |
| `--device auto\|3.5\|5.2` | `test-pattern`・`run`・`monitor` | `auto` | 使うディスプレイ。`auto` は 5.2 インチを先に探す |
| `--brightness N` | `test-pattern`・`run`・`monitor`・`local` | 30 | 明るさ（0〜100） |
| `--flip` | `test-pattern`・`run`・`monitor`・`local` | なし | 上下を反転する。ケーブルの向きに合わせて付ける |
| `--interval 秒` | `run`・`monitor`・`local` | 300（`run`）・60 | 値を取得する間隔（60 以上） |
| `--source cli\|api` | `preview`・`run` | `cli` | 利用枠の値の取り方。`cli` は Claude Code の `claude -p "/usage"`、`api` はログイン用のトークンで API を直接呼ぶ（「規約上の位置づけ」を読んでから使う） |
| `--save-png パス` | `run` | なし | ディスプレイへ送った画像を、このパスにも保存する（確認用） |
| `--gemini` | `preview`・`run` | なし | Antigravity の Gemini の枠も下の段に出す（ゲージ型だけ） |
| `--gemini-interval 秒` | `run` | 900 | Gemini の枠を取得する間隔（300 以上） |
| `--agy パス` | `preview`・`run` | 自動 | Antigravity の CLI（`agy`）の場所。既定は PATH と `/opt/homebrew/bin`・`/usr/local/bin` から探す |
| `--codex パス` | `preview`・`run` | 自動 | Codex の CLI（`codex`）の場所。`--theme agents` で使う。既定は PATH・Homebrew・ChatGPT のアプリの中から探す |
| `--icons フォルダ` | `preview`・`run` | なし | 画面に出すアイコン（`claude.png`・`codex.png`・`antigravity.png`・`gemini.png`）を置いたフォルダ（`classic` では出さない） |
| `--away-minutes 分` | `run`・`monitor`・`local` | 10 | キーボード・マウスをこの分数触らなければ消灯する（焼き付き対策。0 で消灯しない。「席を離れている間の消灯」を参照） |
| `--location 位置` | `test-pattern`・`run`・`monitor`・`local` | なし | 3.5 インチを USB の位置で選ぶ（`probe` が出す「位置 0x…」）。同じ 3.5 インチを 2 台つなぐときに使う（「この Mac の状態の画面」を参照） |

モデル別の週次上限は、既定で Fable のものを出します。別のモデルの上限を出すときは、`--model` を付けます（例: `.venv/bin/python -m claude_usage_display run --model Opus`。自動起動なら `scripts/install-launch-agent.sh --model Opus`）。その上限が無いプランでは、値の代わりに「--」（横棒の画面では「—」）が出ます。

初めてつないだときは、`probe` → `test-pattern` → `run` の順に試してください。5.2 インチでは、`test-pattern` が、送った命令ごとの応答（先頭 16 バイト）も表示します。自動起動を登録している場合は、先に `scripts/uninstall-launch-agent.sh` で止めます。2 つのプロセスが同じディスプレイへ書くと、パネルが画素を数え違えて画面が崩れるためです。

## 自動起動

ログインしたときに `run` を起動し、止まったら起動し直すように、launchd に登録します。

```
scripts/install-launch-agent.sh            # 登録（既定のオプションで起動）
scripts/install-launch-agent.sh --flip     # run に渡すオプションを付けて登録
scripts/install-launch-agent.sh --theme classic  # 横棒の画面で登録
scripts/uninstall-launch-agent.sh          # 解除
```

- 登録すると `~/Library/LaunchAgents/jp.co.studioc.claude-usage-display.plist` ができます。ひな形は `launchd/jp.co.studioc.claude-usage-display.plist` です
- ログは `~/Library/Logs/claude-usage-display.log` に出ます。接続・切断や取得の失敗など、状態が変わったときだけ書くため、ほとんど増えません
- ディスプレイがつながっていないあいだは、10 秒ごとに接続を確かめるだけで、利用枠は取得しません。ディスプレイが届く前に登録しておいても負荷はありません
- オプションを変えるときは、`install-launch-agent.sh` を新しいオプションで実行し直します（登録し直します）
- リポジトリの場所を移したときも、移した先で `install-launch-agent.sh` を実行し直します
- `install-launch-agent.sh --help`（`--monitor --help` なども）は、オプションの説明を出すだけで、登録は変えません。登録せずに作られる plist を見るときは、`DRY_RUN=1 scripts/install-launch-agent.sh …` と実行します

状態の確認:

```
launchctl print gui/$(id -u)/jp.co.studioc.claude-usage-display | grep -E "^$(printf '\t')(state|pid|last exit code) ="
tail -f ~/Library/Logs/claude-usage-display.log
```

## 席を離れている間の消灯（焼き付き対策）

キーボードとマウスを 10 分触らないと、ディスプレイを消します（`--away-minutes` で分数を変えられます。0 で消しません）。触ると、1 秒ほどで点き直します（3.5 インチは、続けて約 2 秒で最新の表示になります）。

- 3.5 インチは画面を消す命令（`SCREEN_OFF`）で、5.2 インチは黒一色の画像と明るさ 0 で消します。5.2 インチは、黒の JPEG では前の PNG に隠れて消えません（「仕組み」を参照）
- 利用枠の画面は、消えている間は利用枠を取得しません。点き直したときに取得し直します
- サーバーの状態の画面は、消えている間も取得を続け、画面全体が赤になる異常のときは点けて赤を出します。席に戻ったときに異常に気付けるようにするためです
- 常駐が終わるとき（解除・登録のやり直し・`launchctl kickstart -k` での起動し直し）も、画面を消してから終わります。常駐が止まったまま、最後の画面が点き続けないようにするためです。強制終了（SIGKILL）や異常終了のときは消えません
- 触らない時間は、macOS の IOKit の `HIDIdleTime`（キーボード・マウスを最後に触ってからの時間。`ioreg -c IOHIDSystem` で見える値）を直接読みます。Mac の画面が消えたかどうかでは判定しません。CoreGraphics（`CGDisplayIsAsleep`）で問い合わせる方法は WindowServer に接続することになり、試した直後に Mac がフリーズしたためです（原因はセキュリティソフトと macOS の `trustd` の行き詰まりで、問い合わせとの関係は確定しませんでした）。Mac の画面が消えるまでの時間（`pmset -g` の `displaysleep`）に合わせておけば、ほぼ同じ時に消えます（既定の 10 分は、作者の Mac の設定に合わせたもの）
- [token-dashboard](https://github.com/nuitsjp/token-dashboard) の焼き付き対策（2026-10-12 の PR #42）を参考にしました。token-dashboard は、席を離れている間の消灯に加えて、画像全体を 3 分ごとに縦横 4 ピクセルの範囲でずらします。このプログラムはずらしを入れていません。液晶の残像は、同じ表示を長く続けると液晶の中にイオンがたまって直流の電圧が残るために起き、使わないときに消すかスクリーンセーバーを使うのが対策として挙げられている（[Apple](https://support.apple.com/en-hk/100952)、[Orient Display](https://www.orientdisplay.com/?p=414321)）一方で、4 ピクセルずらしても表示が変わるのは色の境目から 4 ピクセル以内の画素だけで、黒地やリングの内側はそのまま光り続けるためです。ずらすと、画面の端との余白も ±4 ピクセル変わります

## Antigravity の Gemini の枠も出す

`--gemini` を付けると、上の段に Claude Code の 3 枚、下の段に Antigravity の Gemini の枠（5 時間・週）の 2 枚を出します。

下の段の見出しは、値の出どころの「Antigravity」です。カードの名前は「Gemini 5時間」「Gemini 週次」です。Antigravity の Gemini のモデルの枠で、Gemini アプリや Gemini CLI の枠ではありません（Gemini CLI の上限は、[Quota and pricing](https://github.com/google-gemini/gemini-cli/blob/main/docs/resources/quota-and-pricing.md) に 1 日の回数で書かれています）。

![Antigravity の Gemini の枠を足した 5.2 インチの画面（見本の値）](docs/images/gauge-gemini-1280x720.png)

```
.venv/bin/python -m claude_usage_display preview --demo --gemini --size 1280x720 -o demo.png  # 見本の値で描く
scripts/install-launch-agent.sh --device 5.2 --gemini            # 常駐に登録する
```

- Antigravity の CLI（`agy` 1.1.11 以上）を入れ、ログインしておきます。値は `agy -p /usage --output-format json` で読みます。`-p` は `agy` の、対話をせずに 1 回だけ実行するモードです。このプログラムは Google の API を直接呼ばず、Antigravity のログイン情報も読みません
- `/usage` は、Gemini のモデルのグループと、Claude・GPT のモデルのグループのそれぞれに、5 時間と週の枠を返します。画面に出すのは Gemini のグループです
- `/usage` に画像生成の枠はありません。Antigravity で画像を作るときの上限（週ごと）は、この画面では分かりません（2026-10-13、agy 1.3.1 で確認）
- まだ始まっていない枠のリセット時刻は「--」にします。`/usage` は、その枠のリセット時刻を「取得した時刻＋枠の長さ」で返すため、取得のたびに先へずれます（agy 1.3.1 で確認）。始まっている枠は、使用 0% でも動かない時刻を返すので（agy 1.6.4 で確認）、その時刻を出します
- `agy` 1.1.11 より古い版は、`/usage` を命令ではなくプロンプトとして扱い、枠を使ってしまいます。版が古いときは取得しません。また、応答が会話として扱われた形（`num_turns` が 1 以上など）だったときは、起動し直すまで取得をやめます
- `agy` は実行するたびに言語サーバーを起動するため、1 回に約 6 秒かかります。そのため、取得は既定で 15 分ごとにしています（`--gemini-interval`）
- 実行するたびに、Antigravity のフォルダ（`~/.gemini/antigravity-cli/implicit/`）に 450 バイトほどのファイルが 1 つ増えます（agy 1.3.1 で確認）。15 分ごとなら 1 日に 96 個（約 43 KB）です
- `agy` のログは `~/Library/Application Support/claude-usage-display/agy/agy.log` に出します（直近の 1 回分だけ残す）。`agy` の既定のログのフォルダには書きません
- ディスプレイがつながっていないあいだは、`agy` も実行しません

### アイコン

`--icons フォルダ` を付けると、見出しの名前の左に、そのフォルダの `claude.png` と `gemini.png` を出します（無いほうは出しません）。アイコンは、フォルダの中身が変わると読み直します。フォルダが無いときは、アイコンなしで描き、ログに警告「アイコンのフォルダがありません…」を残します。

**ロゴの画像はこのリポジトリに入れていません。**Anthropic の [Trademark Guidelines](https://www.anthropic.com/legal/trademark-guidelines)（2024-08-01 発効）は、ロゴなどの商標を、Anthropic が許可し事前に承認した資料でだけ使えるとし、色・比率などの改変も認めていません。Google の [商標の指針](https://partnermarketinghub.withgoogle.com/brands/google/trademarks-and-terms/trademark-guidelines-for-proper-usage/) も、Google が承認した素材だけを使うこと、製品のアイコンをまねないことを求めています。どちらにも、個人で使う場合の例外は書かれていません。アイコンを使うときは画像を自分で用意し、手元のディスプレイに出すだけにしてください。ロゴの写った画面の写真や画像を公開するときは、各社の指針に従ってください。README の画像は `--icons` を付けずに作っています。

同じフォルダに `reset.png`（白一色・背景透明）を置くと、2 つを太い横棒で出す画面（`--theme pace`）で、「リセット」の文字の代わりにその記号を時刻の左に出します（無ければ文字のまま）。この Mac では、macOS に内蔵の SF Symbols の `arrow.counterclockwise` を書き出して使っています。**この画像もリポジトリに入れていません。**Xcode and Apple SDKs Agreement の 2.10「System-Provided Images」は、SF Symbols などを、Apple の製品のそのシステムで動くアプリを作る目的にだけ使用を許しているためです。

## サーバーの状態の画面（monitor）

利用枠とは別に、AWS の CloudWatch の値（CPU・メモリ・ディスク・スワップなど 4 つ）と、外形・死活監視の判定を、3.5 インチに 1 分ごとに出す画面です。2 台のディスプレイを同じ Mac につなぎ、利用枠は 5.2 インチ、サーバーの状態は 3.5 インチ、のように使い分けます。

![サーバーの状態の画面（見本の値・正常）](docs/images/monitor-normal.png)

- 2×2 に、リングを並べ、数字をリングの中に出します。名前としきい値はリングの右です。横置きは、離れた所から読みやすいよう、リングの中の % を省いて数字を大きくしています。リングの色は、しきい値の 15 ポイント手前からオレンジ、しきい値以上で赤です
- **異常のときは画面全体を明るい赤にします。**対象は、値がしきい値以上のまま続いたとき（`period` 秒ごとの平均で `datapoints` 回。CloudWatch のアラームと同じ値を書けば、アラームと同じ条件になります）、値が 10 分を過ぎても届かないとき（`period` が長いときは 3 周期。CloudWatch に値が載るまでの遅れでは赤にしません）、監視が「サイトの障害」と判定したとき、監視の状態ファイルが 5 分以上更新されないとき、件数のメトリクス（設定の `[[counters]]`。5xx や PHP のエラーの件数）の直近 5 分間の合計が `alert_at` 以上のときです。赤い地では、異常の項目を白ではっきり、ほかを薄く出し、見出しの中央に最初の異常を出します。赤の間に取得が失敗しているときは、`large_alerts` を付けていれば、異常の下に「14:05 時点・通信できません」のように、いつの時点の異常かと失敗の理由を出します
- 1 回だけしきい値を超えた山では、画面は赤にせず、リングだけを赤にします。直近 1 分で赤にしていたときは、cron やデプロイの 1〜4 分の山でも画面全体が赤になり、使っているサーバーの過去 14 日の値では、アラームの条件に当たる 2 回に対して 14 回赤になっていました（2026-10-11 に直した）
- 赤の帯には、気付くべき順の先頭を出し、残りは「ほか N 件」にします。サイトの障害は、停止（`http`）を証明書（`tls`）より先に、同じ種類の中では新しい順に並べます。取得に失敗している間は、理由の下に、いつの値かを「14:05 時点」と出します（`large_alerts` のとき。それ以外は右上に出ます）
- ジョブの障害など、サイトそのものではない監視の障害は、地を黒のまま、見出しにオレンジで出します。1 件なら名前と理由の最初の文（例「見本の設定: 設定ファイルが見本と違う」）、複数なら件数と先頭の名前（例「ジョブ障害 2 件（nightly-backup ほか）」）です。名前は状態ファイルの項目の `name`（`state.names` に書けばそちらが優先）で、20 文字を超えたら切ります
- **解決を待つしかない障害は「確認済み」にして、その障害が続く間だけ画面から外せます**（サイトの障害も同じ）。出し続けると、同じ監視で起きた別の失敗では表示が変わらず、ほかの障害が増えても見落としやすくなるためです。`monitor --incidents` が、いまの障害を `monitor.toml` に書き写す形（監視の ID と、障害が始まった時刻）で出すので、外すものの行を `[state.acknowledged]` に写し、常駐を再起動します（`launchctl kickstart -k gui/$(id -u)/jp.co.studioc.claude-usage-display.monitor`）。成功に戻ってから再び失敗すると、始まった時刻が変わるので、また画面に出ます。もう続いていない行は、`monitor --incidents` が「行を消してかまいません」と出します
- この Mac から AWS に届かないときは、見出しにオレンジで理由を出し、前回の値を残します（サイトの異常と区別するため、赤にはしません）
- 見出しの名前の左に、サイトのロゴを出せます。`monitor.toml` の `logo` に PNG のパスを書きます。20 ピクセル角の枠に、縦横比を保って縮めて出します。地は黒、異常のときは赤になるので、白一色・背景透明の画像にすると、どちらでも見えます。画像が無いときは、常駐を止めずにロゴなしで描き、ログに警告「ロゴの画像がありません（ロゴなしで描きます）…」を残します。画像を戻すと、次の取得（1 分以内）でロゴが出て、ログに「ロゴの画像が戻りました…」が残ります。自動起動の登録のときに画像が無いときは、パスの書き間違いとして、登録する前に止めます

![異常のとき（見本の値）](docs/images/monitor-alert.png)

縦に置くときは `--portrait` を付けます（320×480。名前の下にリング、リングの中に数字）。天地が逆に見えるときは `--flip` も付けます。置き方に合う向きは、`test-pattern --portrait --device 3.5`（と `--flip`）で確かめます。

![縦置き（見本の値）](docs/images/monitor-portrait.png)

5.2 インチ（1280×720）につなぐと、横置きと同じ 2×2 を、横幅いっぱいに広げて描きます（`monitor --device 5.2`。縦置きは 3.5 インチだけです）。この Mac では、いちばん大切な画面なので、いちばん大きい 5.2 インチに出しています。`--preview` に `--device 5.2` を付けると、この大きさで画像を作ります。

- リングは、縦に入る上限まで大きくします（外径 270 ピクセル）
- 名前の下には、設定の `note`（決まった文言。例「2 vCPU」）か、`capacity_gb`（容量）から求めた「使用量/容量」（例「1.8/3.7 GB」）を出し、その下に一段小さくしきい値を出します。CloudWatch のエージェントは割合しか送らないので、使用量は割合 × 容量で求めます。容量はサーバーから読まないので、プランやディスクの大きさを変えたら書き直します。どちらも書かない項目は、しきい値だけを出します
- 設定の `[[counters]]`（5xx・PHP のエラーの件数）は、画面には出しません。読み続け、5 分間の合計が `alert_at` 以上なら、画面全体を赤にして帯に「5xx エラー 11 件（5 分間）」のように出します。2026-11-03〜11-21 は、リングを横 1 列にし、その下に直近 24 時間の件数と 1 時間ごとの棒グラフを出していました（`monitor_screen.LANDSCAPE_LARGE_COUNTERS` に残してあります）

![5.2 インチのサーバーの状態の画面（見本の値）](docs/images/monitor-1280x720.png)

### 準備

1. 読み取り専用の IAM ユーザーを作る。与える権限は `cloudwatch:GetMetricStatistics` と、監視の状態ファイルだけの `s3:GetObject` の 2 つです
2. その鍵を Keychain に置く。サービス名は任意で、アカウント名をアクセスキー ID、パスワードをシークレットにします。値をコマンドの引数に載せないよう、ターミナルで `security -i` を起動し、出てきた `security>` に `add-generic-password -s サービス名 -a アクセスキーID -w シークレット` を入力します（終わりは Ctrl+D）
3. `monitor.example.toml` を `monitor.toml` に写し、リージョン・Keychain のサービス名・メトリクス（4 つ）・しきい値・赤にする条件（`period`・`datapoints`）・状態ファイルを書く。`monitor.toml` は git に入れません（`.gitignore`）
4. 画像で確かめる: `.venv/bin/python -m claude_usage_display monitor --preview monitor.png`（見本の値は `--demo normal|alert|jobs`）
5. 常駐させる: `scripts/install-launch-agent.sh --monitor --device 3.5`（縦置きなら `--portrait` も）（解除は `scripts/uninstall-launch-agent.sh --monitor`。ログは `~/Library/Logs/claude-usage-display-monitor.log`）

- 値は `GetMetricStatistics` で読みます。CloudWatch の API は月 100 万リクエストまで無料で（`GetMetricData` は対象外のため使いません）、1 分ごとに 4 つ読むと月に約 17 万、`[[counters]]` を 2 つ足すと約 26 万リクエストです（CloudWatch の料金ページ「Free Tier」）。続けて超えた回数は、1 回の呼び出しで読む範囲（`period` ×（`datapoints` ＋ 2）、少なくとも 15 分）の中で数えるので、呼び出しの回数は変わりません
- 監視の状態ファイルは、S3 の JSON（`{"<種類>:<名前>": {"alerting": true, "reason": "…", "since": 秒}}`）です。種類のうち、どれを赤にするかは `red_kinds`、画面に出す名前は `[state.names]` で決めます
- **2 台を使い分けるときは、`--device` を必ず付けて登録します**（例: 利用枠は `scripts/install-launch-agent.sh --device 5.2`、サーバーの状態は `scripts/install-launch-agent.sh --monitor --device 3.5`）。既定の `auto` は 5.2 インチを先に探し、無ければ 3.5 インチを使うので、5.2 インチを外したときに、もう一方の画面のディスプレイを取りに行きます。3.5 インチを 2 台使うときは、さらに `--location` で分けます（次の節）

## この Mac の状態の画面（local）

ディスプレイをつないだ Mac 自身の状態（CPU・メモリ・内蔵ディスク・外付けの SSD）を、3.5 インチに横置きで 1 分ごとに出す画面です。配置はサーバーの状態の画面の横置きと同じで、リングの右の下の行に、しきい値ではなく量を出します。

![この Mac の状態の画面（見本の値）](docs/images/local.png)

- **CPU**: 取得の間隔（1 分）の平均の使用率です。下の行は、高性能コア（性能）と高効率コア（効率）それぞれの使用率の平均です。80% 以上で赤、65% 以上でオレンジにします
- **メモリ**: 使用率と使用量、スワップの量（Swap）です。使用量は、アクティビティモニタの「使用済みメモリ」と同じ数え方（アプリ＋確保＋圧縮）です。リングの色は、80% 以上でオレンジ、90% 以上で赤です。使用率が低くても、macOS のメモリの逼迫の段階（`kern.memorystatus_vm_pressure_level`）が警告ならオレンジ、危険なら赤にします。macOS は、メモリが逼迫しているかを使用率では判定していないためです（xnu の `osfmk/vm/vm_pageout.c`）
- **ディスク・SSD**: 使用率と使用量です。スナップショットなど、macOS が自動で空ける分は空きとして数えます。90% 以上で赤、75% 以上でオレンジです。SSD がつながっていないときは「--」と「未接続」を出します。SSD の場所は `--ssd`（既定は `/Volumes/SSD`）で変えられます
- **見出しの行**: 普段は最後のバックアップ（Time Machine）の時刻を緑で出し、バックアップ中は進み具合を出します。次のときは、オレンジでその内容に替えます: メモリが危険なとき、またはメモリが逼迫していてスワップの読み書きが 5 分続いたとき（どちらもスワップの量を添えます。段階が「警告」になるだけなら、リングのオレンジに任せて見出しは替えません。普段の作業で毎日出るため）、熱で性能を制限しているとき、内蔵 SSD の SMART が正常でないとき、最後のバックアップから 36 時間を過ぎたとき。2 つ以上あれば「ほか N 件」を添えます。注意を出すときは、見出しのロゴ・名前・右上の時刻を出さず、見出しの行をまるごと使って大きな字（長ければ 2 行）で出します。画面全体を赤にすることはありません
- メモリの逼迫の段階とスワップの量は、変わったときにログ（`~/Library/Logs/claude-usage-display-local.log`）へ残します。再起動するとスワップの記録は消えるので、いつ・どれだけ使ったかを後から追えるようにしています
- どの値も、管理者権限なしで読みます。最後のバックアップの時刻は、バックアップ先のディスクのスナップショットの名前（`diskutil apfs listSnapshots` の `com.apple.TimeMachine.2026-10-16-062646.backup`）から読みます。バックアップ先には、成功したバックアップだけが残ります。読めなければ Time Machine の設定ファイルから読みますが、自動起動（launchd）で動かすとフルディスクアクセスが無いため、こちらは読めません。どちらも読めなければ（バックアップ先がつながっていないときなど）「バックアップの時刻を読めません」、バックアップ先が暗号化されていてロックされたままなら「バックアップ先がロックされています」と出ます。バックアップ先が 2 台以上あるときは、1 台でも使えなければ「backup2 がロックされています」「backup2 がつながっていません」のように名前つきで出します（ネットワークのバックアップ先は、使うときだけつながるので数えません）。つながっていても、1 台だけ 3 日を過ぎてバックアップが無ければ「backup2 のバックアップが 3 日ありません」と出します。時刻は 5 分ごとと、バックアップが終わったときに読み直します

![メモリが逼迫したとき（見本の値）](docs/images/local-warning.png)

```
.venv/bin/python -m claude_usage_display local --preview local.png               # 今の値で画像だけ作る
.venv/bin/python -m claude_usage_display local --preview local.png --demo normal  # 見本の値（warning はメモリの逼迫）
.venv/bin/python -m claude_usage_display local --location 0x00112000             # 常駐する（Ctrl+C で終了）
scripts/install-launch-agent.sh --local --location 0x00112000                     # 自動起動（解除は --local を付けて uninstall）
```

オプションは `--brightness`・`--flip`・`--location`・`--interval`（既定 60 秒）・`--away-minutes`・`--title`（見出しの名前。既定は機種名）・`--logo`・`--ssd`・`--preview`・`--demo` です。

`--logo 画像` を付けると、見出しの名前の左にその画像を出します。大きさと位置は、サーバーの状態の画面の `logo` と同じです（20 ピクセル角の枠。白一色・背景透明の PNG にします）。自動起動の登録のときにファイルが無ければ、登録する前に止めます。起動した後にファイルが無いときは、サーバーの状態の画面と同じく、常駐を止めずにロゴなしで描き、ログに警告を残します。**Apple のロゴの画像はこのリポジトリに入れていません。**Apple の [Guidelines for Using Apple Trademarks and Copyrights](https://www.apple.com/legal/intellectual-property/guidelinesfor3rdparties.html) は、Apple のロゴやアイコンを、Apple の書面による商標のライセンス（販売店契約など）による場合を除き、どの目的にも使えないとしています。使うときは画像を自分で用意し、手元のディスプレイに出すだけにしてください。README の画像は `--logo` を付けずに作っています。

**3.5 インチを 2 台使うときは、`--location` で USB の位置を指定します。**同じ機種の 2 台は、USB の ID もシリアル番号（`USB35INCHIPSV2`）も同じなので、挿している USB の位置で見分けます。位置は `probe` が「位置 0x…」と出します（`system_profiler SPUSBHostDataType` の Location ID と同じ値です）。サーバーの状態の画面にも `--location` を付けて登録し直してください。付けないと、2 つの常駐が同じ 3.5 インチを取り合います。挿す端子を変えると位置も変わるので、そのときも登録し直します。

## 別の Mac（MacBook など）で使う

プログラムは、ディスプレイをつないだ Mac の上で動きます。ディスプレイには、プログラムもログも残りません。別の Mac で使うときは、その Mac で次を行います。

1. 「準備」の手順で、リポジトリを取ってきて仮想環境を作る（Homebrew と libusb も、その Mac に入れる）
2. その Mac の Claude Code に、Claude のサブスクリプション（Pro・Max）でログインしておく。利用枠は、その Mac の Claude Code が、自分のログイン情報で取得します。同じアカウントなら、どの Mac でも同じ値が出ます
3. 自動起動を使うなら、その Mac で `scripts/install-launch-agent.sh` を実行する
4. ディスプレイは、USB-A の端子（USB ハブやモニターの USB-A 端子）に、付属の USB-A⇔USB-C ケーブルでつなぐ（「困ったとき」の USB-C の項を参照）

- ログ（`~/Library/Logs/claude-usage-display.log`）は、Mac ごとに別のファイルです。ある Mac につないでいたときのことは、その Mac のログで確かめます
- ディスプレイがつながっていない Mac では、プログラムは 10 秒ごとに接続を確かめるだけで、利用枠は取得しません。2 台の Mac に自動起動を登録しておいても、取得するのはディスプレイをつないでいる方だけです
- 更新は、それぞれの Mac で `git pull` と `.venv/bin/pip install -r requirements.txt` を行い、自動起動を登録し直します

## 困ったとき

| 症状 | 対処 |
|---|---|
| 画面が崩れる（縞模様・ずれた画像） | ディスプレイの USB-C を抜き差しします。パネルは画素を数えながら受け取るため、一度ずれると電源を入れ直すまで戻らないことがあります。`run` は接続のたびに全画面分の黒を送って同期を取り直しますが、それで戻らないときの手段です |
| 上下が逆 | `--flip` を付けます。自動起動では `scripts/install-launch-agent.sh --flip` で登録し直します |
| 「利用枠を更新できません」 | Claude Code が、15 分より古い値を返しました。Claude Code は、通信できないときや API から間隔を空けるよう求められたとき（HTTP 429）に、最大 60 分前に保存した値を返します。どちらかは出力から分かりません。前の値を出したまま、5 分ごとに自動で取り直します。15 分以内の値なら、見出しの時刻（値が実際に取れた時刻）だけが進まずに残ります |
| 「Claude Code へのログインが要ります」 | Claude Code に、Claude のサブスクリプション（Pro・Max・Ultra）のアカウントでログインします（`claude` を起動して `/login`） |
| 「claude（Claude Code）が見つかりません」「Claude Code を起動できません」 | `claude` を、PATH・`~/.local/bin`・`/opt/homebrew/bin`・`/usr/local/bin` の順に探します。どこにも無ければ、Claude Code を入れます |
| 「Claude Code の応答がありません」 | `claude` が 90 秒で終わりませんでした。Mac が重いときに出ます。次の取得で直ります |
| 「Claude Code の更新が要ります」 | `/usage` を `-p` で使えない古い版です。`claude update` で更新し、常駐を起動し直します |
| 「利用枠を読めません」「応答を読めません」 | 1 回だけなら、次の取得で直ります。続くときは、`claude -p "/usage"` の文の形が変わっています。`git pull` で新しい版にします |
| 「ログイン切れ（Claude Code を起動すると戻ります）」（`--source api`） | Claude Code を起動します。アクセストークンの更新は Claude Code に任せており、このプログラムは更新しません |
| 「Keychain にログイン情報がありません」（`--source api`） | Claude Code に、Claude のサブスクリプション（Pro・Max）のアカウントでログインします（`claude` を起動して `/login`） |
| 「取得の間隔を空けています」（`--source api`） | API から間隔を空けるよう求められています（HTTP 429）。指示された秒数（取得の間隔の 5 分より短ければ 5 分）を待って自動で取り直します。その間も、最後に取れた値を出し続けます（起動し直した直後も、`~/Library/Caches/claude-usage-display/usage.json` に保存した 6 時間以内の値から始めます）。ログには、毎回「取得の間隔を空けるよう求められました（HTTP 429。Retry-After: 212 → 212 秒。次の取得は 23:00:01）」のように、API が指示した待ち時間と次の取得の時刻が残り、戻ったときには「取得が戻りました（22:56:29 から 3 分 28 秒）」と残ります。同じ API を同じトークンで呼ぶほかのアプリ（Orca など）が動いていると、出やすくなります |
| 「通信できません」（サーバーの状態と、`--source api`） | ネットワークを確かめます。つながれば次の取得で戻ります。利用枠の画面は、5 秒後に 1 度取り直しても通じないときに出し、その後は 30 秒ごとに試します。理由はログに残ります（「通信できないため 5 秒後に取り直します（…）」） |
| 「Keychain の応答がありません」（`--source api`） | Mac が重いか、キーチェーンの許可を求める画面が出たままです。許可の画面があれば答えます。応答が戻れば、次の取得で直ります |
| 「ログイン情報の形式が想定と違います」「ログイン情報にトークンがありません」「取得に失敗しました（HTTP …）」（`--source api`） | 1 回だけなら、次の取得で直ります。続くときは、Claude Code のログイン情報か、文書化されていない利用枠の API の形が変わっています。`git pull` で新しい版にします |
| 「Codex: ログインしていません」「Codex: 応答がありません」など | ChatGPT のアプリか `codex login` で Codex にログインします |
| Gemini の段の「Antigravity にログインしていません」「agy …」「Gemini の枠が応答にありません」など | `agy` を起動してログインし、`agy -p /usage` で枠が出るかを確かめます。版が古いと出たときは、`agy` を更新します |
| サーバーの状態の「AWS の鍵か権限が合いません」「Keychain に鍵がありません」 | 「準備」の 1・2 の権限と、`monitor.toml` のサービス名・Keychain の項目を確かめます。鍵を入れ替えたときは、次の取得で読み直します |
| サーバーの状態の「値を読めません」「監視の状態を読めません」「取得に失敗しました（コード）」 | AWS の応答か、状態ファイルの中身が想定と違います。括弧の中かログのコードで調べます（`NoSuchKey` は、状態ファイルの場所の誤りです）。読めたほうの値での判定は続けます |
| この Mac の状態の「値を読めません」と「14:05 時点」 | この Mac の値の一部を読めず、前回の値を出しています。ログに理由が残ります |
| ログの「送信に失敗しました。接続し直します」「ディスプレイの初期化に失敗しました」「ディスプレイを開けません」 | 自動で接続し直します。続くときは、ディスプレイの USB-C を抜き差しします。別のプロセスが同じディスプレイを使っていないかも確かめます（常駐の間の `probe` は「インターフェースを確保できません」と出ます） |
| ログの「処理が 10 分以上進まないので、終了して起動し直します」 | USB や macOS の呼び出しが戻らず、常駐が固まりました。launchd が自動で起動し直します。止まった場所が続けて残ります |
| 5 時間のメーターが「--」のまま | 応答に 5 時間の枠がありません。取得はできており、週次の値は出ています。Ultra プランは、アカウントの検証が済むと 5 時間の制限が無くなります（[What is the Ultra plan?](https://support.claude.com/en/articles/17728952-what-is-the-ultra-plan)。claude.ai の Settings > Usage に Current session の欄が無ければ検証済み）。ログには、無くなったときの警告「5 時間の枠が応答にありません」と、戻ったときの「…戻りました」、そのときの枠の種類（「利用枠の種類: …」）が残ります。枠が戻れば、次の取得で値が出ます |
| 見出しのロゴやアイコンが出ない | 画像のファイルかフォルダが無くなっています。ログの「ロゴの画像がありません…」「アイコンのフォルダがありません…」に、探した場所が出ます。画像を戻すと、どの画面も次の更新で戻ります（起動し直しは要りません） |
| `probe` で「接続されていません」 | ケーブルがデータ通信に対応しているかと、`system_profiler SPUSBHostDataType` に `USB Product ID: 0x5722` が出るかを確かめます（「対応機種」を参照） |
| Mac の USB-C 端子に USB-C⇔USB-C ケーブルでつなぐと、電源が入らない | ディスプレイ側の USB-C 端子が、USB-C の受電側の印（CC 端子の Rd）を示していないためです。USB-C の電源側は、この印を見つけるまで 5V を出しません（USB Type-C 仕様 §4.5.1.3.1）。付属の USB-A⇔USB-C ケーブルで USB-A の端子（USB ハブなど）につなぐか、Mac の USB-C 端子に「USB-C（オス）→ USB-A（メス）」の変換アダプターを付けてつなぎます |
| 電源は入るが、USB の機器として認識されない | ディスプレイとケーブルの間に、USB-C のオス⇔メスの延長アダプター（L 字のものなど）を挟んでいないかを確かめます。メス側にケーブルを挿す向きによって、USB 2.0 の信号が通らないものがあります。外すか、ケーブルを裏返して挿します |
| 「libusb が見つかりません」 | `brew install libusb` を実行します |
| 自動起動で動かない | ログと `launchctl print`（「自動起動」を参照）を確かめます |
| Homebrew の Python を入れ替えたら動かなくなった | `.venv` は作ったときの Python（例: `python@3.14`）を参照します。`rm -rf .venv` のあと「準備」の手順で作り直し、自動起動も登録し直します |

## 仕組み

1. 5 分ごとに、Claude Code の `claude -p "/usage" --output-format json` を実行します。`/usage` は、画面に出さない「会話の記録の集計」に 10 秒ほどかかるため、このコマンドにだけ会話の記録（`~/.claude/projects`）を読ませません（`sandbox-exec`）。1 回は約 1 秒です
2. 返ってきた文の `Current week (all models): … % used · resets …` の行から、5 時間・週次・モデル別週次の 3 本を取り出します。値が実際に取れた時刻は、`~/.claude.json` の `cachedUsageUtilization.fetchedAtMs` から読みます（ほかの項目は使いません）
3. Pillow で 480×320 の画像を描き、RGB565（リトルエンディアン）に変換します。前回送ったものと同じなら送りません。3.5 インチでは、変わった区画（幅 32 ピクセルの倍数）だけを送ります。変わった所が画面の 6 割を超えるときと、区画だけの更新が 60 回続いたときは、全画面を送ります
4. libusb でディスプレイのバルク OUT エンドポイント `0x03` に直接書きます

ログイン情報は読みません。`--source api` のときだけ Keychain から読み、書き換えず、アクセストークンを画面やログに出しません。

macOS では、ディスプレイをシリアルポート（`/dev/cu.usbmodem…`）として扱うと画像が崩れます。macOS の CDC ドライバーが USB 転送を分割・結合し、パネルのファームウェアが転送の単位でコマンドと画素を区別しているためです。そこでシリアルを使わず、コマンドを 1 つずつ別の転送で送り、画素を 64 バイトの倍数で区切って送っています。

5.2 インチ（TURZX の新しい世代）は、シリアルではなくベンダー独自の USB のインターフェースで通信します。1 回の書き込みに、暗号化した 512 バイトの見出し（DES-CBC）と PNG の画像をまとめて送り、応答を 1 つ読んで確かめます。パネルの本来の向きは縦長（720×1280）なので、横向きの画像を 90 度回して送ります。

5.2 インチのパネルの画面は 2 つの層でできています。JPEG は下の層（電源を入れたときの既定の背景がある層）に描かれ、PNG は上の層に透明度つきで重ねて描かれます。**PNG は透明度つき（RGBA）で送ります。**RGB の PNG を送ると、応答は正常なのに、既定の背景が透けたうえで画像が縦に繰り返して描かれました。このプログラムは、全面を不透明にした RGBA の PNG を送っています。1 MiB を超えて JPEG にしたときは、続けて全面が透明の PNG を送り、上の層を消します。

1 画面の送信（PNG にする時間と応答を待つ時間を含む）は約 0.1 秒です。3.5 インチは全画面で約 1.9 秒、変わった区画だけなら 0.03〜0.7 秒です。

## 参考にしたもの

- nuits_jp さんの X の記事「[AI専用ダッシュボードの作り方](https://x.com/nuits_jp/status/2106686059509883050)」と [nuitsjp/token-dashboard](https://github.com/nuitsjp/token-dashboard)（着想。USB ディスプレイに AI ツールの利用状況を常時表示する作り）

次のものからは、コードは流用せず、通信の仕様と API の呼び方だけを参考にしています。

- [mathoudebine/turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python) の `library/lcd/lcd_comm_rev_a.py`（rev A のコマンド番号・コマンドの形式・画素の形式）
- 同リポジトリの [issue #7「Screen displays corrupted images on Mac」](https://github.com/mathoudebine/turing-smart-screen-python/issues/7)と、そこで報告された [macOS 用の実装](https://gist.github.com/amarok30/cddaa9a9818d6830a74d9332f501047e)（macOS で画像が崩れる原因と回避策）
- [junhoyeo/tokscale](https://github.com/junhoyeo/tokscale) の `crates/tokscale-cli/src/commands/usage/claude.rs`（利用枠 API の呼び方）
- turing-smart-screen-python の `library/lcd/lcd_comm_turing_usb.py`、[nuitsjp/token-dashboard](https://github.com/nuitsjp/token-dashboard) の `internal/turzx/`、[phstudy/turing-smart-screen-cli](https://github.com/phstudy/turing-smart-screen-cli) の `src/turingscreencli/transport.py`（5.2 インチの見出しの形式・応答・明るさの命令・画像の向き）

## ライセンス

[MIT License](LICENSE)（Copyright (c) 2026 株式会社studio C）
