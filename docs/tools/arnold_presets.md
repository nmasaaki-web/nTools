# Arnold Scene Render Presets v2.1

Maya 2027 / MtoA 向けの **シーン全体の Arnold レンダー設定** を、適用前に比較して設定するツールです。
**nToolsシェルフの `ARN` ボタン（VDBの右、集合！の左）**から開きます。

## 基本操作

1. レンダリングするMayaシーンを開き、必要なら保存しておきます。
2. `ARN` を押します。**ウィンドウを開くだけでは設定を変更しません。**
3. `Scene Preset` で `Default`、`Outdoor - Preview / Animation / Best`、`Indoor - Preview / Animation / Best` を選びます。
4. `Render Device` を CPU / GPU から選択し、必要なら `Transparent Objects (Glass / Opacity)` と `Volumes (Smoke / Fire / Fog)` を有効にします。
5. `Denoiser` を選択します。`Auto` はプリセットとCPU/GPUに応じて推奨方式を選びます。
6. `PARAMETER PREVIEW | Current -> Target` で変更前後を確認し、`APPLY RENDER SETTINGS` を押します。
7. 適用結果の `CHANGED / UNCHANGED / SKIPPED / FAILED` を確認してください。

## デバイスと画質

- CPUモード：AA、拡散・鏡面など各ローブのサンプル数、Ray Depthを調整します。
- GPUモード：AA・Ray Depth等を調整します。**CPU専用のローブ別サンプル数は変更しません。**
- `Default` は管理対象のArnold属性をMtoAネイティブ既定値へ戻すためのモードです。選択デバイスは維持します。
- 現在のレンダラーがArnoldでない場合、ウィンドウで注意表示します。**自動的にレンダラーを変更しません。**
- プリセット値は画質調整の出発点であり、所要時間や完全なノイズ除去を保証しません。

## Denoiser

`Auto`、`Keep Current`、`Off`、`OptiX`、`OIDN`、`Noice - Still Image`、`Noice - Image Sequence` に対応します。

`Noice - Image Sequence` はEXRのAOVなどの設定変更確認を表示し、レンダリング後に **Arnold > Utilities > Arnold Denoiser (noice)** で別途ポスト処理を行います。Maya/MtoAで対応属性がない場合は無理に設定を上書きしません。

> **注意：** 既存のImager接続が複雑な場合、Denoiserは安全のため変更をスキップすることがあります。結果レポートを確認し、必要ならRender Settingsで手動調整してください。Noice Sequence以外ではファイル形式やAOV設定は変更しません。

## シーンと配布に関する注意

- 設定は**選択オブジェクト単位ではなく現在のシーン全体**に適用されます。
- Render Settingsを上書きするため、実行前にMayaシーンを保存してください。通常の属性編集はUndo対象です。
- 更新するときは `ARN` の設定ウィンドウと結果レポートを閉じ、nToolsの `Update` を押してください。
- 他のnTools機能・シェルフボタンは変更されません。MtoAのバージョンによって使用可能なパラメータやDenoiserが異なります。
- **Maya 2027実機での検証は未実施です。** テストシーンでRenderViewと最終出力を確認してから制作本番に使用してください。
