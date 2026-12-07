# EmberGen Volume Importer v1.5.2 — nTools / Maya 2027

このnTools版は、ユーザー提供の **`EmberGen_Volume_Importer_v1_5_2(1).py`** をそのまま基にしています。元の `EmberGenVolumeImporter()` 自動起動行だけを `show()` エントリポイントと `__main__` ガードに変更して、nToolsシェルフから安全に起動するようにしました。**VDB読み込み・ノード生成・VP2の処理ロジックは元のv1.5.2を維持しています。**

## 使い方

1. EmberGenから `.vdb` を書き出し、複数フレームの場合は同じフォルダへ連番で出力してください。
2. MayaでnToolsの **VDB** シェルフボタンをクリックします。
3. **VDB File → Browse** でファイルを選びます。
4. `Auto Detect VDB Sequence` を必要に応じてONにし、`Maya Start Frame` を指定します。
5. `Fire + Smoke` または `Smoke Only` を選択して **IMPORT VDB / CREATE VOLUME** を押します。
6. 作られたボリュームの親Transformを選び、Channel BoxからSmoke Density、Smoke Brightness、Smoke Scatter等を調整します。
7. Arnold RenderView/IPRで結果を確認します。

### VDBとアニメーション

- VDB連番ファイル名の末尾に同桁数の連続フレーム番号がある場合、`####.vdb` などのArnold用パターンを利用します。
- 連番の欠番はエラーとして通知。単一ファイルとして取り込みたい場合は自動検出をOFFにしてください。
- Mayaの開始フレームから連番に対応するキーを設定します。
- 元VDBは**元の場所から参照**します。自動コピーは行いません。プロジェクトを他のPCへ渡す際はデータ集合ツール等で外部参照を確認してください。

### Arnoldマテリアル

- Arnold `aiVolume` + `aiStandardVolume` を生成し、密度は `density`、炎では `temperature` グリッドを使用します。
- Fire + Smoke：黒体放射（Blackbody）のIntensity/Kelvin、Temperature Rangeなどを親Transformで調整できます。Temperature Rangeの初期値は **2.0** です。
- Smoke Only：発光なしの煙ボリュームを生成します。
- `Step Scale` の操作も親Transformに追加します。
- グリッド名が異なる独自のVDBは、そのままでは表示されないことがあります。

### Viewport 2.0 / Bifrostプレビュー

1. Arnoldの `aiVolume` またはそのTransformを **1つだけ選択**します。
2. `VP2 Quality` から `Lightweight`（初期値）、`Density Only`、`Original Display` を選びます。
3. **Create / Rebuild VP2 Volume Preview** でBifrostのボリュームプレビューを追加します。
4. 削除する場合は **Remove VP2 Volume Preview** を選びます。

VP2の描画は形状・密度確認用です。炎の色・発光は **Arnold RenderView** で確認してください。プレビューのBifrostグラフはオフラインレンダーへ出さないため、4種類の出力フラグをOFFにしてロックします。ただし、Bifrostのノード・ポート仕様はバージョンによって異なり、プレビュー作成に失敗する場合があります。これはArnoldボリューム本体の読み込みとは独立しています。

### 注意事項

- **Maya実機未検証**：Maya 2027 / MtoA / Bifrostの各バージョンでのノード属性やVNN APIの互換性は、実際の環境で確認が必要です。
- UIは `maya.cmds` を使用。Qt追加依存や新しいPythonパッケージのインストールは不要です。
- 既存のシーンのオブジェクトやプロジェクト設定を一括削除・変更しません。新しいVDBボリュームの生成時はundoチャンクを使用します。
- Maya実行中のウィンドウを閉じてからnTools Updateを実行してください。
