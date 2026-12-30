# PJT05 講義資料作成支援ツール

## 提出版 RC7（再現手順修正済み） ｜ 講師が加えた内容を保護して必要箇所だけ更新

[査読指摘とセルフチェック](evidence/rc7/check.md) ｜ [出典・判定80件](evidence/rc7/sources.json) ｜ [重複除外の明細](evidence/rc7/overlap.json)

講師が編集したページは、更新前の生成記録と照合して交換を停止します。更新対象外の追記は保持します。比較画面で候補を選択して記録を保存し、別コマンドで適用します。古い対応表に基準がない場合も交換を停止します。元の編集済みファイルを生成時の基準に登録しないでください。競合は元資料と候補を見比べ、手で統合してください。自動配布承認は行いません。

### 講座内の最終成果を再現する

Python 3.12以上、LibreOffice Impress、Git、Noto CJK、隔離実行が可能なLinuxを使用。公開デモの手順は後段。講座内ZIPを展開し、展開先を `B`、講座配布の原本2点とテンプレートのパスを指定します。リポジトリ直下で実行。原本とテンプレートは再配布対象外です。出力はリポジトリ外の新規ディレクトリに限定します。下記の例では、親ディレクトリに一時作業場所を作ります。再実行時は WORK の作成からやり直してください。

```bash
python -m pip install -r requirements.txt -r requirements-reference.txt Pillow
B=/path/to/unpacked
WORK=$(mktemp -d ../pjt05.XXXXXXXX) || exit 1
python -m evaluation.rc7.replay --bundle "$B/inputs" --out "$WORK/replayed" \
  --template /path/to/course-template.pptx \
  --git-original '/path/to/01_Git・GitHub_講義資料.pdf' \
  --agents-original '/path/to/第3回 講義資料.pdf'
python -m evaluation.rc7.audit "$WORK/replayed" "$WORK/recomputed"
cmp evidence/rc7/sources.json "$WORK/recomputed"/sources.json
cmp evidence/rc7/overlap.json "$WORK/recomputed"/overlap.json
python -m unittest discover -s tests
PJT05_TEST_TEMPLATE=/path/to/course-template.pptx python -m unittest discover -s tests
```

9入力のSHA-256を検査し、保存記録のみで生成、隔離実行、確認一覧の再集計、候補描画、テスト選択、旧選択拒否を行います。出力は `git/git.pptx` と `change/applied.pptx`、比較画面は `change/preview/index.html`。元の調査記録、テンプレート、原本を変更しません。期待値は verified、1,237要素、必須111出現・88群。実講師の作業時間・短縮率は未測定。本文54、補足26。旧取得時刻が残っていない79件は日付を保持し、再確認時刻を別記。GNUマニュアル2 URLはHTMLを取得できず、公式PDFの検索情報のみ確認。再確認は資料名・参照先が対象で、全件の独立した意味再評価ではありません。

### 評価の解釈

凍結24問（8 URL）の選択型は23/24・18/24。最終本文と重なるf01–03を除くと20/21・15/21、基準7/21・7/21、モデルAは両回20/21。補足まで除くと1 URL・3問、選択型3/3・3/3で一般化できません。保存時の旧仕様を現行の正解と見なしません。過去120問及び108問の集計は別評価です。

---


AIエンジニアリング実践講座 2026 Autumn 最終課題。GitとGitHubの使い方、AIエージェントの２題材を、共通の処理で講師確認用のPowerPointにします。

## 最終課題での取り組み

題材ごとに構成と参考情報を設定し、一次資料の要点を保存します。本文は主張ごとに根拠と照合し、編集可能なテキスト・表・図形として配布テンプレートに配置します。照合結果の「支持されない」「確認できない」は講師確認用の欄と公開可能な照合結果に出します。各題材は30枚です。

### RC3（開発候補）: Tavily能動調査・追加検索

RC2の標準保存記録・PPTX処理は変更せず、`research` を追加。検索は題材・セクションから開始し、RC2で保留／反証となった主張と取得日が期限外の主張を優先して追加検索する。既定で検索12回、直接取得8URL、鮮度30日（取得日からの目安）、検索basic・各5件、重複URLを統合。最大呼出し数・取得数を制限し、再試行による無制限課金はしない。Tavilyの検索順位・公開日表示は参考情報に過ぎず、最新性や命題の正しさは保証しない。

**二段階の権利・証拠管理**：検索は公開可能な設定・主張のみ（講座PPTX・ノート・資料本文を送信しない）。検索要約・raw content・回答を根拠にしない。公式ドキュメントの既知ホストとパスを候補として優先し、未知／非公式ホストを拒否。新しいURLの直接GETは、権利を確認した運用者がリポジトリ外の明示的な台帳で完全一致URL・条件・有効期限・LLM送信可否を登録したときのみ実行（robots.txt・リダイレクト拒否も維持）。ホスト名だけでは許可にならない。旧 `topics/access.json` のholdは変更しない。直接取得可否の判断をTavilyに委任しない。本文はディスクに保存せず、許可された場合だけGeminiで独立した要点に言い換え、取得日時・テキストハッシュ・資料名と箇所を保存。元のRC2判定と新根拠の限定的意味照合は別記録にする。複数出典または旧判定との競合は保留、期限外の既存支持も新しい確認を得られなければ現在の支持として扱わない。内容ハッシュの変化は同一URL・双方にハッシュがある場合のみ比較する。公開日は未検証であり、取得日だけでは真の鮮度を保証しない。

#### 再現・実行コマンド

```bash
# 模擬応答による54件の固定比較（APIなし）
python -m evaluation.rc3_compare --out ../rc3-comparison
python -m pjt05 research git --fixture evaluation/rc3/git-synthetic.json --as-of 2026-12-30 --output ../rc3-sim-git
# 外部通信のあるライブ検索（利用条件と料金を事前に確認）
# キーはターミナルで非表示入力。ソース・出力・Gitに書かない。
read -rs TAVILY_API_KEY; export TAVILY_API_KEY; echo
python -m pjt05 research git --live --max-search-calls 12 --max-source-fetches 0 --output ../rc3-git-discovery
# キーを使用せず、Tavilyが提供する明示的なkeyless試行（制限あり）
python -m pjt05 research agents --live --keyless --max-search-calls 4 --max-source-fetches 0 --output ../rc3-agents-discovery
```

候補のURL・検索開始日時・状態・未実施理由は `research-audit.json` と `research-audit.html` に出力。検索失敗は終了コード2、上限到達・許可なしを監査明細で区別する。401/403/429後は同一調査内の残る検索を停止。実行環境によっては外部通信できないため、GitHub Codespaces等で実行。任意の記録を外部送信する場合は `--public-input` が必要（公開可能であることを確認した場合のみ）。模擬応答は合成データであり、実検索や正確性の実証ではない。模擬モードは製品用候補記録を出力しない。

#### 直接根拠の追加・講師による部分更新

候補を確認し、取得・利用・要約送信が許可されることを確認した運用者のみ、リポジトリ外の `access-rc3.json` を個別作成する。形式は完全一致URLをキーにして各項目を埋める。以下は未承認の例（そのまま使用できない）。

```json
{
  "https://git-scm.com/docs/git-diff": {
    "url": "https://git-scm.com/docs/git-diff",
    "decision": "hold",
    "method": "GET",
    "terms": "https://example.org/terms",
    "permission_basis": "具体的な許容根拠を記録",
    "reviewed": "2026-12-30",
    "expires": "2027-01-30",
    "allow_llm": false,
    "title": "確認した資料タイトル",
    "locator": "確認した該当節"
  }
}
```

許可根拠が確定した行のみ allow / allow_llm=true を登録する。外部API送信のデータ利用条件とオプトアウト設定は運用者が確認する。Gemini APIキーは環境変数 `GEMINI_API_KEY`。取得・要約上限は `--max-source-fetches`。

```bash
python -m pjt05 research git --live --approved-sources ../private/access-rc3.json --model gemini-3.1-flash-lite --output ../rc3-git-research
# 候補記録の再生成（旧版への上書き禁止・APIなし）
python -m pjt05 git --record ../rc3-git-research/candidate-research.json --public-demo --output ../rc3-git-review
# 同一対象・数値または肯否の明示的矛盾だけをO-1の更新候補に渡す。
python -m pjt05 update-plan --pptx ../rc2-public/japanese/git.pptx --claim-map ../rc2-public/japanese/git-claim-map.json --new-evidence ../rc3-git-research/update-evidence.json --output ../rc3-git-plan.json
```

`update-evidence.json` は修正候補であり自動適用しない。講師は原資料、該当箇所、新旧主張・否定・条件を確認してから既存の `update-apply` で対象IDを選択する。PPTXや講師編集と競合した場合、図表・実行例付きの場合はRC2同様保留。英語版はRC2の承認対訳の適用範囲外になるため別途承認・再生成が必要。調査監査のハッシュを候補記録・更新入力に記録する。ハッシュは署名ではない。

#### 効果検証と制約

[evidence/rc3/synthetic-comparison.json](evidence/rc3/synthetic-comparison.json) は同じRC2本文54件・同じ保存判定に対する模擬実験。新規根拠が存在する想定の2件だけを意図的に供給（Git 18→19支持、AI 21→22支持）、模擬許可なしURLは各1件拒否、第三者URLは各1件除外、期間経過した場合の全54件保留を確認。検索結果が実在・有効であることや正解率改善は示していない。[実通信の記録](evidence/rc3/live-keyless-summary.json)：GitHub Actionsのkeyless試行は8/8がHTTP 429、成功0。[キー付き再試験](evidence/rc3/live-keyed-summary.json) は GitHub Actions run 52586585552 で成功（8/8、初回2/2、追加6/6、公式候補URL Git 4件 / AI 2件、エラー0）。直接取得許可は6件とも未確定のため根拠取得・Gemini・判定変更は各0件。実検索の接続・候補発見を実証したが、実資料での精度比較は未実施。過去の凍結120/108件のデータ・評価結果は更新しない。上記候補探索は固定2題材向けで、未知題材・任意のWebサイトを無制限に探索するものではない。LLM要約の意味的妥当性は最終確認が必要、検索の網羅性・真の公開日の確認や実講師の作業時間は未測定。

全回帰は公開デモ・講座配布テンプレートのそれぞれ78/78件成功（APIなし）。[検証記録](evidence/rc3/verification.md) を参照。

Tavilyの [API利用ドキュメント](https://docs.tavily.com/)・[検索のベストプラクティス](https://docs.tavily.com/documentation/best-practices/best-practices-search)・[keyless](https://docs.tavily.com/documentation/keyless)・[利用規約](https://www.tavily.com/terms)・[第三者コンテンツ権利](https://help.tavily.com/articles/4716869118-attribution-third-party-content-rights) を参照（2026-12-30確認）。basic検索の試行回数をクレジット上界として記録し、実課金は別確認。Tavilyキーを第三者に共有せず再生成者が自分のアカウントを利用する。GitHub ActionsのRC3 smokeは `evaluation/rc3/run.request` の明示pushでのみ実行、2題材×4検索、直接取得・LLMなし。keyedの場合はリポジトリのActions Secret `TAVILY_API_KEY` を使用。公開artifactは集計JSONのみ。


### RC2の成果物と再生成

RC1（f6ccb5deb19f117540b181a696ccb5cfc5ada3ff）に対する独立査読を踏まえた候補版。本文の必須確認と本文以外の必須確認を冒頭で分離し、推奨・参考を折りたたむ。元の判定を変更せず、全要素の監査JSON・該当スライド・出典への導線を維持する。配布は引き続き保留。**実講師の作業時間・短縮率は未測定**。

[RC2検証記録](evidence/rc2/verification.md) ｜ [出典重複の感度分析](evidence/rc2/sensitivity.json) ｜ [7件の裁定記録](evidence/rc2/adjudications.json)

| 方式 | 全120件（暫定ラベル） | 同一出典URLの12件除外後（108件） |
| --- | ---: | ---: |
| 単段 | 117/120 (97.5%) | 105/108 (97.2%) |
| 二段階 | 110/120 (91.7%) | 98/108 (90.7%) |
| ハイブリッド | 112/120 (93.3%) | 100/108 (92.6%) |

旧評価・開発データとはURLを分離したが、実教材の保存評価記録と conversation-state 1ページを共有（h11・h12の12件）。除外後も順位は不変。人間の正解ラベルや完全に独立した標本ではない。74/74は確定判定に根拠IDが付いて保存要点まで追跡できる件数であり、全件の意味的妥当性ではない。裁定は別記録、凍結ラベル・元予測・独立採点は不変。

```bash
python -m evaluation.hybrid_run --replay-sensitivity --out ../rc2-evaluation
python scripts/verify_o5_demo.py ../rc2-public --public-demo
python scripts/verify_o5_demo.py ../rc2-course --template ../private/course-template.pptx --render
python -m unittest discover -s tests -v
PJT05_TEST_TEMPLATE="$PWD/../private/course-template.pptx" python -m unittest discover -s tests -v
python scripts/verify_r1_demo.py --clean ../rc2-public/japanese --output ../rc2-r1
```

今回の保存からの再生成は生成API 0回。過去のライブ通し実行（f34be219、Git 15試行、AI 13試行）は別の記録。動画はRC1の公開デモであり、RC2の新画面は生成HTMLで確認する。R-1は確認済み基準版との差分を用いた復元で、基準版自体の品質保証や任意の大幅編集への対応は未検証。

### RC1の成果物と再生成（過去の記録）

[要件適合・最終回帰の記録](evidence/rc1-verification.md) ｜ [実測JSON](evidence/rc1/results.json) ｜ [RC1の公開デモ](demo/pjt05-demo.mp4)

| 題材 | 出典一覧 | 本文の照合・要確認一覧 |
| --- | --- | --- |
| GitとGitHubの使い方 | [出典一覧](evidence/rc1/git-sources.json) | [照合と要確認一覧](evidence/rc1/git-factcheck.json) |
| AIエージェント | [出典一覧](evidence/rc1/agents-sources.json) | [照合と要確認一覧](evidence/rc1/agents-factcheck.json) |

提出候補の日本語版と英語版は、承認済み対訳と照合できる既定の保存記録から生成します。各題材で日本語30枚・英語30枚、ノートと編集可能な図表を確認しました。配布PPTXと提出用説明PDFは講座内で管理します。

```bash
python -m pip install -r requirements.txt
python scripts/verify_o5_demo.py ../pjt05-rc1 --template ../private/course-template.pptx
```

描画検証も行う場合はLibreOfficeとPyMuPDFを導入し、`--render` を追加します。出力先はリポジトリ外の新規ディレクトリです。ハイブリッドは比較・再評価用の選択式です。保存済みハイブリッドの出力は専用の手順で再現できます。

### P1-1　意味照合と独立評価

[評価手順・実測結果](evidence/p1-semantic-verification.md)を参照。評価用120文と開発用24文は別URL、実装前のコミットで固定した。

- オフライン判定は完全な文の対象・条件・述語・肯否を比較する。日本語の限定した同値表現と明示された数値の同一スコープでの矛盾を判定し、条件が異なる場合は保留する。曖昧な語彙の類似度だけでは支持しない。
- 新しい照合の factcheck JSON に matched_note_index と method を出す。根拠要点番号は1から始まる。既存HTMLでは非一致による確定判定やモデル判定の理由に番号を表示する。出典の実地到達時間は未測定。
- API利用時は番号付き要点を渡す。モデルの支持・反証に有効な要点番号を要求し、情報不足は0とする。番号の存在は意味的妥当性を保証しない。P0の取得台帳と費用確認は引き続き必要。
- 既存の同梱記録は過去判定をそのまま再生し、承認済み英語版を保持する。明示的な再照合は別出力先で実施する。再照合後の日本語版は旧対訳の承認範囲外なので再レビューが必要。新規照合記録は semantic_policy とハッシュを検査する。
- 評価120文で正答率33.3%→83.3%、誤支持0、正例の要確認率100%→22.5%（目標20%は未達）。同梱本文54件のオフライン比較では改善なし。意味照合の一般性能・講師負担削減を実証した結果ではない。第三者の二重採点は未実施。

再現例（評価用ファイルは製品実行時には読み込まない）。

```bash
git worktree add --detach ../p0-baseline 1afd9d0b72bb954895d43b866e2f6e8b3299ab67
python evaluation/run.py --baseline-root ../p0-baseline --split development --output ../p1-dev.json
python evaluation/run.py --baseline-root ../p0-baseline --split holdout --output ../p1-holdout.json
python -m pjt05 git --record evidence/replay/git-research.json --recheck --public-demo --output ../p1-recheck
python -m unittest discover -s tests -v
```

### P0改修版を使う前に

本版は講師確認用ドラフトを作ります。本文27件の判定と、描画した全要素の確認は別集計です。最初に `*-review.html` の「配布保留」を開き、各ページの要確認要素を確認してください。配布の自動承認はありません。再生成は空の出力先で行い、処理が失敗した場合はその出力を使用しないでください。

**P0-1　情報源と利用条件**

[取得台帳](topics/access.json)は当初12件と追加の[Git公式 git-log](https://git-scm.com/docs/git-log)の計13件を管理します。取得先、参照する条件、判断日、方法、保留理由、代替手段を記録しました。全件が現在 `hold` です。これは自動アクセスの許可を確定できないためです。公開情報、原文のライセンス、取得頻度、robots.txtだけから自動取得の許可を推定しません。過去の取得記録は当時の処理の記録です。過去の適法性や第三者への再配布許可を保証しません。利用範囲を確認できない資料は再取得・外部送信せず、権利確認済みの自作要点に置き換えてください。

- 既定のオフライン生成と同梱記録の再生ではWeb・API通信はありません。`--refresh` は全件保留ならモデル呼び出し前に停止します。単独の `--model` は要点を外部送信するため、別途利用条件と費用の確認が必要です。
- 管理者が対象URLとGET取得を明示的に確認した場合のみ、リポジトリ内の該当行の `terms`、`reason`、`reviewed` を更新し、具体的な許容根拠 `permission_basis` と再確認期限 `expires`（日付はYYYY-MM-DD）を記入して `decision` を `allow` にします。入力カタログから許可を変更できません。
- IDと完全一致URL、方法、有効期間、ホスト、robots.txtを順に検査します。リダイレクトは拒否します。一部だけ取得できた場合は残りの旧取得日と保留理由を `*-research.json` に残します。

**P0-2　コマンドと説明の範囲**

内部の空白、引数、大文字小文字、全角と半角を保持します。既知のGitサブコマンドで区切りを失った場合はモデルが支持しても保留します。git-09は公式文書の revision range を参照し、範囲指定を省略した場合にHEADから到達可能な履歴を表示すると説明します。未統合の別枝を含む計3件と現在の履歴2件を隔離環境で区別します。

**P0-3　描画後の検査**

保存後のPPTXを再読込し、テキスト、演習、質問、表セル、グループ内の図形、グラフのラベル・値、ノートの段落を位置付きで列挙します。`*-factcheck.json` の `rendered_review` が指す `*-coverage.json` に、ページ、要素、抽出文、関連主張と出典、判定、理由を出力します。O-1の更新結果と英語版にも対応する確認表を出力します。

本文は位置・名前・文字列を照合し、欠落・変更時は検査を停止します。O-1の対象外の手編集は保持して未照合と表示します。固定見出し以外の補足は根拠と一致しなければ広めに保留するため、重複や非事実も含まれます。英語本文は承認対訳と日本語判定を継承します。画像内文字のOCR、図の矢印の意味、自由文すべての意味判定は行いません。`distribution_ready` は常に false です。手編集後の検査記録は編集前の版に対するもので、ファイルのSHA-256を照合してください。

**P0-4　保存記録の整合性**

`integrity` は記録全体（自身を除く）と照合ルール版をキー順で正規化し、SHA-256で結び付けます。要点・取得日時・版・本文・モデル・判定・理由の変更時は再生を停止します。照合ルールを変更した場合は `CHECK_POLICY` を更新してください。ハッシュは偶発的な変更の検知用で、発行者の署名ではありません。信頼できる原本を使用してください。旧記録は判定を未検証として扱います。値を手で再計算して承認せず、原本に戻すか根拠から再照合してください。

### P0の再現と回帰試験

```bash
python -m unittest discover -s tests -p test_p0.py -v
python -m unittest discover -s tests -v
PJT05_TEST_TEMPLATE="$PWD/../private/course-template.pptx" python -m unittest discover -s tests -v
python -m pjt05 git --record evidence/replay/git-research.json --public-demo --speaker-notes --verify-execution --output ../p0-git
python scripts/verify_o5_demo.py ../p0-course --template ../private/course-template.pptx --render
python scripts/verify_o6_demo.py ../p0-video
```

[独立査読への対応・検証記録](evidence/p0-verification.md)に改修前後の観測と限界を記載しています。リポジトリの既存動画・字幕、O-6以前の検証記録・出典一覧は改修前の履歴です。P0でgit-09を手動で再照合した結果、同梱記録の本文保留数はGit 9件、AI 6件です。新規APIによる再採点は行っていません。



### 生成モードと実装方針

- **保存済み記録モード**。記録済みの公式資料の要点から再生成します。既知の表現を照合し、判断できない表現は講師へ回します。APIなしで動作し、提出資料の再生成に使用しました。
- **Geminiモード**。公開資料から作成した要点を用い、Gemini APIで本文を整え、別の呼び出しで根拠と照合します。 `--refresh` は取得許可を確認した公式ページだけを取得して要点を更新します。LLMへの入力と出力は処理用のデータとして扱い、モデルの提案でコマンドや任意URLを実行しません。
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
- PPTX側のIDは、生成されたファイル内の要素を特定するための値です。ページ番号は表示上の目安です。部分更新では、PPTX固有識別子と要素名・文字列ハッシュを照合して対象を確認します。

### O-1：既存スライドの部分更新（候補確認 → 指定 → 別名保存 → 差分）

既存PPTXを全再生成せず、指定した主張IDの本文・出典・要確認表示だけを変更します。講座配布テンプレートを使った成果物は必ずリポジトリ外に保管します。

**入力**：この版で生成したPPTXと同時出力のclaim-map、新たに確認した一次資料の要点を含む新根拠JSON。対応表のPPTX固有識別子、スライドID、要素名・ID、本文等のSHA-256、リンクを照合します。旧版（識別子なし）のPPTX・対応表を無理に関連付けず、新版で保存済み調査記録から再生成してください。再生成によって旧PPTXの講師編集が引き継がれるわけではありません。

新根拠JSON（UTF-8）の形式は次のとおりです。対象範囲を主張IDで指定し、一次資料から確認した新しい値と要点を入力します。根拠原文の転載はしません。

```json
{
  "schema_version": 1,
  "topic": "git",
  "claims": {
    "git-03": {
      "claim": "Gitリポジトリを初期化するには「git init」コマンドを使用する。",
      "fact_slot": {
        "prefix": "Gitリポジトリを初期化するには「",
        "suffix": "」コマンドを使用する。",
        "value": "git init"
      },
      "evidence": {
        "source_id": "book",
        "title": "gittutorial",
        "url": "https://git-scm.com/docs/gittutorial",
        "locator": "Git公式チュートリアルの操作例",
        "retrieved_at": "2026-12-29T11:27:05+00:00",
        "primary": true,
        "notes": ["Gitリポジトリを初期化するには「git init」コマンドを使用する。"]
      }
    }
  }
}
```

例の取得日時は実行時に実際の出典記録から使用してください。下記のデモスクリプトは既存の取得日時を自動で引き継ぎます。新旧の値以外の文脈が完全一致し、新値が一次資料の要点と一致する場合に候補とします。明示的反証が確認済みの場合は、根拠の `contradicts` に旧主張への反証例を記録する方法もあります。事実項目の定義が曖昧、根拠不足、単なる言い換えの場合は `review` とし、自動で確定しません。既存の保存済み記録との照合であり、O-1コマンド自身がWeb全体から新情報を収集したり、自由記述を意味的に検証したりするものではありません。

**発注者向けデモ**：意図的にGitの初期化コマンドを誤記した下書きで、旧根拠はgit-push、新根拠はgittutorialの保存要点を使用します。新根拠には旧誤値を指定せず、値を抽出して検出します。

```bash
python scripts/prepare_o1_demo.py ../o1-input
python -m pjt05 git --record ../o1-input/old-research.json --template ../private/course-template.pptx --output ../o1-before
python -m pjt05 update-plan --pptx ../o1-before/git.pptx --claim-map ../o1-before/git-claim-map.json --new-evidence ../o1-input/new-evidence.json --output ../o1-plan.json
# ../o1-plan.json を開き、before/after、state、reason、対象スライドと要素を確認
python -m pjt05 update-apply --pptx ../o1-before/git.pptx --claim-map ../o1-before/git-claim-map.json --new-evidence ../o1-input/new-evidence.json --plan ../o1-plan.json --claim-id git-03 --output ../o1-after
```

候補の状態は `ready`（適用候補）、`unchanged`（変更なし）、`review`（根拠不足等）、`conflict`（競合）です。複数対象は `--claim-id` を繰り返し指定します。適用時に候補を再計算し、根拠や対象要素が変化していた場合は中止します。別PPTX、対象の手修正、要素消失、根拠不足、同じ更新の再適用、既存出力先への上書きは拒否します。対象外の手修正は保持し、主張要素が手修正されていた場合はR-2に未照合として明示します。

出力先は**存在しないディレクトリ**を指定します。

- `git-updated.pptx`：更新後（元PPTXと別ファイル）
- `claim-map.json`：更新後の主張・出典・判定・要素ハッシュ
- `review.html`：更新後のR-2講師確認レポート
- `diff.md` と `diff.json`：変更前後の主張・出典・判定・変更理由・対象要素

**一括検証**：同一スライドと別スライドの講師追記、元ファイルのSHA-256、その他のPPTX部品のバイト一致、再読込を検証します。

```bash
python scripts/verify_o1_demo.py ../o1-verification --template ../private/course-template.pptx
# 配布テンプレートなしの公開デモ
python scripts/verify_o1_demo.py ../o1-public --public-demo
python -m unittest discover -s tests -v
PJT05_TEST_TEMPLATE=../private/course-template.pptx python -m unittest discover -s tests -v
```

検証の狙いは「選択した主張だけの変更、未承認更新0件、対象外差分0件」です。詳しくは[O-1検証記録](evidence/o1-verification.md)を参照してください。現在は生成時に登録された単一runのテキスト・出典・要確認欄を対象とし、一般のPowerPointや表セル・図形への適用は未実装です。新根拠の意味・鮮度や事実項目の定義は講師が確認してください。

### O-2：編集できる図解・表・グラフ

指定2題材それぞれ30枚のうち4枚に、講師がPowerPointで編集できるネイティブ図形・接続線、表、グラフを配置します。画像化していません。出典へのリンク、主張、演習、確認問題を保持し、図表のあるページだけ本文下部を再構成します。

| 題材 | ページ／主張ID | 図表 |
| --- | --- | --- |
| GitとGitHub | 6 / git-04、21 / git-19 | ステージ・コミットの流れ、PRの関係（図解） |
| GitとGitHub | 9 / git-07 | 2ファイルを変更し1ファイルを追加した場合の状態（集合縦棒） |
| GitとGitHub | 28 / git-26 | .gitignoreの追跡済み／未追跡の違い（表） |
| AIエージェント | 10 / agents-08、11 / agents-09 | 判断・実行・観測のループ、ツール呼出しと結果（図解） |
| AIエージェント | 16 / agents-14 | 最大4回の反復予算と残り回数（折れ線） |
| AIエージェント | 18 / agents-16 | 観測結果と次の処理の例（表） |

図表は既存の調査記録に基づく題材別設定 [topics/visuals.json](topics/visuals.json) から生成します。数値は条件を明示した仮想演習であり、性能測定値ではありません。主張ID・タイトル・一次資料IDとURLが一致し、R-2が「支持される」のときだけ図表を生成します。図表の意味と設計例の妥当性は講師が別途確認してください。任意の題材や根拠からAIが自律的に図表の内容を考案する機能ではありません。

**再現コマンド（API不要）**：

```bash
python -m pip install -r requirements.txt
python -m pjt05 git --record evidence/replay/git-research.json --template ../private/course-template.pptx --output ../o2-output
python -m pjt05 agents --record evidence/replay/agents-research.json --template ../private/course-template.pptx --output ../o2-output
python scripts/verify_o2_demo.py ../o2-verification --template ../private/course-template.pptx
PJT05_TEST_TEMPLATE=../private/course-template.pptx python -m unittest discover -s tests -v
# LibreOffice (soffice)、PyMuPDF、NumPy を別途導入した環境で表示差分も確認
python scripts/verify_o2_demo.py ../o2-render-check --template ../private/course-template.pptx --render
# 配布テンプレートなしの公開デモ
python scripts/verify_o2_demo.py ../o2-public --public-demo
```

出力された `git.pptx` と `agents.pptx` をPowerPointで開き、表中のページを表示します。図解は各図形と接続線を個別に選択し、図形テキストや位置を変更できます。表はセルを選択して編集できます。グラフは「グラフのデザイン」→「データの編集」で埋め込まれたワークシートのデータを変更できます。グラフ下の注記と埋込データの出典・条件も確認してください。編集後は別名保存し、再度開いて確認してください。

- `*-visual-report.json`：生成・保留の理由、主張ID、図表設定、PPTX内の図形名とshape ID
- `*-claim-map.json`：主張・根拠・判定から図表まで追跡
- `*-review.html`：講師確認レポート（図表の種類・根拠・独立確認の注意）
- `verification.json`：一括検証結果（従来の図表なし版との照合、表示比較オプション）

`--no-visuals` で従来レイアウトを使えます。 `--visual-catalog PATH` で異なる図表設定JSONを指定できます。既存のO-1部分更新は図表のない主張では従来どおり動作しますが、図表付きの主張では本文だけ更新すると図表が古くなる恐れがあるため、候補を要確認として自動適用を停止します。PowerPointで講師が図表を編集した場合、生成時の図表メタデータは自動同期されません。

実行ログ、件数および制約は [O-2検証記録](evidence/o2-verification.md) を参照してください。配布テンプレートおよびその生成成果物は講座内限定のため公開GitHubには置きません。

### O-3：スライドのコマンド・コードの隔離実行検証

発注書の任意要件 O-3 に対応します。既定の生成経路（O-2含む）を変えず、明示的な指定で配布テンプレート上に編集可能な実行例と前提・期待結果を追加し、実際のPPTXを読み直して照合・実行します。出典のファクトチェック（M-4）とは別判定です。

| 題材 | 実行例（ページ） | 検証する挙動 |
| --- | --- | --- |
| GitとGitHub | 5・7・8・10・11・13・16・17 | init/clone、status、diff、commit、log、switch、fetch、push |
| AIエージェント | 15・22 | 反復停止条件、出典ID許可リスト（Pythonによる模擬例） |

**必要環境**：Python仮想環境と依存ライブラリに加え、Linuxのユーザー／ネットワーク名前空間を利用できる環境、システムの Git、Python 3、util-linux (unshare)、bubblewrap (bwrap。--size と --disable-userns に対応した版)。例えば Debian/Ubuntu ではパッケージを導入します。実行時は管理者権限不要です。名前空間を制限したホストでは隔離起動に失敗する場合があります。その場合は安全設定を緩めず、対応したLinux VM等で再実行してください。Windows/macOSネイティブ環境は未検証です。

```bash
sudo apt-get install bubblewrap util-linux git python3
python -m pip install -r requirements.txt
python -m pjt05 git --record evidence/replay/git-research.json --template ../private/course-template.pptx --verify-execution --output ../o3-output
python -m pjt05 agents --record evidence/replay/agents-research.json --template ../private/course-template.pptx --verify-execution --output ../o3-output
python -m pjt05 verify-execution --pptx ../o3-output/git.pptx --claim-map ../o3-output/git-claim-map.json --output ../o3-recheck
```

- `--execution-examples` は実行例の生成のみ、`--verify-execution` は実行例生成と隔離検証。既存PPTXに対しては `verify-execution` サブコマンドを使用します。
- `*-execution-report.json` / `execution-report.json` は、入力PPTXのSHA-256、主張ID、ページ、掲載コード、前提、期待結果、実際の終了コード・標準出力・標準エラー・観測値、判定、時間を収録します。
- `*-review.html` / `review.html` のO-3欄から結果を確認できます。R-2の要確認判定は、実行が成功しても自動で解除しません。
- `passed` は終了コードと期待する挙動の両方が一致、`failed` は不一致または時間超過、`blocked` は主張・出典・PPTX要素等の競合、`unavailable` は隔離起動不可、`not_requested` は例未掲載または適合しない主張、`not_applicable` は登録対象外です。失敗・拒否・隔離不可または再検証で成功0件の場合は終了コード2です。検証は元PPTXに書き込みません。

安全設計：承認カタログ [topics/execution.json](topics/execution.json) と主張・出典・実行例・前提・期待結果・要素IDおよびハッシュを厳密に照合し、固定例だけを許可します。各例はネットワーク名前空間・別のファイルシステム・空の環境変数から開始し、ホストの作業リポジトリ、ホーム、認証情報をマウントせず、実行ランタイムは読み取り専用とします。Gitのfetch/pushは隔離内のローカルbareリポジトリのみを使い、実際のGitHubには接続しません。Python例もLLM/APIを呼ばない模擬例です。CPU・メモリ・ファイルサイズ・時間を制限し、隔離不能時にホスト実行へフォールバックしません。汎用の未信頼コード実行基盤ではありません。カタログとワーカーは信頼済みのプログラムとしてレビューする必要があります。O-1は実行例付き主張の自動適用を保留します（コード・期待値の同期が必要なため）。

**発注者向け一括検証（API不要）**：

```bash
python scripts/verify_o3_demo.py ../o3-demo --template ../private/course-template.pptx
# LibreOffice と PyMuPDF がある場合、全60枚をPDF化し、変更10枚のPNGも保存
python scripts/verify_o3_demo.py ../o3-render-check --template ../private/course-template.pptx --render
python scripts/verify_o3_demo.py ../o3-public --public-demo
PJT05_TEST_TEMPLATE=../private/course-template.pptx python -m unittest discover -s tests -v
```

`verification.json`、`baseline/`、`examples/`、`*-recheck/`、`negative/` を確認してください。意図的に編集した例と偽装ハッシュでも適用拒否されること、終了コード0でも挙動が違えば不合格になること、無効なコマンドが不合格になることを再現します。詳細は [O-3検証記録](evidence/o3-verification.md) へ。配布テンプレートと講座内生成物は公開GitHubに置きません。

### O-4：各スライドの講師ノート（話す要点と出典）

発注書の任意要件O-4に対応します。既存のスライドの見た目を変えず、PowerPointの標準ノート欄へ講師用の話す要点、演習、発問、出典を追加します。指定2題材の表紙・進め方・まとめを含む各30枚が対象です。

- 本文27枚は主張ID、本文、出典ID・資料名・該当箇所・取得日時・リンク、保存済み照合結果と理由を結び付けます。照合が「支持されない」「確認できない」の本文は未確認の案として記載し、読み上げる前に元資料を確認するよう明示します。
- 題材別の説明の仕方・演習の促し方は [topics/speaker-cues.json](topics/speaker-cues.json) の54件から選択します。主張・タイトル・出典ID・URLが一致しない場合は保存済みカードの演習・発問と確認手順に切り替え、新たな事実や出典を推測しません。これはLLMによる自由な台本生成ではなく、既存の調査記録・構成を再利用する決定的な生成です。
- 表紙・進め方・まとめは学習目標・講義構成・振り返りの要点と、生成時に用いた代表的な構成用出典を記載します。個別の主張との照合は本文ページで確認してください。
- O-2図表・O-3実行例が掲載されているページでは、図表の前提や実行例の期待結果を説明するための補足をノートに追加します。実行結果はO-3レポートを参照します。
- O-1の自動更新時は、生成時のノート本文・書式・出典リンクが一致する場合に限って対象ノートも更新します。手修正されている場合は更新を保留し、他ページの追記を保持します。更新後の演習・発問の適合性は講師の確認事項です。図表・実行例付き主張の自動更新保留は従来どおりです。

**発注者の手順（外部API不要）**：PowerPointで開き、標準表示の下部「ノート」を展開、または「表示」→「ノート」で確認します。発表者ツール・ノート表示で内容を確認し、ノートを編集して別名保存できます。配布テンプレート・生成物はリポジトリ外に置いてください。

```bash
python -m pjt05 git --record evidence/replay/git-research.json --template ../private/course-template.pptx --speaker-notes --output ../o4-output
python -m pjt05 agents --record evidence/replay/agents-research.json --template ../private/course-template.pptx --speaker-notes --output ../o4-output
python -m pjt05 verify-notes --pptx ../o4-output/git.pptx --claim-map ../o4-output/git-claim-map.json --output ../o4-recheck
```

`--speaker-notes` を指定した場合だけノートを生成します。O-3も同時に実行する場合は上記生成コマンドに `--verify-execution` を追加します（Linux隔離環境が必要）。出力先は新規ディレクトリを推奨します。検証コマンドは元PPTXを書き換えません。

- `*-notes-report.json` / `notes-report.json`：入力のSHA-256、ページ、主張ID、ノート本文と出典リンク・書式の照合結果（matched/conflict）、件数
- `*-claim-map.json`：全ページのノート段落、出典と本文・書式の識別ハッシュ
- `*-review.html` / `review.html`：R-2の各ページにO-4ノート概要と出典を表示
- `verify-notes` の終了コード0は全ページ一致、2は競合、1は入力等のエラーです。PowerPointでノートを編集した場合も一致しなくなることは正常で、編集内容を誤りと断定しません。書式を含む保守的な照合のため、別アプリで保存し直しただけでも競合する可能性があります。

**一括デモ（O-3のLinux隔離環境が必要）**：

```bash
python scripts/verify_o4_demo.py ../o4-demo --template ../private/course-template.pptx
# LibreOffice と PyMuPDF がある場合、通常スライドとノートページをPDF化
python scripts/verify_o4_demo.py ../o4-render --template ../private/course-template.pptx --render
python scripts/verify_o4_demo.py ../o4-public --public-demo
PJT05_TEST_TEMPLATE=../private/course-template.pptx python -m unittest discover -s tests -v
```

`notes/` のPPTX、`*-notes-readback.md`（実際のPPTXから読み直した全ノート）、`verification.json`、`negative/`、`partial-update/` を確認します。ノートの誤差や講師編集を検知して止める例、対象スライドとノートだけを部分更新する例も再現します。詳細は [O-4検証記録](evidence/o4-verification.md) を参照してください。

### P0版の調査記録から再生成する

P0で更新した[Gitの調査記録](evidence/replay/git-research.json)と[AIエージェントの調査記録](evidence/replay/agents-research.json)を同梱しています。出典の書誌情報、公開一次資料を要約した記録、確定した本文、照合結果を収録しています。講座配布テンプレートはリポジトリ外の所定の場所に置いてください。

```bash
python -m pjt05 git --record evidence/replay/git-research.json --template ../private/course-template.pptx --output ../pjt05-replay
python -m pjt05 agents --record evidence/replay/agents-research.json --template ../private/course-template.pptx --output ../pjt05-replay
```

これらのコマンドはAPIキーやAPI呼び出しを必要としません。git-09の根拠と判定は旧通し実行から更新しています。

### 公式情報を再取得して生成する（取得許可の登録後のみ）

Gemini APIを使う場合は、プロジェクトの課金・データ利用条件を確認し、`GEMINI_API_KEY` を環境変数で設定してください。実動作確認に使用したのは Gemini 3.1 Flash-Lite です。

```bash
python -m pjt05 git --model gemini-3.1-flash-lite --refresh --max-llm-calls 26 --template ../private/course-template.pptx --output ../pjt05-live
python -m pjt05 agents --model gemini-3.1-flash-lite --refresh --max-llm-calls 26 --template ../private/course-template.pptx --output ../pjt05-live
```

以下はP0改修前の調査、本文生成、照合、配布テンプレートへのPPTX出力の実績です。成功した実行で記録されたトークンをGeminiの公開標準単価で換算した推計値です。実際の請求額は別途確認してください。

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

## O-5: 同じ内容の英語版（英語圏の受講生向け）

発注書 O-5 の「同じ内容の英語版スライドを生成する」に対応する。
O-4の指定2題材、各30枚・27主張を対象に、保存済み調査結果に対してレビュー可能な英訳辞書
`topics/english.json` を用意した。英語版は画像化せず、日本語版PPTXのテキスト、
表、図解、グラフのラベルと埋め込みExcelの文字列、PowerPoint標準講師ノートを直接編集する。
元の主張ID・スライドID、順序、配置、図表オブジェクト、グラフの数値・数式・
ワークシート、実行コード、出典URL、取得日時、R-2判定を維持する。
英語が長くなる場合はフォントサイズを調整し、ページ内で読めるようにする。
コースロゴ等の配布テンプレート由来のマスター素材は翻訳せずそのまま残す。

### 発注者向け再現（APIキー不要）

配布テンプレートは講座から別途入手し、リポジトリ外に置く。
出力先もリポジトリ外の未作成ディレクトリとする。

```bash
python -m pip install -r requirements.txt
python scripts/verify_o5_demo.py ../private/o5-demo --template ../private/course-template.pptx --render
# 配布テンプレートがなくても公開版で機能を確認可能
python scripts/verify_o5_demo.py ../private/o5-public --public-demo
```

`--render` は LibreOffice (soffice) と PyMuPDF が必要。なしでもPPTX内部の照合を行う。
両題材の日本語版生成とO-3の隔離実行検証、O-4のノート検証、英語版生成・保存後再読込、
バイリンガル対応表との照合、異常系（日本語ノート編集・別の対応表・英語編集）までを一括で実行する。
外部APIへの新規アクセスはない。

個別手順（gitの例。agentsに置換すると第3回も同様）：

```bash
python -m pjt05 git --record evidence/replay/git-research.json --template ../private/course-template.pptx --verify-execution --speaker-notes --output ../private/o5-ja
python -m pjt05 english-version --pptx ../private/o5-ja/git.pptx --claim-map ../private/o5-ja/git-claim-map.json --output ../private/o5-git-en
python -m pjt05 verify-english --pptx ../private/o5-ja/git.pptx --claim-map ../private/o5-ja/git-claim-map.json --english-pptx ../private/o5-git-en/git-en.pptx --english-map ../private/o5-git-en/english-map.json --output ../private/o5-git-verify
```

| 出力 | 確認する内容 |
|---|---|
| `japanese/{git,agents}.pptx` | O-4までの元の日本語版。各30枚 |
| `{git,agents}/{git,agents}-en.pptx` | 英語版。本文・ノート・図表はPowerPoint上で編集可能 |
| 各題材の `english-map.json` | 日英本文・演習・質問・判定理由・ノート・根拠・対象ID・コード・図表の追跡 |
| 各題材の `comparison.html` | ブラウザでスライドごとの日英比較。見出しを展開して確認 |
| 各題材の `notes-readback.md` | 保存した英語PPTXから読み直した講師ノート |
| `verify-{git,agents}/english-verification.json` | passed=true、27主張／30ノート／4図表、コード8件または2件 |
| `render/`・`notes-pages/` | --render時の全スライドPDF・全ノートページPDF |
| `negative/`・`verification.json` | 異常系と全体検証結果 |

英語版の確認例：git-03 は git init と git clone を説明するが、保存済み根拠には
git clone の記述がないため、英語版にも **Not verified** と赤色の確認表示、
ノートにも未確認の注意が残る。agents-14 は仮想例として上限4回、残り4→3→2→1→0を描画し、
数値と仮想演習の注記を保持する。Gitの8例、AIエージェントの2例はコードを一字も変えず、
日本語版生成時にO-3の承認済みコードを実際に実行して検証する。

### 適用範囲・安全側の動作

今回の英語版は、発注者指定2題材の保存済みO-4構成専用。
任意のテーマや更新済み本文の翻訳をLLMに任せる機能ではない。
`topics/english-baseline.json` は公開デモと配布テンプレート版双方で一致する
教材本文・出典・判定・ノート・図表・実行例の正規化ハッシュで、追加・改変された教材を誤って
古い英訳に置換しない。O-1で更新した日本語版、独自の講師編集、異なる調査記録、O-4ノート欠落、
別のPPTX用claim-mapの入力は停止する。新しい根拠・教材を英訳するには、日本語版を検証した上で
英訳辞書と基準ハッシュを再レビューする。O-1は日本語版に適用し、英語版は別ファイルとして生成し直す。
英語版対応表はO-5専用で、既存日本語claim-mapを置き換えない。

`verify-english` は、元日本語版から期待される英訳を再構成し、保存済み英語版と
テキスト・ノート・リンク・ネイティブ図表・テンプレートマスター・数値・セル・コードを照合する。
入力PPTXと対応表は書き換えない。PPTXを講師が意図的に編集した場合も
生成時の検証結果は適用されず再照合で差異を示す。
同等性は人が読み比べられる日英対応と機械的な保持検査で担保する。
第三者ネイティブ講師による英訳校閲、Microsoft PowerPoint実機表示、新規外部APIによる根拠更新は未実施。

### O-6：使い方と効果を示すデモ動画

**[デモ動画（MP4・3分51秒）](demo/pjt05-demo.mp4)** ｜ [字幕・章構成](demo/transcript.md) ｜ [実行・評価結果](evidence/o6-demo-results.json) ｜ [動画検証](demo/video-verification.json) ｜ [回帰・再現検証記録](evidence/o6-verification.md)

公開可能な自作テンプレートによる実行記録を編集した字幕付き・無音の動画です。配布テンプレート、そのテンプレートを用いたPPTX、講座内限定資料、認証情報は動画にもリポジトリにも含めません。公開版での再生成、講師確認レポートの該当箇所、年度誤記（検証専用メタデータ）から部分更新、Gitコマンド誤記の修正、編集可能な図表、隔離実行、講師ノート、英語版、R-1、ハイブリッド照合、2題材の実測結果を収録しています。

動画は画面録画ではなく、実行したCLIのコマンド・出力記録、生成PPTXからのPDF描画、確認HTMLからの要点抽出を編集したものです。画面内の省略コマンドは上記O-1の完全な手順を参照してください。字幕で説明しており、音声はありません。

**再作成（新規外部API不要）**

- Python 3.12、Git、O-3の隔離実行が可能なLinux環境（O-3の要件を参照）
- LibreOffice（`soffice`）、FFmpeg/ffprobe（H.264/libx264）、Noto Sans CJK JP
- フォントのパスが違う場合は環境変数 `PJT05_VIDEO_FONT` と `PJT05_VIDEO_BOLD` に日本語フォントのパスを設定
- HTMLの実ブラウザ画像を使う場合のみ、Chromium実行ファイルを `PJT05_VIDEO_CHROMIUM` に設定する。通常はHTML DOMから要点を抽出する（実際のブラウザ画面とは区別）。

```bash
python -m pip install -r requirements-demo.txt
python scripts/verify_o6_demo.py ../o6-demo
# 動画用依存・描画なしで公開デモと検証だけ実行
python scripts/verify_o6_demo.py ../o6-check --collect-only
```

未作成のリポジトリ外ディレクトリを指定してください。出力の `pjt05-demo.mp4` を開くと動画を確認できます。
`results.json` は実測値、`report-extract.json` はHTMLの要確認リンク・見出し・項目、
`video-verification.json` は画素数・長さ・形式・デコード検査とSHA-256、
`transcript.md` は章ごとの字幕、`o5/` は日本語・英語版とO-2〜O-5の検証、`year/` と `o1/` は部分更新を示します。
動画の生成速度・動画ハッシュはソフトウェア版・実測時間により変わりますが、教材・照合結果は同じ保存記録から再現できます。
動画は17章、1280×720、H.264、15fpsです。FFmpegで全フレームをデコード検査します。

取得年のテストは保存済みのgittutorialの取得日時に基づき、年を1つ戻した既知の誤記を反証例として用意します。
あくまで検証用のメタデータで、Gitの技術的事実や新規Web取得結果を装いません。実際の教材の誤記についてはO-1のgit push→git initも動作させます。
固定の誤り24件を出典リンクのみ（警告なし）と保存要点照合ありで比較し、警告の増加を示します。正しい言い換え4件も保留されたことを併記し、意味的な検出精度及び人間のレビュー時間削減率とは区別します。

RC1の動画には、公開版60枚に対するR-1の再実行と、保存済みハイブリッド比較の集計を収録しています。
動画で使う素材はこのリポジトリの自作生成デッキ、要点、照合結果と自作の動画UIのみです。
追加依存の利用条件：Pillow（HPND）、PyMuPDF（AGPL-3.0または商用ライセンス。再生成用に独立したツールとして利用し、ライブラリを同梱しない）、lxml（BSD系）、Playwright（Apache 2.0、任意）、LibreOffice（MPL 2.0等）、FFmpeg（ビルドによってLGPL/GPL等）、Noto Sans CJK（OFL 1.1）。各自の環境でライセンス条件を確認してください。

## P1-1 続編：根拠箇所の特定＋LLM意味照合

P1のオフライン意味照合に、保存要点から根拠を選ぶモデルと、その選択済み要点だけで主張を照合するモデル呼び出しを追加しました。**Gemini実測済み（2026-12-29、GitHub Actions）**。モックでの回帰と実測の精度は混同しません。結果は [実測報告](evidence/p1-grounded-verification.md) と [全回帰記録](evidence/p1-grounded-regression.md) を参照してください。

- 保存済みの教材本文を変更せず、複数要点がある場合は最大4件をIDで選定。要点が1件の場合はその1件を候補として渡します。照合担当への入力には前段の判定や正解ラベルを含めません。
- 主張全体の対象・数値・単位・時期・条件・否定・量化を照合し、すべて成立なら支持、明示的矛盾なら反証、それ以外は要確認。既存の明確な反証、矛盾、注入検知、コマンド区切り検知はモデルで上書きしません。
- 確定判定の根拠IDは選択された要点からのみ許可し、モデル生成の引用を信頼しません。根拠テキスト・文字位置・SHA-256・出典URLと節名を保存し、R-2確認レポートに表示します。再生時に入力・選択・根拠の整合性を検査します。O-1で変更した主張の旧根拠位置は破棄します。
- 文字位置は**保存済みの独自要約内**の位置（Unicode文字単位、0始まりの半開区間）であり、一次資料原文のページ内位置ではありません。要約の正確さや選定から漏れた反証、意味判断の誤りを完全に保証するものではありません。確定判定は講師による原資料確認の代替ではありません。
- P1のモデルバッチで保護された主張を除外すると末尾の有効な応答が反映されない不具合も修正しました。同一モデルで旧方式を比較する場合は、この集計不具合を修正した単段方式を使用します。

### 固定評価（キー不要の改修前再計測）

```bash
python evaluation/grounded_run.py baseline --out ../grounded-baseline
```

[基準計測](evaluation/grounded-baseline-summary.json)：固定holdout 120件、旧P1は100/120 (83.3%)、誤支持0件、正例の保留率22.5%。実教材は日本語27件×2＝54件の保存済み本文。歴史的なモデル記録では39件支持・15件保留、P1オフライン再照合では1件支持・53件保留。実教材には独立した正解ラベルがないため、支持件数の増加を精度改善とはみなしません。holdoutは各ケースが単一の要点で、根拠選定能力の評価は複数要点を含む実教材と開発テストに依存します。固定データの分離・限界は [評価プロトコル](evaluation/PROTOCOL.md) を参照してください。

### Geminiによる改修前後の比較・教材再生成（有料APIになり得る）

キーはシェル環境変数 `GEMINI_API_KEY` またはリポジトリの GitHub Actions Secret に設定し、チャット、Git、README、コマンド引数、ログに書かないでください。公開済み要点・主張だけ送信し、講座限定資料やテンプレートは送信しません。モデルは従来の実績モデルを指定。利用規約・課金条件を確認してから明示的に実行してください。試行上限100回（通常はそれ未満、再試行を含む）は金額上限ではありません。実際のトークン数・モデル・呼び出し回数・時間を記録し、実費は利用者の請求画面で確認します。

```bash
# GEMINI_API_KEY を安全に環境変数に設定した後に実行
python evaluation/grounded_run.py live --out ../grounded-comparison \
  --model gemini-3.1-flash-lite --compare-model --max-calls 100
# 同じ評価で得た各題材の判定を再利用：新規API料金なし
for topic in git agents; do
  python -m pjt05 "$topic" --record "../grounded-comparison/$topic-grounded-record.json" \
    --template ../private/course-template.pptx --speaker-notes --output ../grounded-decks
done
# 単独で新たに再照合するときだけ（別途API呼び出しあり）
python -m pjt05 git --record evidence/replay/git-research.json \
  --grounded-model gemini-3.1-flash-lite --max-llm-calls 20 \
  --public-demo --output ../grounded-git
```

比較は同一174件・同一保存根拠・同一モデルで、P1オフライン、P1単段モデル、新方式を分けて集計します。入力は固定シードで並べ替え、正解を送信しません。結果は `live-result.json`（混同行列・誤支持・各クラス再現率・要確認率・根拠提示率・教材判定分布）、`live-transcript.json`（応答・トークン・中断時の部分記録）、`p1-model-result.json`、各題材の再生成用JSONです。中断時は部分記録のみで、成功を報告しません。目標は重大な誤支持0、正例の保留/否定20%以下、確定判定の根拠提示率95%以上。モデル応答は揺らぐため一回の計測だけで一般化しません。

GitHub Actionsを使う場合はリポジトリの **Settings → Secrets and variables → Actions → New repository secret** で名前を `GEMINI_API_KEY` として登録します。専用ブランチ `feature/p1-grounded-llm` で `evaluation/run-gemini.request` を新規作成または更新したコミットのみが評価のトリガーです。キー登録まではトリガーファイルを作成しません。mainへのマージ不要。結果はActionsの `grounded-comparison` 成果物から取得します。


### 実測結果（2026-12-29、Gemini 3.1 Flash-Lite）

[Actions実行 #1](https://github.com/ryotamatsuki/aie2026-pjt05/actions/runs/52535993285) は成功、固定174件を同一モデル・同一根拠で比較。

| 独立評価120件 | P1オフライン | P1単段Gemini | 二段階Gemini |
|---|---:|---:|---:|
| 三値正答率 | 83.3% (100) | 96.7% (116) | 94.2% (113) |
| 誤支持 | 0 | 0 | 0 |
| 支持／反証の再現率 | 77.5%／72.5% | 100%／100% | 100%／100% |
| 不足の再現率 | 100% | 90% | 82.5% |
| 正例の保留・否定 | 22.5% | 0% | 0% |
| 確定判定の位置・ハッシュ付き根拠 | —（要点番号のみ） | —（要点番号のみ） | 87/87 (100%) |

実教材54件：P1オフライン1支持／53保留、単段36支持／1反証／17保留、二段階35支持／19保留。二段階は35の確定判定すべてに根拠、19保留中15件にも部分根拠。正解未付与の教材では精度向上・講師時間短縮を断定しない。二段階は旧オフライン比10.8ポイント上昇、同一Gemini単段比2.5ポイント低下。情報不足を誤って反証にする7件が残る。API試行88回（新61、旧27、再試行含む）、入力67,831・出力18,643トークン、合計1005.728秒。実費未計測。二段階の既定採用は保留し、実装を選択可能な方式として維持する。

実測の再現（新規APIなし、同じ予測の再生と再集計であり、新たな生成ではない）：

[Actions実行 #1](https://github.com/ryotamatsuki/aie2026-pjt05/actions/runs/52535993285) の grounded-comparison ZIPをリポジトリ外の `../grounded-comparison` に展開してください。生のモデル入出力は公開Gitの恒久コミット対象外です。Actions成果物の保持期間は14日（2027-01-12まで）なので、必要に応じて利用者の非公開領域に保存してください。公開Gitには全判定結果・単段の処理済み結果・検証記録を保存します。

```bash
(cd evaluation/grounded-live && sha256sum -c SHA256SUMS)
python evaluation/grounded_run.py replay --out ../grounded-replay \
  --trace ../grounded-comparison/live-transcript.json \
  --prior-result evaluation/grounded-live/p1-model-result.json
for topic in git agents; do
  python -m pjt05 "$topic" --record "../grounded-replay/$topic-grounded-record.json" \
    --template ../private/course-template.pptx --speaker-notes --verify-execution --output ../grounded-decks
done
```

全174件の判定・集計、両題材の再生成用JSONが実測と一致。実測記録で公開・配布テンプレート双方を再生成し、各27件の本文・照合・根拠・R-2、各30枚のノート、各4図表、Git8件・AI2件の隔離実行を確認した。単体・回帰テスト57/57（公開デモと配布テンプレートそれぞれ）に合格。O-1〜O-6の承認済み旧版の回帰は別に実施した。

## P1-1 ハイブリッド意味照合（実験的オプション）

単段の主張全体判定と、全保存要点から各主張要素を支持／明示反証／不足に分類する別呼出しを組み合わせる。前段判定を要素判定へ渡さない。反証には同一対象に関する明示的な対立根拠を要し、根拠不足を反証にしない。要素の元の主張内の位置・網羅性、根拠ID、対立文字列の実在、判定一致を検査し、欠落や不一致は保留する。確定判定の根拠は保存要点から復元し、R-2に各要素を表示する。原資料の逐語位置ではない。モデルの要素判定そのものの正確さまでは保証しない。

```bash
python -m pjt05 git --record evidence/replay/git-research.json --hybrid-model gemini-3.1-flash-lite --max-llm-calls 20 --public-demo --output ../hybrid-git
```

新規120件を事前固定し、既存データとはURL分離した。[評価プロトコル](evaluation/hybrid/PROTOCOL.md)。実教材54件も比較。正解を入力に含めず、ChatGPTによる一次資料確認・仮ラベルと別Geminiモデルによる独立判定の一致を確認。不一致は未確定として全件集計と合意セットを併記する。人間のラベル付けではない。

実行前に既存のGemini APIキーを環境変数またはGitHub Actions Secretで設定する（課金があり得る）。Actionsは専用ブランチで `evaluation/hybrid/run.request` を変更したときだけ起動。単回の試行上限は採点30＋比較115、計145（再試行込み）。実費は請求画面で確認する。

```bash
python evaluation/hybrid_run.py --out ../hybrid-results --model gemini-3.1-flash-lite --audit-model gemini-3.5-flash-lite --max-calls 115 --max-audit-calls 30
```

成功済みのAPI応答を出力先の `checkpoint/` に保存します。同じ出力先で再実行すると、モデル・指示・入力・応答スキーマが一致する応答を再利用します。Actionsで中断した場合は `run.request` に `resume_run=<前回のrun ID>` を記載すると、その実行のチェックポイントを引き継げます。HTTP 503で再試行が尽きたバッチは小分けにし、API試行上限は各実行に適用されます。

### 独立採点と比較の結果

[GitHub Actions の実行記録](https://github.com/ryotamatsuki/aie2026-pjt05/actions/runs/52562521054)と、[全体の集計](evaluation/hybrid/live/live-summary.json)・[新規120件の明細](evaluation/hybrid/live/live-holdout.tsv)・[実教材54件の明細](evaluation/hybrid/live/live-lecture.tsv)を参照してください。

事前固定したChatGPTの暫定ラベルと、ラベルも比較対象の出力も見ていないGemini 3.5 Flash-Liteの独立採点は、新規120件中114件で一致しました。比較対象の３つのモデル方式はいずれもGemini 3.1 Flash-Liteを使用しています。二段階方式は今回は８件ずつ処理しました。

| 方式 | 暫定ラベル120件との一致 | 独立採点との合意集合での一致 | 誤支持（暫定ラベル基準） | 支持すべき例の保留・反証 | 実教材54件の支持／反証／保留 |
| --- | ---: | ---: | ---: | ---: | ---: |
| P1オフライン | 40/120（33.3%） | 36/114（31.6%） | 0 | 100.0% | 1／0／53 |
| 単段Gemini | 117/120（97.5%） | 113/114（99.1%） | 0 | 0.0% | 44／0／10 |
| 二段階Gemini | 110/120（91.7%） | 108/114（94.7%） | 1 | 10.0% | 38／0／16 |
| ハイブリッド | 112/120（93.3%） | 109/114（95.6%） | 0 | 17.5% | 36／0／18 |

ハイブリッドは、誤支持０件、支持すべき40件のうち保留７件（17.5%）、確定74件すべてに保存要点への参照があり、３つの事前目標を達成しました。全体の一致率は単段方式が最も高く、ハイブリッドでは情報不足を反証にした件数が単段の３件から１件に減りました。参照の有無と、参照先が主張を意味上裏づけているかは個別に評価します。

実教材の独立採点は54件すべて有効で、36／1／17（支持／反証／保留）でした。各方式と独立採点の一致は単段44件、二段階46件、ハイブリッド44件です。一次資料を要約した保存要点に基づく比較であり、人間の正解ラベルや講師の作業時間は計測対象外です。新規120件にも公式10ページ内で論点を共有する例が含まれます。

### 実教材の出力を再生成する

公開デモの再生成にはAPIキーが不要です。配布テンプレートが手元にある場合は `--public-demo` を `--template /path/to/course-template.pptx` に置き換え、リポジトリ外へ出力してください。

```bash
for topic in git agents; do
  python -m pjt05 "$topic" --record "evaluation/hybrid/live/$topic-hybrid-record.json" \
    --public-demo --speaker-notes --verify-execution --output ../pjt05-hybrid-replay
done
```

公開デモ・配布テンプレートの回帰テストは各66件が通過しました。両題材で新方式の保存記録から各30枚を再生成し、既定の方式は同じ入力で分岐前の出力と照合しました。全174件の集計と教材記録のAPIなし再現結果は[検証記録](evaluation/hybrid/live/verification.json)を参照してください。新方式はCLIで選択できる実験的オプションです。

## R-1 見た目の検査・修正と講師確認

`layout-check` はLibreOfficeで既存PPTXを描画し、PNG・PDFの文字位置・PPTXの図形を使って、文字のはみ出し、文字枠の重なり、予定領域の空白、基準レイアウトとの差を調べます。画像化には LibreOffice と、`requirements-demo.txt` にある Pillow・PyMuPDF が必要です。既存の生成コマンドと同じ保存用調査記録から、公開デモと配布テンプレートのどちらでも使えます。

```bash
python -m pjt05 layout-check ../review/git-edited.pptx \
  --reference ../review/git-approved.pptx --repair --output ../review/git-layout
```

- `--reference` には同じ題材・スライド構成で見た目を確認済みの基準PPTXを指定します。基準を省略した場合は文字枠の交差とページ外を確認します。
- `--repair` は図形ID・名前・本文が一致するテキスト要素の位置、寸法、文字サイズを基準から復元します。再描画で指摘が減り、ページの画像差が増えない場合に `repaired.pptx` を保存します。
- `layout-review.html` で検出時の画像と修正案を確認します。`layout-report.json` に検出・修正・残件を記録します。残件がある場合の終了コードは２です。図表の細部、テンプレートそのものの編集、修正を反映するかどうかは講師が確認します。
- R-2の要素別判定から保存要点へ移動できます。対応を確認済みの出典は公式資料の節へ直接移動し、その他は従来の出典ページと箇所名を使います。

実教材２題材の60枚に４種類・計８件の崩れを入れ、すべてを復元しました。スライド画像、本文、講師ノートの照合と、確認・修正時間のパイロットの条件は [R-1検証記録](evidence/p2-review-verification.md) を参照してください。

### RC3 発注者の成果を起点にしたロードマップ
最上位の成果は「AI技術の変化に対応した、信頼できる講義資料を、講師が最小限の確認・修正で使えるようにする」こと。機能の有無だけでなく誤支持、重大疑義の見逃し、必須確認の負荷、教育品質、対象外保持を評価する。
- [P0 固定評価計画](evidence/rc3/roadmap/p0.md)／[評価プロトコル](evaluation/rc3/roadmap/protocol.json)
- [P1 実資料の取得・版比較試行](evidence/rc3/roadmap/p1.md)：取得許可を確認した固定版6資料、歴史的事例6件、O-1の評価用部分更新4回。最新版・独立精度・講師時間は未測定。
- [P2 講師確認の優先順位改善](evidence/rc3/roadmap/p2.md)：凍結記録の公開日本語60枚で必須確認表示271→123（54.6%減）。本文の必須確認15・全要素1,273・元判定を保持。時間短縮率や事実判定精度の改善とは異なる。日英・配布テンプレート版の比較も[保存](evidence/rc3/roadmap/p2-comparison.json)。
- [P3 教育品質の比較実験](evidence/rc3/roadmap/p3.md)：一段生成、RC2、演習・解説改善候補。モデルによる匿名採点の試行で、実講師評価ではない。
- [P4 講師用入口](evidence/rc3/roadmap/p4.md)：`python -m pjt05 workflow git --public-demo --output ../git-review`。配布テンプレート版は `--template`、能動検索は明示的に `--research`。既存資料の更新は別途候補確認と選択が必要。
  - P3実測（モデルの7項目採点・参考値）：A/B/Cの平均はGit 3.95/2.81/4.52、AIエージェント3.00/2.67/5.00。初回採点失敗、保存候補を用いた再採点成功。Cの必須確認表示は176件（P2は123件）。候補に留め、標準採用・独立品質向上の断定はしない。図表品質・実授業効果は未測定。[明細](evidence/rc3/roadmap/p3-results.json)
- [P5 最終回帰記録](evidence/rc3/roadmap/p5-verification.json)：公開・配布テンプレートそれぞれ83/83、日英120枚、O-1対象外保持、R-1各8/8復元・残件0、凍結120/108件の再集計一致。実API通し実行とは区別する。
- [P6 現時点の統合判断](evidence/rc3/roadmap/p6-decision.md)：統合保留。最上位の発注者課題に対し、現行資料のTavily→取得許可→意味照合の通し検証、独立事実精度、教育品質・講師負担の両立を残す。提出用PDFはRC2版のまま。

### RC3 後続改善：現行資料・意味照合・部分更新（2026-12-30）
[詳細報告](evidence/rc3/current/report.md)。Tavilyで文書系列を発見し、事前許可・版固定のGitHub Contents APIで11/11公式資料の実バイト取得・ハッシュ検証。原文を外部LLMに送信しない。新規30件の限定比較で2モデル30/30、誤支持0（単段の両モデルも30/30、一般精度ではない）。15保留のうち7件が合意支持、範囲確認後の5件を候補化し、2件の根拠更新（git-12/16）を両テンプレートで試験。実行例付き3件は適用保留。教育は説明進行案20件に限定したD候補で必須表示125件（標準123、全解説C176）。実講師の作業時間未測定。main変更なし。
- 広い評価の結果：新2モデル合意は109/120、98/108（誤支持0件）、旧単段117/120、105/108を上回らなかった。30事例の満点は一般精度ではないため、標準判定器には不採用。現行の一次資料追加調査と候補の選別に限定。取得前に版を再確認し、新版または不明は許可再審査へ。[広い比較明細](evidence/rc3/current/broad-holdout.json)
- 版確認込みの再試行も11/11資料、30/30一致、実教材の根拠候補5件を再現。[最終回帰](evidence/rc3/current/final-regression.json) は公開版・配布テンプレート版とも88/88、各日英120枚、R-1各8/8・残件0。根拠補完は検証済みだが独立精度改善・教育品質と講師負担の両立は未達、統合保留を維持する。提出用PDFはRC2のまま。

### RC4 最終実用性検証（2026-12-30）
[RC4総合報告](evidence/rc4/report.md)。RC3専用版を起点に実際の仕様変更（Git switch/restore、Agents SDK Session）を使い、Tavily→版・許可確認→原資料取得→独立した2モデル判定→明示選択の部分更新を試験した。現行5・歴史4資料、変更3・維持2・不足2、匿名IDでの再試行でも一致。評価用旧文を既存教材のコピーに埋め込んだ歴史比較であり、過去の実講義資料ではない。
- 標準ファクトチェックはRC2単段を維持（117/120、105/108、保存予測の再集計）。新方式は追加調査・鮮度・重大疑義の確認経路として用いる。講師の判断で更新適用、全自動配布なし。
- `workflow` の生成後 `routes.json` に三値判定を変えない確認経路を提示。部分更新の `changes.html` に旧・新本文、判定理由、新しい出典を表示。
- API記録を用いたデモ（API不要）：`python -m evaluation.rc4_demo --input evidence/rc4 --out ../rc4-demo`。配布テンプレート版は `--template /path/to/course-template.pptx`。生成PPTXと配布テンプレートは非公開。実講師の時間・短縮率は未測定。
- [RC4最終回帰](evidence/rc4/final-regression.json)：公開・配布テンプレート各92/92、各日英120枚、R-1各8/8残件0。実資料に基づく本文更新3件を両設定で適用、対象外・講師追記保持、競合拒否、変更3枚の描画読み戻し成功。開発終了を推奨、条件付き統合可（最終の独立査読・発注書/提出物との照合）。main・提出PDFは変更しない。

### RC5（提出教材の現行情報照合と比較承認、2026-12-30）

[結果と再現手順](evidence/rc5/report.md)。RC4固定版 `21b01f69cab2e74f0218590d5f9d576a5e9a9cfa` を起点に、実際の日本語教材60枚を確認対象として、54本文を20公式資料の該当節に照合（調査者による事実要点、独立した人間の裁定ではない）。47本文は現在も支持できると判断、7本文は範囲・表現の確認を残した。6枚は表紙・到達目標・まとめ。本文の技術変更を確定できた件数は0。旧保留のうち10件は現行資料で支持候補だが、許可・独立照合・実行付きの保護条件を満たした2件だけを根拠更新（Git 14・18枚目、本文は変更しない）。標準の保存記録、過去の判定、評価ラベルは上書きしない。

新しいTavily実通信 [run 52650039951](https://github.com/ryotamatsuki/aie2026-pjt05/actions/runs/52650039951)：20URLに20検索、完全一致4、文書系列19（事後URL正規化、現在性の証明ではない）。別の許可済み固定版取得11/11、追加検索12、GitHub API14。新規の直接取得許可がない公式Webは調査者による閲覧と要点記録に限定。新規の実API独立判定は今回未実施、旧RC3の合意・同日版ハッシュ再照合を利用。図表・ノート・演習は既存全要素監査を継承し、個々の事実を新規独立裁定したとは扱わない。

比較画面は実PPTXの画素を新旧横並び表示、元判定、現行資料、理由、候補だけ選択できるチェックボックス。選択JSONをダウンロードしCLIに渡す（署名ではない）。元PPTX・対応表・根拠・候補のハッシュと再計画を検査。適用後は隔離実行・ノート・確認優先度を再検証し、配布保留。任意の図表・実行例付きの変更は従来どおり保留。

```bash
# 元標準教材を再生成（既存の承認済み配布テンプレートはリポジトリ外）
python -m pjt05 git --record evidence/replay/git-research.json --template ../private/course-template.pptx --speaker-notes --verify-execution --output ../base
python -m pjt05 compare preview --pptx ../base/git.pptx --claim-map ../base/git-claim-map.json --new-evidence evidence/rc5/git-update-evidence.json --audit evidence/rc5/git-audit.json --output ../compare
# ../compare/index.html を開き、講師が選択記録JSONを保存する
python -m pjt05 compare apply --pptx ../base/git.pptx --claim-map ../base/git-claim-map.json --new-evidence evidence/rc5/git-update-evidence.json --preview-dir ../compare --approval /path/to/approval.json --output ../applied
# AIエージェントは agents / agents-audit / agents-update-evidence に置換（適用候補0件）
python -m evaluation.rc5_live --out ../rc5-live  # 明示的な外部通信、TAVILY_API_KEY必須
```

全回帰：公開版・配布テンプレート版95/95ずつ、追加の文書系列単体テスト別実行。両設定で実教材60枚中58枚の画素一致、対象2枚だけ変更（根拠・要確認表示・ノート）、対象外52主張対応表同一、本文54主張同一。必須確認表示123→121（本文15→13、本文外108保持）。これは時間削減の実測ではない。比較画面の選択・フィルタ・JSON出力はNodeのDOM模擬試験を実行、実ブラウザーでの手動動作は未検証。第三者査読、mainへの統合、講座への提出は行わない。

### RC6（公式原本連携・暫定候補、2026-12-30）

RC5固定コミットから専用ブランチで作業。[検証結果](evidence/rc6/report.md) / [公開集計](evidence/rc6/reference-summary.json)。講座原本をローカルのみで扱う。PDFの全ページをハッシュ・テキスト抽出・画像/描画/コード指標で棚卸しし、講師確認用の対応表（mapped/partial/gap/context）を必須にする。対応表は事実の支持判定とは独立し、原本が変わればハッシュ不一致で停止する。抽出された本文や画像は公開しない。各30枚はRC5を再生して原本で不足していた2論点を追加した候補であり、全原本の照合完了ではない。

```bash
python -m pip install -r requirements.txt -r requirements-reference.txt
python -m pjt05 reference /private/original.pdf --output /private/inventory.json
# 対応表は講座内で作成し、pdf_sha256/topic/pages/supplemental_cards を指定する
python -m pjt05 reference /private/original.pdf --mapping /private/mapping.json --record /private/record.json --output /private/inventory.json
python -m pjt05 git --record /private/record.json --template /private/course-template.pptx --speaker-notes --verify-execution --output /private/git
python -m unittest discover -s tests -v
PJT05_TEST_TEMPLATE=/private/course-template.pptx python -m unittest discover -s tests -v
sha256sum -c evaluation/frozen.sha256
# 実ブラウザーは Playwright と動作する Chromium が必要
python scripts/verify_rc6_browser.py /private/compare/index.html /private/browser --chromium /path/to/chromium
```

全回帰公開版・配布版各103/103。新規APIなし、実ブラウザー未達（実行ファイル欠落）、独立採点未達。RC5から52本文を維持し、2本文の新候補を保留。原本126ページ、本文未対応41・部分対応34、視覚面全126ページ確認が残る。実講師の工数は未測定。配布・main統合・第三者査読は保留。

### RC6 教材原本対応・現行一次資料再照合（2026-12-30）

- 公開命題54件・一次資料URL41件、Tavily 41検索（完全一致20件、未一致21件は別途公式資料確認）。2モデル照合51支持・3保留。新しい生成候補の判定であり、旧版が誤りだったという意味ではない。
- 事前固定の24件: ルール7/24、選択型22/24、誤支持0→0、過剰保留17→1。人間の独立採点ではない。過去120件/108件の保存評価とは別。
- 原本126ページの主題対応: 81主要テーマ、19部分、26文脈。個別事実・画像・時系列までの全数裁定は未完了。
- `python -m pjt05.modules preview --base BASE.pptx --base-map BASE.json --candidate CANDIDATE.pptx --candidate-map CANDIDATE.json --output /private/preview`
- `python -m pjt05.modules apply --base BASE.pptx --base-map BASE.json --candidate CANDIDATE.pptx --candidate-map CANDIDATE.json --receipt /private/module-selection.json --output /private/updated`
- 全体再構成候補と選択適用実証は別。実教材4枚選択、対象外56枚のOOXML部品を維持。講師による承認・作業時間は未測定。
- 再現記録: [evaluation/rc6](evaluation/rc6/README.md)。原本、配布テンプレート、生成PPTX、提出PDFは公開しない。

### RC6 追加検証（2026-12-30）

- 旧評価時点の記録（現行判定には使用不可）：OpenClaw Dreaming は stable 2026.12.15 より後、beta 2026.12.18-beta.1 より後では廃止。旧版の設定依存機能と現行仕様を区別する。公開デモを使い、Chromium 161.0.8219.4 の実ブラウザで新旧画像の読込、選択・解除、選択記録ダウンロード、古いハッシュ拒否、対象外パッケージ保持を検証した。[実行記録](https://github.com/ryotamatsuki/aie2026-pjt05/actions/runs/52706991938)。
- 原本の部分対応19ページは66の論点を個別裁定（支持37、条件付き7、反証2、保留14、仮想例6）。未確認の事例・性能値は教材の断定に採用しない。講座内原本・個別裁定表・生成物は非公開に分離。
- 本文、図表、演習、講師ノート等の全要素を対象に、元判定と別の裁定をハッシュで結び付ける `python -m pjt05.full_audit --coverage COVERAGE.json --decisions DECISIONS.json --output AUDIT.json`。元判定を上書きせず、未知の要素は保留。講師による配布承認とは別。
- 選定時の旧本文と出典URLが重ならない24問（最終版では本文で3問、補足込みで21問が重複）を事前固定し、Tavily・Geminiで2回評価。基準8/24（両回、誤支持0、過剰保留16）、2モデル選択型23/24・18/24（誤支持0・0、過剰保留0・5）。同一提供元の2モデル、調査者による暫定正解ラベルであり、人間の独立採点ではない。1件は根拠不足を反証にした過剰反証。評価の揺れも保持する。明細と再現コード：`evidence/rc6-followup/`、`python -m evaluation.rc6_followup.live --out OUT`（API呼び出しあり、キーは環境変数）。
- 過去120/108件の凍結集計は変更しない。公開・配布テンプレート回帰は各110件合格。実教材では再構成した旧版に対し現行候補を1枚選択し、対象外の部品はすべて同一。実講師の作業時間は未測定、承認未実施、mainへ未統合。
- 追加の講座内候補では、旧評価の3保留を破棄せず、git-init・git-branch・Copilot Review outputの公式記述に合う別の命題へ限定改訂。本文54件（うち3件は作業者の一次資料裁定、別1件は実仕様変更の裁定）を支持とした。全1236要素の別裁定（事実80、概念図56、実行要素36、出典・構成691、指示319、本文重複54）。これは作業者の照合であり、独立した全件意味採点を終えたとはみなさない。元のcoverage必須88グループを保持。原本の数値等14論点は保留のまま詳細記録し、配布不可の扱いを維持する。

### RC6 査読前固定（2026-12-30）

発注者の目的は「変化に追随する信頼できる教材を講師が最小限の確認・修正で利用できること」。最終自己検証と限界は [発注書対応表](evidence/rc6-final/requirements.md)。従前の特定版番号によるOpenClaw説明は履歴であり、現行候補では廃止変更を含むビルドに限定する。

- 原本126ページの対応、19ページ・66論点の裁定を保存。14論点はTavilyで再検索し候補URLを各取得したが、取得許可と根拠の十分性を確認できていないため保留を維持し、教材には未確認断定を採用しない。
- 実APIの今回検証（[Actions 52717758553](https://github.com/ryotamatsuki/aie2026-pjt05/actions/runs/52717758553)）：Tavily 15回、GitHub API/robots等3取得、Gemini 2回。現行OpenClaw公式MIT文書のビルド条件を確認、旧命題2反証・新命題2支持。Tavilyは候補発見、実資料は別途許可済URLから取得。実請求額未取得。過去の実API通し実行の測定値とは別。
- 最終日本語60枚・本文54＋補足26事実を別裁定で支持。その他を含む1,236要素の元判定を保持。一次資料一覧 [sources.json](evidence/rc6-final/sources.json)、別裁定集計 [factcheck.json](evidence/rc6-final/factcheck.json)。全件独立人間採点や配布承認ではない。
- 同一入力で必須確認111出現（全1,236要素の9.0%）・88集約グループ。残りは推奨/参考等として追跡可能。意図的内容差5件と既知の講師編集競合フラグ1件が必須一覧に残った。実講師時間・短縮率は未測定。
- 実際の最新仕様でAI教材12枚目だけ更新、残る59枚保持。XMLスライド・ノートのみ交換、旧選択記録拒否。テスト選択であり実講師承認なし。実Chromiumは以前の実変更を用いた同一UI、最新候補適用はローカル検証。
- 新規24問×2：基準8/24・8/24、選択型23/24・18/24、誤支持0・0、過剰保留0・5。暫定ラベル、同一提供元のモデル、評価の揺れ。凍結全120件117/110/112、重複除外108件105/98/100（単段/二段階/ハイブリッド）。
- 全回帰：公開版114/114、配布テンプレート版114/114。最新日本語の英語版再生成・動画更新は未実施（既存日英・UIの回帰は実施）。実データ・配布テンプレート・生成物は講座内のみ。
- 再現：`python -m evaluation.rc6_final.live --help`（公開一次資料取得、キー環境変数）、`python -m evaluation.rc6_final.verify --help`（講座内の保存記録、原本、テンプレートが必要）。`python -m unittest discover -s tests`。証跡：`evidence/rc6-final/`。
- 評価してほしい点：必要箇所だけを直せること、根拠と保留を追跡して講師が判断できること、誤支持と過剰保留のトレードオフ、実測と未測定の区別。第三者査読前の固定版でありmainには統合していない。
