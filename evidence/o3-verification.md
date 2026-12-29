# O-3 コマンド・コードの実行による検証（2026-12-29）

## 正式要件・対象範囲

発注書 v1.0（2026-11-23）の任意要件 O-3：スライドに記載したコマンドやコードを隔離環境で実際に実行し、記載どおり動作することを確かめる（特にGitの操作）。最終課題の提出指示及び優秀賞狙いロードマップに従い、公開可能なコード・要約・検証記録のみGitに格納する。講座配布テンプレート及び生成PPTX/PDFは講座内保管。O-2完了のコミット 7dbe62ff931abae23af83170be2c500b0c8645b8 を起点とし、mainにマージしない。

検証環境：Linux、Git 2.47.3、隔離内 Python 3.13.5。配布テンプレートと公開デモの2系統。保存済み調査記録を利用、外部の情報取得やLLM API呼び出しは0。Git操作は実行時に新規作成した隔離内の練習用リポジトリで実行。fetch/pushは同じ隔離内のbareリポジトリで検証する。

## 実行検証

| 題材 | ページ | ID | 掲載例 | 実測した結果 |
|---|---:|---|---|---|
| Git | 5 | git-03 | git init -b main repo; git clone repo copy | 両ディレクトリに .git 作成 |
| Git | 7 | git-05 | git status --short | 未ステージ変更 ` M note.txt` |
| Git | 8 | git-06 | git diff; git diff --staged | worktreeとstagedの差分が別に表示 |
| Git | 10 | git-08 | git commit -m "Add note" | コミットメッセージ、ファイル内容、clean状態 |
| Git | 11 | git-09 | git log --oneline | Second note、Initial noteの順に表示 |
| Git | 13 | git-11 | git switch -c fix-readme | 現在ブランチがfix-readme |
| Git | 16 | git-14 | git fetch origin | origin/main進展、HEAD・作業ファイル不変 |
| Git | 17 | git-15 | git push origin main | 模擬リモートmainとローカルHEAD一致 |
| AIエージェント | 15 | agents-13 | for step in range(3): … | 1、2、3と出力して終了 |
| AIエージェント | 22 | agents-20 | 出典ID許可リスト照合 | 未登録IDでFalseを出力 |

結果：10/10 passed、全10ケースでネットワーク名前空間相違・経路なし・ランタイム読み取り専用・ホストホーム非マウント・最小環境を確認。ケースごとのtmpfsとリソース上限を使用。別途PPTXを開き直すCLIで10/10再現し元ファイルSHA-256不変。

保存済み出典のM-4判定が「確認できない」の5例（git-03/06/09/14、agents-20）は、限定された実行例の結果が期待と一致しただけであり、根拠の完全性や主張全体の一般化を証明しない。警告を残し、R-2レポートで実行結果と原判定を別記した。

## 失敗・安全検証

- 実行例を `git switch main` に変更し、claim-mapのコードとハッシュも意図的に書き換えたPPTXを検証：対象はblocked、当該例の実行0、CLI終了2。
- 信頼済みのテスト専用例で `git switch main` を隔離実行：終了0だが期待ブランチと不一致のためfailed。
- 信頼済みテスト専用例で無効オプション：非0終了、failed。
- 期待結果の編集、別PPTX、隔離利用不可、O-1の実行例付き主張自動更新はテストで拒否を確認。
- 未信頼コードを任意実行する機能ではない。許可カタログとワーカーを信頼する。ネットワークを開放した代替実行はしない。

## 回帰・表示確認

| 検証 | 結果 |
|---|---|
| 自動テスト・配布テンプレート | 25/25 成功、スキップ0 |
| 自動テスト・公開デモ | 25/25 成功、スキップ0 |
| 指定2題材の生成 | 30枚ずつ、54主張・出典・判定・タイトル一致 |
| 変更対象外のスライドXML | 50/50 バイト一致（Git22、AIエージェント28） |
| O-2図表 | 8点、メタデータ・ネイティブ図表検査成功 |
| 調査記録、出典一覧、照合結果、図表レポート | 2題材とも一致 |
| O-1実演 | 意図的誤記 git push → git init、ほか29枚・26主張・同一ページ他11要素・講師追記2件保持、元PPTX不変 |
| LibreOffice表示 | 2題材各30枚PDF化成功、追加10枚を画像で確認。重なり・切れなし。Pythonインデントの左揃えを修正し再描画 |
| 変更対象外のPDF比較 | 抽出テキスト50/50一致、ピクセル完全一致44/50。Gitの18/19/20/22/24/25ページは微小な描画差（最大約0.47%の画素）。スライドXML・抽出テキストは同一で、18ページの表示も比較確認。ピクセル完全一致とは主張しない。 |

## 発注者向け再現

READMEのO-3節を参照。配布テンプレートをリポジトリ外に置き、Linux環境で次を実施。出力先は新規ディレクトリ。

```bash
python scripts/verify_o3_demo.py ../o3-demo --template ../private/course-template.pptx --render
python scripts/verify_o3_demo.py ../o3-public --public-demo
PJT05_TEST_TEMPLATE=../private/course-template.pptx python -m unittest discover -s tests -v
python scripts/verify_o1_demo.py ../o1-regression --template ../private/course-template.pptx
python scripts/verify_o2_demo.py ../o2-regression --template ../private/course-template.pptx
```

出力 examples/ のPPTX・execution-report.json（題材別）を確認し、review.htmlで出典と判定を確認する。verification.jsonで変更ページと対象外比較、negative/で拒否及び不合格の実測記録を確認する。

未検証：Microsoft PowerPoint純正環境での手動閲覧、Windows/macOSネイティブ隔離、新規外部API呼び出し・実サービスへのfetch/push、未登録の任意コードや新題材。O-3は登録した10例を対象とする。
