# Alembic Geometry Baker v1.0.3

nToolsシェルフの **`ABC`** ボタン（**ARNの右、集合！の左**）から開きます。
Maya Python 3の `AbcExport` / `AbcImport` を使用して、選択したポリゴンメッシュやグループを評価済みAlembicキャッシュに変換するツールです。
元のリグやアニメーションは削除せず、**同じシーン内に独立したキャッシュを読み込んで**結果を検証します。

## 基本操作

1. **File → Set Project** を設定して、別名保存したテストシーンを準備します。
2. Outlinerからキャラクターのメッシュ、または複数メッシュを含むグループを選択します。リグのコントローラーではなく、メッシュを含む階層を選んでください。
3. `ABC` ボタンを開いて、**Check Selected Meshes** で対象数を確認します。
4. Frame Range（Time Slider / Animation Range / Custom Range）、Stepを指定し、保存先を確認します。初期出力先は `<project>/cache/alembic` です。
5. **Bake to Alembic | Export + Import + Restore** をクリックします。
6. キャッシュを取り込んでマテリアル・スムース設定・頂点位置を検証します。成功時はオリジナルとAlembicの表示レイヤーを分離します。
7. 出力グループを選択して **Show Originals / Hide Alembic** と **Show Alembic / Hide Originals** で比較できます。

## 主要設定

| 項目 | 内容 |
|---|---|
| Geometry Mode | 通常は **Local Mesh + World Transform**。特殊な変換時は **World-Space Vertices** を試します。 |
| Hide ORIGINAL display layer | 検証完了後に元メッシュのレイヤーを非表示にします。リグ自体は削除しません。 |
| Use DG Evaluation | ベイク時のみDG評価にし、処理後に元の評価モードへ戻します。 |
| Motion Blur Samples | 必要に応じ開始・終了前後±0.25フレームを追加し、サブフレームをベイクします。 |
| Write all UV Sets / Color Sets | 元メッシュのUVやColor Setを保持するための設定です。 |
| Write DAG Visibility | 元の階層のVisibilityをAlembicに含めます。 |
| Validate cache world positions | 初期・中間・最終の頂点座標を比較します。 |

**顔単位のマテリアル割り当てとSmooth Mesh Preview設定は常に復元・検証対象**です。Arnold形状属性は利用できる範囲でコピーします。

## 注意事項

- **固定トポロジーのポリゴンメッシュ専用**です。フレーム間で頂点数やフェースの構成が変わる場合はエラーになります。
- 元のジオメトリ、アニメーション、レイヤーなどに問題がある場合は安全側に停止します。ベイク終了後の警告ログを確認してください。
- 元メッシュがMayaインスタンスを共有している場合、誤って元の表示を変更しないようキャッシュを非表示にすることがあります。
- **実行前にシーンをバックアップ**し、生成したAlembicの再生とArnoldレンダリングを確認してください。
- Maya 2027実機での各種リグ・レンダラにおける動作は未検証です。
