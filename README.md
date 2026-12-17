# voice-lab（ボイスラボ）

「声」と「話し方」を数値にして、練習と研究に使うためのツール集です。

- **話し方トレーナー**（`web/trainer.html`）：マイクで話しながら、話す速さ・抑揚・間の長さをリアルタイムのメーターで確認できます
- **声の特徴量アナライザー**（`web/index.html`、Python版）：音声ファイルの声・話し方を数値にし、グループ間で比べます。「伸びている配信者と伸び悩んでいる配信者で、声や話し方のどこが違うのか」を確かめるために作りました

## 何が測れるか

| 特徴量 | 列名 | 何を表すか |
| --- | --- | --- |
| 声の高さ | `f0_median_hz`, `f0_mean_st` | 基本周波数の中央値（Hz）と平均（半音） |
| 抑揚の大きさ | `f0_std_st` | 声の高さのばらつき（半音）。大きいほど表情豊か |
| 抑揚の幅 | `f0_range_st` | 声の高さの5〜95%の幅（半音） |
| 声量の変化 | `rms_db_std` | 発話中の音量のばらつき（dB） |
| 声の明るさ | `spectral_centroid_hz` | スペクトル重心。高いほど明るく聞こえやすい |
| 話す速さ | `syllable_rate` | 発話中1秒あたりの推定音節数 |
| 間の回数・長さ・割合 | `pauses_per_min`, `pause_mean_sec`, `pause_ratio` | 0.25秒以上の無音 |
| 発話の割合 | `speech_ratio` | 全体に占める発話時間 |

話す速さは音量の山を数える近似で、文字起こしではありません。グループ間の比較には使えますが、絶対値は目安です。

## Webアプリ版（インストール不要）

`web/index.html` をブラウザで開くと、音声ファイルをドラッグするだけで同じ分析ができます。

- 音声はブラウザの中だけで処理され、どこにも送信されません
- チャンネルごとにグループを選ぶと、特徴量ごとの差を図で並べます
- 結果はCSVでコピーでき、下の `voice-features compare` にも読み込めます

GitHub Pages で公開すれば、URLを開くだけで誰でも使えます。リポジトリの Settings → Pages で、Branch を `main`、フォルダを `/ (root)` にすると、
`https://<ユーザー名>.github.io/voice-lab/web/` で開けるようになります。

声の高さの推定は、Python版がpYIN、Web版が軽いYINです。話す速さ・間・抑揚はほぼ同じ値になりますが、声量の変化と声の明るさは少しずれることがあります。比べるときはどちらか一方の結果だけを使ってください。

## 話し方トレーナー（リアルタイム練習）

`web/trainer.html` は、マイクに向かって話すと、直近10秒の話す速さ・抑揚・間の長さをメーターで表示する練習ツールです。

- 目標の範囲に入るとメーターが緑になります。プリセットは「元気な雑談」「落ち着いた雑談」「解説・読み上げ」の3つで、数値は自由に変えられます
- 終了すると、目標内にいた時間の割合と推移のグラフが出て、記録がブラウザに残ります
- 「前回の自分の値を基準にする」で、自分の普段の話し方を出発点に目標を作れます
- 録音ファイルを再生しながら測ることもできます

マイクを使うには、GitHub Pagesで公開したページ（`https://<ユーザー名>.github.io/voice-lab/web/trainer.html`）を開くか、`trainer.html` をブラウザで直接開いてください。ページを埋め込んで表示するサービスの中では、マイクが許可されないことがあります。音声は録音も送信もされません。

## インストール（Python版）

```bash
git clone https://github.com/<あなたのユーザー名>/voice-lab.git
cd voice-lab
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Python 3.10以上。mp3やm4aを読むには [ffmpeg](https://ffmpeg.org/) も入れてください（wavとflacは不要）。

## まずデモで動かす

実在の人の声を使わない合成音声で、一通り試せます。

```bash
python examples/make_demo_audio.py
voice-features extract data/demo -o results/demo_features.csv --groups data/demo/groups.csv --anonymize
voice-features compare results/demo_features.csv -o results/demo_report
```

`results/demo_report/` に次の3つができます。

- `summary.md`：特徴量ごとの比較表（効果量の大きい順）
- `summary.csv`：同じ内容のCSV
- `boxplots.png`：特徴量ごとの箱ひげ図

## 自分のデータで使う

### 1. 音声を置く

`data/audio/` に音声を置きます。ファイル名は `チャンネル名__クリップ名.wav` にしてください。
`__`（アンダースコア2つ）より前がチャンネル名として扱われ、同じチャンネルのクリップはまとめて集計されます。

```
data/audio/
  alice__2026-11-01.wav
  alice__2026-11-08.wav
  bob__2026-11-03.wav
```

### 2. グループ分けを書く

`data/private/groups.csv` を作ります（`groups_template.csv` をコピーして編集）。

```csv
channel,group
alice,growing
bob,stable
```

グループの決め方は研究の設計次第です。例：直近6か月の登録者増加率の上位3割と下位3割。

### 3. 実行する

```bash
voice-features extract data/audio -o results/features.csv \
    --groups data/private/groups.csv --anonymize --offset 60 --max-seconds 300
voice-features compare results/features.csv -o results/report
```

| オプション | 意味 | 既定 |
| --- | --- | --- |
| `--anonymize` | チャンネル名を `ch_001` 形式に置き換える。対応表は `data/private/id_map.csv` | オフ |
| `--offset` | 先頭から飛ばす秒数（オープニングや待機画面を除く） | 0 |
| `--max-seconds` | 1ファイルで解析する長さ | 300 |
| `--top-db` | 無音とみなす音量差。BGMが大きい配信は25〜30に下げる | 35 |

解析時間の目安は、5分のクリップ1本で10秒前後です（一般的なノートPC）。

## 結果の読み方

- **効果量（Cliff's delta）**：-1〜1。絶対値が0.33以上で中程度、0.474以上で大きな差です。正の値なら group_a の方が大きいことを表します。
- **q値**：12個の特徴量をまとめて検定したことを補正したp値です。0.05未満なら偶然とは考えにくい差です。
- 1グループ10チャンネル未満のうちは、q値より効果量と箱ひげ図を見て傾向として読んでください。

## 精度を上げるための注意

- **同じ種類の配信で比べる**：ゲームの効果音や歌、BGMは声の測定を乱します。比較には雑談配信の区間を使うのが一番安定します。
- **統計の単位はチャンネル**：同じ人のクリップを何本足しても、サンプル数は増えません。チャンネルの数を増やしてください。
- **相関であって因果ではない**：「伸びている人は話すのが速い」が分かっても、「速く話せば伸びる」とは限りません。
- **マイクと音質**：機材による差はスペクトル重心（声の明るさ）に一番出やすいので、この値は特に慎重に解釈してください。

## データの扱い（公開前に必ず読んでください）

- **音声ファイルはリポジトリに入れない**：`data/audio/` と `data/private/` は `.gitignore` で除外してあります。
- **音声の入手方法は自分で確認する**：このツールにダウンロード機能はありません。YouTubeなどの配信サービスは、規約で許可した方法以外での動画・音声の保存を禁止していることがあります。他人の配信を使うときは、本人の許可を得るか、各サービスの規約の範囲で手に入れた音声を使ってください。
- **名前を出さない**：公開するのは `--anonymize` を付けた結果だけにしてください。対応表（`id_map.csv`）は公開しないでください。
- 自分の声の録音どうしを比べる（練習前後、話し方を変えたときなど）なら、こうした問題はありません。

## テスト

```bash
pytest
```

GitHubにpushすると、GitHub Actionsでテストが自動で走ります（`.github/workflows/test.yml`）。

## 構成

```
src/voice_features/
  features.py   特徴量の計算
  compare.py    グループ比較・統計・グラフ
  cli.py        コマンドライン（voice-features extract / compare）
web/index.html                 Webアプリ版（1ファイル完結、ブラウザ内で処理）
web/trainer.html               話し方トレーナー（マイクでリアルタイム練習）
examples/make_demo_audio.py   合成デモ音声の生成
tests/                         テスト
```

## 参考

- 声の高さの推定：pYIN（Mauch & Dixon, 2014）、[librosa](https://librosa.org/) の実装を使用
- 音節数の推定：de Jong & Wempe (2009) "Praat script to detect syllable nuclei" の考え方を簡略化

## ライセンス

MIT
