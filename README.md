# Pico E-ink Secretary

Raspberry Pi Pico 2 W とローカル LLM（Ollama）を組み合わせ、4.2インチ電子ペーパー（E-ink）に毎日の情報（天気・カレンダー・運行情報・ニュース）を配信するスマート秘書システムです。

時間帯（朝・昼・夜）や、ランダムに選ばれる「ペルソナ（プロンプト）」に応じて、AI がユーモアのあるブリーフィングテキストを自動生成します。

## 💡 特徴

- **バッテリーフレンドリー（Pico 2 W 省電力対策）**:
  - スリープ移行時に Wi-Fi チップ（CYW43439）を `disconnect()` → `active(False)` → `deinit()` で完全停止し、E-ink 制御ピンのリーク電流を抑えます。
  - ディープスリープ復帰時は 5 秒間の起動待機と不要な `eink.init()` をスキップし、画像取得成功時のみパネルを初期化します。
  - 内蔵タイマーの誤差による「早起きスキップ」を防ぎ、`last_slot.txt` と `ETag`（`304 Not Modified`）で二重描画を防止します。
  - 電源投入・リセット時は LED を 5 秒間点滅（中断猶予）したあと、スケジュール外でも最新画像を 1 回強制表示します。
- **マルチペルソナ**: `prompts/` 内に配置したテキストファイル（`.txt`）からランダムに人格を選択し、毎回の表示に変化を与えます（`config.json` で `"use_random_persona": false` と `"persona"` を指定すれば固定も可能）。
- **高精度な 1bit 画像生成**: サーバー側でピクセル幅ベースの折り返し・最大行数の自動計算・ディザなし 1bit 変換を実施。一時ファイル経由のアトミック書き込み（`os.replace`）により、読み込み中の破損を防ぎます。
- **Waveshare 4.2inch Rev2.1 対応**: 画面のかすれ問題を解消する専用ドライバを内蔵。
- **サーバー非依存**: サーバー側は純粋な Python + Ollama + HTTP 配信で構成されているため、Raspberry Pi 4B だけでなく x86_64 のミニ PC（ThinkCentre M720q 等）でも同じコードが動作します。

## 🛠 フォルダ構成

```text
.
├── README.md
├── LICENSE
├── .gitignore
├── config_template.json        # サーバー側設定（Weather, iCal, RSSなど）のひな形
├── secretary.py                # サーバー側エントリーポイント
├── secretary_app/              # サーバー側モジュール群
│   ├── config.py               # 設定読み込み・デフォルトパス解決
│   ├── persona.py              # ペルソナ（prompts/*.txt）パース
│   ├── fetchers.py             # 天気・カレンダー・ニュース・JR運行情報取得
│   ├── llm.py                  # Ollama 呼び出し
│   ├── prompts_builder.py      # 時間帯判定・朝/昼/夜プロンプト生成
│   └── renderer.py             # E-ink 画像生成（BMP / 1bit RAW・アトミック書込）
├── pico/                       # Raspberry Pi Pico 2 W 側コード
│   ├── main.py                 # スリープ・時刻同期・更新制御
│   ├── epaper4in2.py           # Waveshare 4.2" Rev2.1 専用ドライバ
│   └── secrets_template.py     # Wi-Fi / サーバーURL / スケジュール設定のひな形
└── prompts/                    # AIのペルソナプロンプト（.txt）を格納
    └── idle.txt
```

## 🚀 セットアップ手順

### 1. サーバー側（Raspberry Pi 4B / ミニ PC 等）の準備

Ollama（ローカル LLM 環境）および Python 3 が動作する環境が必要です。

1. **仮想環境の作成と依存パッケージのインストール:**
   ```bash
   python3 -m venv venv
   ./venv/bin/python -m pip install requests ollama feedparser beautifulsoup4 icalevents pillow
   ```
   ※フォントは `fonts-noto-cjk`（`/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc`）を想定しています。
2. **設定ファイルの用意:**
   `config_template.json` を `config.json` にリネームし、OpenWeatherMap API キーや iCal の URL、使用する Ollama のモデル名を記述します。
   必要に応じて以下のオプション項目も指定できます（省略時はデフォルト値を使用）。
   - `prompt_dir` / `output_dir` / `font_path`
   - `use_random_persona`（`true` / `false`） / `persona`（固定したいファイル名）
3. **プロンプト（ペルソナ）の用意:**
   `prompts/` フォルダ内にお好みのシステムプロンプトを記述した `.txt` ファイルを配置します。
4. **定期実行と配信の設定:**
   `secretary.py` を systemd service/timer または cron で定期実行し、出力先ディレクトリ（デフォルト: `/var/www/html/eink/display.raw`）を HTTP サーバー（ポート `8000` 等）で公開します。
   - デフォルトの運用例: サーバー側の更新開始を `6:30, 7:30, 8:30, 16:30` に設定。

### 2. クライアント側（Raspberry Pi Pico 2 W）の準備

1. `pico/secrets_template.py` を `pico/secrets.py` にコピーし、Wi-Fi 情報などを記述します。
   ```python
   secrets = {
       'ssid': 'YOUR_WIFI_SSID',
       'password': 'YOUR_WIFI_PASSWORD',
       'server_url': 'http://192.168.xx.xx:8000/eink/display.raw',
       'schedules': [(7, 0), (8, 0), (9, 0), (17, 0)],  # サーバー更新開始の30分後
   }
   ```
2. **`mpremote`（Python CLI）で Pico 2 W へファイルを転送する:**
   ```bash
   # 初回のみインストール（仮想環境内を推奨）
   pip install mpremote

   # Pico 2 W のルート直下へ転送
   python -m mpremote cp pico/main.py pico/epaper4in2.py pico/secrets.py :
   ```
   ※接続後、必要に応じて `python -m mpremote reset` で再起動します。GUI がお好みの場合は Thonny 等からも同様に書き込めます。

## ⚙️ ハードウェア構成（参考）

- **マイコン**: Raspberry Pi Pico 2 W
- **ディスプレイ**: Waveshare 4.2inch e-Paper Module (Rev2.1)
- **ピンアサイン (デフォルト)**:
  - BUSY -> Pin 13
  - RST  -> Pin 12
  - DC   -> Pin 8
  - CS   -> Pin 9
  - SCLK -> Pin 10
  - MOSI -> Pin 11

## 📄 ライセンス

このプロジェクトは MIT ライセンスの下で公開されています。詳細は `LICENSE` ファイルを参照してください。
