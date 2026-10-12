# Fly Reloaded（日本語版 FR）

行き先を選ぶ「そらをとぶ」と、自由に操作する「ゆうらん」を追加する C / Thumb アセンブリのパッチです。日本語版 FireRed BPRJ revision 0 を基準にしています。

## 操作

- 「そらをとぶ」: 通常の行き先選択後に、実際のマップを読みながら飛行します。接続できない区間は暗転し、別地域は入口の街から演出を再開します。A を 24 フレーム（約 0.4 秒）押し続けるとスキップします。
- 「ゆうらん」: 解禁フラグが ON のとき、そらをとぶを覚えたポケモンのメニューから選びます。十字キーで 8 方向に移動、A を押している間は速度アップ、B で安全な地面に着地します。技枠を追加で使わず、習得条件をそらをとぶと共有します。
- 設定画面の「ひこうえんしゅつ」: ON は自動飛行の新演出、OFF は従来のそらをとぶです。設定は通常のレポートで保存します。「ゆうらん」の操作は独立しています。

水上・崖・障害物など降りられない場所では B を押しても飛行を続けます。接続のないマップ端では止まります。男性・女性の主人公には、それぞれ 8 方向のライダー画像を使います。

## ビルド

原本を上書きせず、新しい出力ファイル名を指定してください。Python と LLVM の clang / lld / llvm-objcopy / llvm-nm を使います。

```powershell
python tools/build.py `
  'C:\Users\liru55\Documents\PokemonStart解凍\Pocket Monsters - FireRed (Japan).gba' `
  'C:\Users\liru55\Documents\agents\fly-reloaded\roms\fly-reloaded-test.gba' `
  --offset 0xFE0000 --state-address 0x0203FFFC --option-flag 0x8FF --free-flight-flag 0x8FE `
  --profile src/final_profile.json --region-config src/region_config.json
```

この ROM オフセット、RAM 4 バイト、2 種の設定フラグは基準 ROM 用です。ほかの拡張エンジンへ組み込む場合は、そのエンジンの空き領域に合わせてください。フックの原本バイト列と ROM 空き領域をビルダーが検査し、既存の出力は上書きしません。

遊覧の解禁フラグは `--free-flight-flag` で指定します。基準例は `0x8FE` です。イベントスクリプトの `setflag 0x8FE` で有効、`clearflag 0x8FE` で無効になります。無効のときはメニューから隠れ、直接の開始呼び出しも拒否します。自動飛行の演出設定 `0x8FF` と同じ番号は指定できません。デバッグ用セーブでは検証のため遊覧を解禁します。

マップバンクのルートは元の参照先を実行時に読みます。再配置したマップテーブルと 32 MiB ROM に対応する設計ですが、関数・RAM 配置まで変更したエンジンには専用プロファイルが必要です。単なる容量拡張を理由に、任意の ROM ハックへの互換性を保証するものではありません。

## 別地域の入口

`src/region_config.json` で明示した設定が最優先です。設定がなければ行き先と接続されたマップから街を探します。候補は町を優先し、バンク・マップ番号が最小のものを入口とします。接続だけで地理的・ストーリー上の「最初」を判定できないため、独自地方では設定を推奨します。

接続が途切れる場合、主タイルセットが異なる場合、不正な接続や探索上限に達する場合は暗転に切り替えます。自動飛行の探索は開始時の一回のみで、探索用メモリは移動前に解放します。自由飛行には経路探索を使いません。

## デバッグとファイル

生成 ROM は `C:\Users\liru55\Documents\agents\fly-reloaded\roms`、MCP の画像は `screenshots`、検証記録は `logs` に分けて保管します。テスト中のセーブとステートは `%TMP%\fly-reloaded-mcp-PORT` に保管します。対応するセーブの場所は配布時の `release.json` を参照してください。

デバッグ用セーブは主人公「うい」、そらをとぶを覚えたピカチュウ、8 バッジ、20 飛行先を用意し、ゲーム内の通常のレポートで作成します。セーブファイルの直接編集はしません。デバッグ条件を設定するコードは通常パッチから除外しています。

テストには専用のミュートした mGBA と MCP 接続を使用します。この環境の `mgba_advance_frames` は Lua コールバックの再入で停止するため、実時間のフレームカウンターを読み、MCP の入力キューで操作します。元の ROM・セーブと、ほかの作業の mGBA は使用しません。

```powershell
python -m unittest discover -s tools
python verification/test_route.py
python verification/test_travel_controller.py
```

検証済みケースと画像・ハッシュは `release.json` と検証ログで確認してください。
