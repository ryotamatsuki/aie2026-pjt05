# P1-1 続編：回帰検証（Gemini比較とは別計測）
実行日：2026-12-29 JST。基準 P1 `754a3c4cb06189faa96d5d009dbbe6902f2417de`、実装 `3a372a3b273a16c71f3a338637543e7011718157`。Python環境で新規出力先に生成。APIを一切使用せず、既存・追加テストを再実行した。講座限定配布テンプレート・生成物は非公開領域に残し、ここには検証結果のみ記載する。

| 検証 | 公開デモ | 配布テンプレート |
|---|---|---|
| python -m unittest discover -s tests | 57/57 | 57/57 |
| O-1（候補・部分更新・競合） | 成功 | 成功、他29ページ不変、他26主張不変、元PPTX不変 |
| O-2（編集可能図表） | 成功 | 両題材各4図表、他26ページXML不変、照合記録・出典一致 |
| O-3（隔離実行） | 成功 | Git8件、AI2件一致、誤動作・改変を拒否 |
| O-4（ノート） | 成功 | 各30ページ一致、講師編集競合検出、他ページのノート保持 |
| O-5（日英） | 成功 | 各30ページ、テンプレート・編集要素・出典・ノートの同等性、LibreOffice描画確認 |
| O-6（動画） | 成功、200秒、1280×720、15fps、全デコード、無音 | 対象外（公開デモ） |
| 通常生成・保存記録再生 | O-1〜O-5で確認 | 両題材30枚、27主張/27出典、全主張編集可能、照合結果・スライド要素名一致 |

追加8件では二段階呼び出しの入力、選択済み要点のみを引用する制約、ID捏造・範囲外参照・重複・改変・注入指示・矛盾・不正コマンド・フィルタ済みバッチ末尾の不具合を検査。保存応答の入力束縛テストも追加し、変更した入力・段階・未使用バッチを拒否。さらに固定174件をモック応答で通し、実教材54件の判定・要点を再生用JSONへ変換し、日本語各30枚のPPTXおよびR-2の根拠表示を確認。モックの応答を精度の証拠にはしない。

既存の意図的誤り24件は24件警告、正しい言い換え4件は4件警告（従来の評価をそのまま実施）。この回帰テストは改良方式の新規LLM予測を用いていないため、新手法の誤り検出率には算入しない。独立120件と実教材54件は別途 `evaluation/grounded_run.py live` で比較する。

再現:
```bash
python -m unittest discover -s tests
PJT05_TEST_TEMPLATE="$PWD/../private/course-template.pptx" python -m unittest discover -s tests
# O-1〜5
for n in 1 2 3 4 5; do
  python scripts/verify_o${n}_demo.py "../regression/public-$n" --public-demo
  python scripts/verify_o${n}_demo.py "../regression/course-$n" --template ../private/course-template.pptx
done
# O-5 の LibreOffice 実描画確認
python scripts/verify_o5_demo.py ../regression/course-render --template ../private/course-template.pptx --render
python scripts/verify_o6_demo.py ../regression/movie
```
