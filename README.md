# PJT05 講義資料作成支援ツール

AIエンジニアリング実践講座 2026 Autumn 最終課題。GitとGitHubの使い方、AIエージェントの２題材を、共通の処理で講師確認用のPowerPointにします。

## 最終課題での取り組み

題材ごとに構成と参考情報を設定し、一次資料の要点を保存します。本文は主張ごとに根拠と照合し、編集可能なテキスト・表・図形として配布テンプレートに配置します。照合結果の「支持されない」「確認できない」は講師確認用の欄と公開可能な照合結果に出します。各題材は30枚です。

### 生成モードと実装方針

- **保存済み記録モード**。記録済みの公式資料の要点から再生成します。既知の表現を照合し、判断できない表現は講師へ回します。APIなしで動作し、提出資料の再生成に使用しました。
- **Geminiモード**。公開資料から作成した要点を用い、Gemini APIで本文を整え、別の呼び出しで根拠と照合します。 `--refresh` は設定済みの公式ページを取得して要点を更新します。LLMへの入力と出力は処理用のデータとして扱い、モデルの提案でコマンドや任意URLを実行しません。
- 旧Colab版の、調査・構成データ・`python-pptx` 描画を分ける方式を参考にしました。公開版には当時の環境、認証情報、ノートブックの出力は含めていません。

### 再生成の手順

Python 3.12、Git、PowerPointまたはLibreOfficeを利用します。日本語の表示には Noto Sans CJK JP を推奨します。発注者配布のPPTXは、たとえばリポジトリの隣の `../private/course-template.pptx` に置きます。配布条件を確認した参考資料を追加する場合は、公開可能な要点を独自に作成し、別ディレクトリに置いた調査設定を `--catalog` で渡します。講座内限定の資料本文は、Gitや外部APIに渡しません。

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt

python -m pjt05 git --template ../private/course-template.pptx --output ../output
python -m pjt05 agents --template ../private/course-template.pptx --output ../output

python -m pjt05 git --record ../output/git-research.json --template ../private/course-template.pptx --output ../replay
python -m pjt05 agents --record ../output/agents-research.json --template ../private/course-template.pptx --output ../replay
```

各実行でPPTX、出典一覧、照合結果、保存用調査記録、実行条件、講師向け確認レポート、主張対応表を出力します。配布物のない公開環境では、配布テンプレート指定の代わりに `--public-demo` で動作を確認できます。

### 講師向け確認レポートと主張の位置

- `<題材>-review.html` をブラウザで開きます。要確認一覧から該当スライドの詳細へ移動し、判定理由と一次資料へのリンクを確認できます。PowerPointの選択ウィンドウでは、レポートに表示された `claim:<主張ID>` で本文要素を特定できます。HTMLは単体で閲覧できます。
- `<題材>-claim-map.json` は、主張IDをキーとして、照合の判定・理由、出典ID・資料名・URL・該当箇所・取得日時を記録します。PPTX側はスライドID・表示ページと、本文・出典・該当する場合は要確認表示の要素ID・要素名・文字列のハッシュを記録します。調査時に記録された出典ハッシュがある場合も引き継ぎます。
- PPTX側のIDは、生成されたファイル内の要素を特定するための値です。ページ番号は表示上の目安です。将来の部分更新では、要素名と文字列のハッシュを照合して対象を確認できます。

### 提出時の調査記録から再生成する

提出時に使った[Gitの調査記録](evidence/replay/git-research.json)と[AIエージェントの調査記録](evidence/replay/agents-research.json)を同梱しています。出典の書誌情報、公開一次資料を要約した記録、確定した本文、照合結果を収録しています。講座配布テンプレートはリポジトリ外の所定の場所に置いてください。

```bash
python -m pjt05 git --record evidence/replay/git-research.json --template ../private/course-template.pptx --output ../pjt05-replay
python -m pjt05 agents --record evidence/replay/agents-research.json --template ../private/course-template.pptx --output ../pjt05-replay
```

これらのコマンドはAPIキーやAPI呼び出しを必要としません。出力した本文・照合結果が通し実行時と一致することを確認済みです。

### 公式情報を再取得して生成する

Gemini APIを使う場合は、プロジェクトの課金・データ利用条件を確認し、`GEMINI_API_KEY` を環境変数で設定してください。実動作確認に使用したのは Gemini 3.1 Flash-Lite です。

```bash
python -m pjt05 git --model gemini-3.1-flash-lite --refresh --max-llm-calls 26 --template ../private/course-template.pptx --output ../pjt05-live
python -m pjt05 agents --model gemini-3.1-flash-lite --refresh --max-llm-calls 26 --template ../private/course-template.pptx --output ../pjt05-live
```

調査、本文生成、照合、配布テンプレートへのPPTX出力を各題材で１回ずつ通しました。成功した実行で記録されたトークンをGeminiの公開標準単価で換算した推計値です。実際の請求額は別途確認してください。

| 題材 | 一次資料の再取得 | 保存要点 | 枚数 | API試行 | 所要時間 | 費用推計 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GitとGitHub | 8 | 0 | 30 | 15 | 24.43 秒 | 0.012017 米ドル |
| AIエージェント | 4 | 0 | 30 | 13 | 113.11 秒 | 0.010487 米ドル |

再取得した出典を記録し、取得できない出典は保存時点を保持して表示します。詳細は[通し実行の検証記録](evidence/full-refresh-verification.json)をご覧ください。

### 情報源・利用条件

出典元と取得日時は [Git出典一覧](evidence/git-sources.json) と [AIエージェント出典一覧](evidence/agents-sources.json) に収録しています。Git公式文書とPro Git、GitHub Docs、Anthropic、Google AI、OpenAIの公式資料を参照し、原文や画像の転載を避け、独自に言い換えた要点を使っています。別の用途で資料を取得する場合は、各サイトの利用規約と robots.txt を確認してください。

- [Pro Gitのライセンス情報](https://git-scm.com/book/en/v2)
- [GitHubの利用規約](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)
- [Anthropicの利用規約](https://www.anthropic.com/legal/consumer-terms)
- [Gemini APIの追加利用規約](https://ai.google.dev/gemini-api/terms) と [料金](https://ai.google.dev/gemini-api/docs/pricing)
- [OpenAIの利用規約](https://openai.com/policies/terms-of-use/)
- [python-pptx とライセンス](https://github.com/scanny/python-pptx)。テンプレートと編集可能なPPTX要素を扱うために採用しました。

講座のテンプレートと参考資料、およびテンプレートを使った生成物は、リポジトリ外に置きます。外部APIにキーや講座内限定資料を送らず、事前にデータ利用に関する設定を確認します。

### 評価してほしい点

主張IDと出典を編集可能なスライド要素まで結び、講師が確認箇所を特定できる点です。照合前の出典リンクだけの状態と、照合を加えた場合で警告の有無を比較しました。警告対象の増加を、誤りの完全な見分けや講師の時間短縮と同一視しません。詳細は [評価記録](evidence/README.md) と [必須要件の検証結果](evidence/mandatory-verification.md) にあります。

```bash
python -m unittest discover -s tests -v
python tests/evaluate.py ../output ../replay ../evaluation.json
```

配布テンプレートを使うテストでは `PJT05_TEST_TEMPLATE` にそのファイルパスを設定してください。

## ライセンス

[Apache License 2.0](LICENSE)
