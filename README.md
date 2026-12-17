# nTools v1.0.33

> **v1.0.33: Alembic Geometry Baker v1.0.3追加** — 元リグを維持しながらポリゴンのAlembicベイク・再インポート・マテリアル/スムース設定復元・検証・表示レイヤー切替を行うツールです。**ARN → ABC → 集合！** の順にシェルフを配置。Update時にも既存のボタンを保持してABCを追加します。 [操作マニュアル](docs/tools/alembic_baker.md)。Maya実機での動作未検証。

> **v1.0.32: EmberGen Volume Importer v1.6.1 UI簡略化** — 初めからVDBを読み込み直す運用に合わせ、旧v1.5.2の変換ボタンと関連処理を削除。Start Frame / Playback Speed / Hide Before Start / Hold Last Frame、Arnold Fire/Smoke、Bifrost VP2プレビューは維持。シェルフ・他ツールは変更しません。Maya実機での動作確認は未実施です。[詳細](docs/tools/embergen.md)。


> **v1.0.31: EmberGen Volume Importer v1.6.0 再生コントロール追加** — VDB連番の**Start Frame / Playback Speed / Hide Before Start / Hold Last Frame**を、取り込み時と親TransformのChannel Boxから調整可能にしました。元VDBファイルは編集・再生成しません。Mayaのシーンに保存されるExpressionでVDBフレームとShape Visibilityを制御し、Bifrost VP2プレビューにも表示状態を同期します。**Frame Offsetは設けません**（Start Frameに統一）。シェルフ順はVDB → ARN → 集合！のまま。Maya実機テストは未実施です。[詳細](docs/tools/embergen.md)。

> **v1.0.30: Arnold Scene Render Presets v2.1追加** — 提供されたv2.1スクリプトを統合し、**VDB → ARN → 集合！** の順にシェルフボタンを配置。CPU/GPU別の画質プリセット、透明物・ボリューム設定、Denoiser、Current→Targetの適用前確認に対応。Update時は旧nToolsの既知ボタンを保持し、ARNボタンだけ追加します。元のレンダリング設定ロジックは変更せず、import時の自動起動のみnTools用に変更しました。**Maya 2027/MtoAでの実機検証は未実施**です。[詳細](docs/tools/arnold_presets.md)。

> **v1.0.29: VDBボタンの位置変更** — シェルフの順序を **SF → PH → CITY → MAT → RIG → VDB → 集合！ → Separator → Help → Uninstall → Update** に統一。新規インストールだけでなくv1.0.28からのUpdateでも、他のボタン・シェルフを削除せず最小限の移動だけで順序を修正します。EmberGen Volume Importer v1.5.2など、ツールの処理コードは変更していません。

> **v1.0.28: EmberGen Volume Importer v1.5.2追加** — 提供されたオリジナルのv1.5.2スクリプトをnToolsへ統合。Arnold aiVolume・Smoke/Fire、VDB連番検出、Temperature Range、親TransformのChannel Boxコントロール、オプションのBifrost VP2表示（Lightweight/Density Only/Original Display）に対応します。VDBの作成・プレビューの処理ロジックは元ファイルと同じです。**Maya 2027とBifrostの実機検証は未実施**です。既存の6ツールのコードは変更しません。[詳細](docs/tools/embergen.md)。

Maya向け授業用ツールセット。Windows / macOS、Maya 2027（Arnold / OpenPBR利用環境）を想定。実機での動作確認は配布前に行ってください。

![nTools shelf preview](docs/shelf_preview.png)

> [!WARNING]
> **ご利用前に必ずお読みください。** nToolsは教育・制作支援用の無償ツールであり、動作や安全性を保証するものではありません。利用者自身の判断と責任で使用し、インストール・更新・実行・アンインストールの前に制作データおよびMayaの設定をバックアップしてください。法令に反する利用を禁止します。詳細は [免責事項・利用上の注意](#免責事項利用上の注意) をご確認ください。

## ツールの使い方（学生向け）

アイコンまたはツール名をクリックすると、日本語の操作マニュアルを開けます。実際のUIに合わせた手順、設定の意味、よくあるエラーを掲載しています。

| アイコン | ツール・操作マニュアル | バージョン | 機能 |
|---|---|---|---|
| [![SF](scripts/ntools/icons/sketchfab.png)](docs/tools/sketchfab.md) | [Sketchfab Asset Browser](docs/tools/sketchfab.md) | 1.4.0 | glTFモデル、非同期ダウンロード・進捗率・再試行、OpenPBR |
| [![PH](scripts/ntools/icons/polyhaven.png)](docs/tools/polyhaven.md) | [PolyHaven Asset Browser](docs/tools/polyhaven.md) | 5.4.8 | 植物SSSとASS Look Controller（SSS・Base Color・Coat）、木ごとのASS、HDRI |
| [![CITY](scripts/ntools/icons/city.png)](docs/tools/city_builder.md) | [Maya City Builder](docs/tools/city_builder.md) | 2.4.1 | OSM / PLATEAU / Procedural / 日本風の街並み生成 |
| [![MAT](scripts/ntools/icons/material.png)](docs/tools/material_creator.md) | [Material Creator](docs/tools/material_creator.md) | 1.3 | ローカルテクスチャ / JSONからOpenPBR作成 |
| [![RIG](scripts/ntools/icons/quadruped.png)](docs/tools/quadruped.md) | [Quadruped Quick Rig](docs/tools/quadruped.md) | 2.4.0 | 四足ガイド、IK/FK、試験的なリターゲット |
| [![VDB](scripts/ntools/icons/embergen.png)](docs/tools/embergen.md) | [EmberGen Volume Importer](docs/tools/embergen.md) | 1.6.1 | VDB連番のStart Frame・Playback Speed・表示範囲制御、Arnold Fire/Smoke、Bifrost VP2プレビュー |
| [![ARN](scripts/ntools/icons/arnold_presets.png)](docs/tools/arnold_presets.md) | [Arnold Scene Render Presets](docs/tools/arnold_presets.md) | 2.1 | CPU/GPUレンダープリセット・透明物/ボリューム・デノイザー・変更前後の比較 |
| [![ABC](scripts/ntools/icons/alembic_baker.png)](docs/tools/alembic_baker.md) | [Alembic Geometry Baker](docs/tools/alembic_baker.md) | 1.0.3 | アニメーションメッシュのAlembicベイク・検証・素材復元・レイヤー切替 |
| [![集合！](scripts/ntools/icons/collector_whistle.png)](docs/tools/data_collector.md) | [データ集合ツール / Data Collector](docs/tools/data_collector.md) | 1.1 | プロジェクト外のテクスチャ・キャッシュ・参照シーン等をコピーして再リンク |


> **v1.0.27: Sketchfab Asset Browser v1.4.0** — macOSのアーカイブダウンロードにあった90秒の総時間制限を廃止。ダウンロード進行中は%と転送量を表示し、キャンセル可能にしました。通信が60秒止まった場合は「続ける（再試行）／キャンセル」を確認します。対応サーバーでは途中までのデータから再開し、非対応の場合は最初からやり直します。UIを止めないバックグラウンド通信へ変更。Maya実機未検証。

> **v1.0.26: SSS Color Exposure / PolyHaven v5.4.8** — Plant SSSタブに **SSS Color Exposure (stops)**（初期値0、-4～+4）を追加。葉・草のSubsurface Color用aiColorCorrectのExposureをArnold User Dataで制御し、Base Color Exposureや元テクスチャには影響しません。ASS出力時にチャンネルを用意するため、**v1.0.25で生成したASSで新機能を使うには最初の1回だけ再生成**が必要です。その後はMayaから調整可能です。SSS Weight=1は葉を暗くする場合があります。Weight 0.1～0.3から調整してください。**Maya 2027実機での動作未検証。**

> **v1.0.25: Stand-in Look Controller / PolyHaven v5.4.7** — 新規にASS化するPolyHavenアセットに限り、Arnold User Dataによる安全な外観調整チャンネルを追加。PolyHaven上部の「Stand-in Look Controller」から選択したaiStandInのSSS Weight、SSS Color Saturation、Base Color Exposure/Saturation、Coat Weight（作成できた項目のみ）を変更できます。ASS本体を編集・再書き出しせず、シーン保存で設定を保持します。既存の旧ASSや外部製ASSには対応するチャンネルがないため、再インポートまたはArnold Operatorsによる個別の手動設定が必要です。別々の見た目を持つ複製ではAuto Instancingの無効化によりメモリ使用量が増える場合があります。**Maya 2027/MtoAでの実機レンダリング検証は未実施です。** 詳細は[Stand-in Lookガイド](docs/tools/polyhaven.md#stand-in-look-controllerv548)を確認してください。

> **v1.0.24: PolyHaven Asset Browser v5.4.6** — 草・葉のDiffuseからSubsurface ColorへaiColorCorrect（Multiply/Saturation調整）を自動接続。新規SSS Weightは初期0。幹・樹皮・岩は対象外。シーン内既存の草・葉向けの後付けボタンも追加（既存Weightは維持）。詳細は[植物SSSガイド](docs/tools/polyhaven.md#植物のsubsurface-colorsssv546)。

> **v1.0.23: Sketchfab Asset Browser v1.3.1** — SketchfabからのオンラインダウンロードおよびローカルglTFの取り込み前に「Set Projectをしましたか？」を確認します。現在のプロジェクトを表示し、「いいえ」で中止。「次のツール起動時まで表示しない」は、このウィンドウで同じプロジェクトを使っている間だけ有効です。ローカルglTFの元ファイルは自動コピーしません。

> **v1.0.22: ワンクリックアンインストール** — UninstallボタンからMaya標準のシェルフ削除確認を表示し、削除を承認した場合のみnTools本体をバックアップに移動します。コードのコピー、Shelf Editor、手動の再起動前操作は不要です。対象ツールのウィンドウや通信処理が動いている場合、または不明なシェルフ項目がある場合は削除を中止します。完了後はMayaを再起動してください。Maya標準の確認画面はOSと言語設定により文言が異なることがあります。

> **v1.0.21: PolyHaven v5.4.5 / 集合アイコン更新** — ASS書き出し前のマテリアル確認で、「編集可能メッシュで保持（推奨）」の表示を「編集可能メッシュで保持」に変更。実行の選択肢や動作は変更していません。データ集合ツールのアイコンから「集合！」の重複文字を削除し、ホイッスルを大きく配置しました。Update時に既存の集合ボタンの画像だけを更新し、他のシェルフボタンは再作成しません。

> **v1.0.20: PolyHaven v5.4.4** — 高負荷モデルの警告に「Separate independent trees / groups into ASS」チェックを追加しました。「複数の木や草がある場合」に使う、1回限りのオプションです。初期OFFで、チェック時にStand-inを選んだそのアセットだけに適用します。通常メッシュの選択・キャンセル時には無視し、次のアセットにも引き継ぎません。独立グループが判別できない場合、個別ASS化は保証されません。

> **v1.0.18: PolyHaven v5.4.2** — 検索入力をタブ内の1欄に統一しました。Local Library / Poly Haven Assets / Poly Haven HDRIsで同じ検索を使えます。`Separate independent trees / groups into ASS` は初期OFFとなり、別アセットの選択やインポート開始後に自動でOFFへ戻ります。Stand-inが必要なときだけチェックしてください。

> **v1.0.17: PolyHaven v5.4.1** — ウィンドウ上部の検索欄を共通検索として修正しました。Local Library・Poly Haven Assets・Poly Haven HDRIsのどのタブでも検索でき、オンラインタブ内の検索欄とも入力を同期します。上部のカテゴリ選択もモデル・サーフェス・植物のオンライン絞り込みに反映されます。

> **v1.0.16: PolyHaven v5.3.1** — 「Import as Arnold Stand-in」は1回のインポートにだけ有効です。高負荷警告でStand-inを選んだ場合も、次のアセットのチェックをONにしません。手動でONにした場合はインポート開始時（オンラインはダウンロード予約時）に自動OFFへ戻ります。別アセットを選択した場合もOFFになります。

> **v1.0.16: PolyHaven v5.3** — 高負荷アセット（Poly Havenの掲載ポリゴン数50万以上、またはFBX/OBJ本体100 MiB以上）にStand-in推奨の確認を表示します。チェックがOFFでも自動変更せず選択できます。Arnold Stand-in書き出し時、独立して配置されたFBXオブジェクトグループを判定できた場合は個別のASSとプロキシに分離します。グループが重なる場合や1メッシュに結合されたデータは誤分割を避け1つのASSにします。Maya 2027での実機検証が必要です。

> **v1.0.13: データ集合ツール再スキャン修正** — 再スキャン時にウィンドウ全体を閉じず、一覧だけを更新します。未登録のUSDノードタイプの照会をスキップして警告を抑制し、チェック状態も保持します。実機での確認は必要です。

> **v1.0.12: データ集合ツール追加** — シェルフのRIG右側、Separator左側に「集合！」アイコンを追加。外部ファイルを一覧から選択してプロジェクト内へコピー・再リンクできます。元ファイルは削除せず、実行前の保存済みシーンをバックアップします。**すべての外部依存を完全に収集できるわけではないため、必ず別PC等で確認してください。**

> **v1.0.11: 原則再起動不要のUpdate** — 未使用・終了済みのツールのPythonコードは更新後に再読込でき、Mayaを閉じずに最新版を使用できます。更新対象のツールウィンドウやバックグラウンド処理が動いている場合、更新を行わず終了を案内します。安全に読み込みを切り替えられなかった場合のみ再起動が必要です。**v1.0.10以前から初めてv1.0.11へ更新する場合、旧Updaterが再起動フラグを立てるため、一度だけMayaの再起動が必要です。**

> v1.0.10ではSketchfab Asset Browser v1.3を収録し、Specular-GlossinessからMetallic-Roughnessへの変換に対応しました（テクスチャ・透明度を含む）。全glTF拡張に対応するわけではありません。

> v1.0.5では各ツール右上にHelpを追加し、シェルフにHelpを追加しました。既存4ツールのマニュアルに操作図・GIF・MP4を掲載しています（実機キャプチャではありません）。v1.0.7でRIGとHelpの間にSeparatorを追加しました。v1.0.8ではCITYをMATの左に、v1.0.12ではデータ集合ツールをRIGの右に追加しました。v1.0.3〜1.0.7からはUpdate → Maya再起動 → Update（もう一度）で移行できます。管理コードの実行は不要です。

## 初回導入（学生）

v1.0.9以降、インストール時に利用上の注意の確認・同意が必要です。未チェックでは導入できません。確認画面はオフラインでも全文を表示し、同意の記録や個人情報を外部送信しません。既存のUpdate処理は変更していないため、シェルフからの通常更新では同意画面は表示されません。

1. [GitHub](https://github.com/nmasaaki-web/nTools) の Code → Download ZIP を選択し、展開する。
2. Mayaを起動し、Fileメニュー・メニューセット・シェルフが正常に表示されていることを確認。作業中のシーンを保存する。
3. 展開した `install.py` をMayaのビューポートへドラッグ＆ドロップ。確認画面で免責事項・利用上の注意を読み、**「利用上の注意を確認し、内容に同意します。」** にチェックを入れる。チェックすると **Install + Shelf** と **Files Only** が有効になる。**Install + Shelf** を選ぶと、未登録ならnToolsシェルフを作成し、既知の旧構成なら不足するCity Builder・VDB・ARN・ABC・データ集合ツール・管理ボタン・Separatorだけを追加する。**Files Only** は本体だけを導入する（安全確認用）。同意しない場合はCancelを選択すると、ファイルもシェルフも変更されない。
4. 初回導入は再起動不要。nToolsタブを選び、9ツール、Separator、Help、Uninstall、右端Updateをすぐに使用できる。初回の実機検証では後から再起動してシェルフの保持も確認する。

ドラッグできない場合はScript Editorの **Python** タブで実行し、展開した `install.py` を選択：

```python
import maya.cmds as cmds
import runpy
p = cmds.fileDialog2(fileMode=1, fileFilter='Python (*.py)', caption='Select nTools install.py') or []
if p:
    runpy.run_path(p[0], run_name='__main__')
```

## 旧版 v1.0.0〜1.0.2 からの移行（重要）

旧版のUpdateはシェルフを再登録するため、**旧版のUpdateを押さず**、最新版のZIPをダウンロードして上記のインストールを行う。まずFiles Onlyを選択し、Mayaを再起動してUIが正常か確認することを推奨。Files Onlyでは既存のnToolsシェルフを変更しない。再起動後、正常な既知のシェルフならUpdateで不足するCity Builder・VDB・ARN・ABC・データ集合ツール・管理ボタン・Separatorを追加できる。タブがない場合は次のRepair Shelfを実行する。

## 管理・修復・アンインストール

通常はシェルフ右端の **Update** だけで更新できます。下の管理コードは修復などの必要時にのみ、Maya Script EditorのPythonタブで実行：

```python
import sys
import maya.cmds as cmds
p = cmds.internalVar(userScriptDir=True)
if p not in sys.path:
    sys.path.insert(0, p)
from ntools import installer as nt
nt.manage()
```

- **Update**：GitHub mainの新しいバージョンを確認して本体を更新。最新版の場合も既存シェルフを確認し、既知の構成なら不足するCity Builder / VDB / Arnold Presets / Alembic Baker / データ集合ツール / Help / UninstallとSeparatorを追加して順序を整える。シェルフ全体は再構築しない。v1.0.11以降は更新対象のツールが閉じていれば、原則として再起動不要。実行中ならファイル置換前に中止して終了後の再実行を案内し、Python切替失敗時だけ再起動を求める。
- **Repair Shelf**：シェルフが存在しないときにだけ登録。既存タブは変更しない。既存のタブを作り直したい場合はMaya標準のShelf EditorでnToolsのみを削除・保存し、再起動してからRepair Shelf。既存のシェルフファイルが残っている場合は安全のため中止する。
- **Add Help Button**：管理用の手動同期（通常はUpdateで不要）。CITYをMATの左に追加し、RIG → Separator → Help → Uninstall → Updateの順にする。元の4ツールと他のシェルフは変更しない。
- **Add Uninstall Button**：旧管理メニューとの互換用。Add Help Buttonと同じ管理ボタン同期を行う。
- **Uninstall**：ボタンを押すとMaya標準の確認ウィンドウが表示されます。削除を承認した場合にのみnTools専用シェルフと本体を削除します。本体は復元可能なバックアップに移動し、Maya.env・他のシェルフ・シーンは変更しません。キャンセルした場合はアンインストールしません。通信や生成処理中のツールがある場合、不正なシェルフ設定や管理対象外のボタンがある場合は中止します。正常に終了したらMayaを再起動してください。

Updateは本体更新に加え、必要な場合だけCity Builder・VDB・Arnold Presets・データ集合ツール・管理ボタン・Separatorを同期します。UninstallはMaya標準の確認ウィンドウから完結する方式です。

初回導入では再起動不要です。v1.0.11以降の更新では未使用のツールを読み込み直すため原則再起動不要です。通信・生成処理中のツールは閉じてからUpdateを再実行してください。旧v1.0.10以前からの初回移行時、および安全なコード切替に失敗した場合、アンインストール後は再起動が必要です。



## v1.0.3〜1.0.7からの移行（スクリプト不要）

1. GitHubに最新版が公開されている状態で、既存のシェルフ右端のUpdateを押す。
2. 本体更新後、Mayaを再起動する。旧版の更新処理はCITYの追加を知らないため、シェルフ構成不一致と表示されることがある。本体更新が完了していれば再起動後のUpdateで移行できる。
3. **Updateをもう一度押す。** 本体が最新版でも不足するCity Builder・VDB・ARN・ABC・データ集合ツール・管理ボタン・Separatorを確認・追加する。SF → PH → CITY → MAT → RIG → VDB → ARN → ABC → 集合！ → Separator → Help → Uninstall → Updateの順になる。この操作だけなら再起動不要。

既にv1.0.8以降を読み込んでいる場合、Updateの1回の操作で本体更新とシェルフの同期を行う。ただしv1.0.10以前のUpdaterを実行してv1.0.11に移行する最初の1回は、旧Updaterの仕様上再起動が必要。新規導入は最初から11ボタンと1個のSeparatorを登録する。

カスタムボタンや未知のツール構成がある場合、自動同期を中止して本体を保持する。既知のCity Builder・データ集合ツールの追加のみ自動移行対象。未知のツール追加・削除は対象外。

## 動画・実機撮影

既存4ツールのマニュアルには4ステップの操作図、GIF、MP4があります。City Builderは日本語の操作手順とモード別ガイドを掲載しています。Material CreatorはFabのQuixel Megascans Stone Surfaceを題材にしています。実際の素材を使うデモスクリプト、実機撮影とYouTube公開の手順は [撮影・実機検証ガイド](docs/capture_guide.md) を参照。素材本体は含みません。

## PolyHaven：植物SSSへの対応（v1.0.24）

新規に読み込む草・葉のOpenPBRマテリアルでは、Diffuse（Base Color）の出力から
`aiColorCorrect`（**Multiply=1.0、Saturation=1.0**）を経由して
**Subsurface Color** へ接続します。**Subsurface Weightの初期値は0**であり、
必要に応じて手動で上げるまでSSSの見た目は有効になりません。
植物の判定は材質名・アセット分類・Opacity情報によるもので、画像の中身を分析するものではありません。
幹、樹皮、枝、木材、岩などのSSS接続は追加しません。既存のSubsurface Color接続は上書きしません。

すでにシーンに読み込んだ草・葉には、PHウィンドウ上部の **「植物SSS（既存シーン）」** から
安全に後付けできます（名前で判別できる材質のみ、**既存のWeightとThin Walledは変更しません**）。
詳しくは [PolyHavenマニュアル](docs/tools/polyhaven.md#植物のsubsurface-colorsssv546) を参照してください。

## 利用時の注意

- File → Set Project を行ってからアセットやマテリアルを読み込む。
- SketchfabのAPIトークンは各自取得し、公開リポジトリに保存しない。モデルごとのライセンス・作者表示を確認。アニメーションやスキンは未対応。
- Poly Haven・Material CreatorはArnold / OpenPBRが必要。アセットの種類によってFBX等のプラグインが必要。
- City Builderのオンライン地図・OSM・PLATEAU・GSIはネット接続が必要。まず200〜500 mの小範囲で試す。PLATEAUは日本のみ、データが大きい場合は数GB以上の空き容量を確保。地図データの出典・利用条件を守る。
- 四足リグはMotionMaker/HumanIK認定リグではない。転送は試験的機能。必ずシーンのコピーで試す。
- Updateはインターネット接続が必要。学内プロキシ等で失敗した場合は新ZIPから手動導入する。

## 免責事項・利用上の注意

### 1. 現状有姿での提供・無保証

nTools（各ツール、インストーラー、更新・削除機能、サンプル、マニュアルを含み、以下「本ツール」）は、教育・制作支援を目的として現状有姿（AS IS）で無償提供されます。開発者および配布者は、本ツールの正確性、完全性、品質、安全性、特定目的への適合性、第三者の権利を侵害しないこと、継続的な動作、すべてのMaya・OS・プラグインとの互換性、エラーや不具合がないことを保証しません。

### 2. 損害に関する免責

本ツールの導入、利用、更新、変更、削除、利用不能、その他本ツールに関連する行為は、利用者自身の判断と責任で行ってください。

開発者および配布者は、法令上責任を負う場合を除き、本ツールに起因または関連して生じた直接的・間接的・付随的・特別・結果的損害について責任を負いません。これには、重大なエラー、Mayaのクラッシュや起動不能、UI・設定の破損、シーン・制作データ・プロジェクトの破損や消失、作業の中断、復旧費用、納期の遅延、利益・機会の逸失、第三者との紛争などが含まれます。

ただし、この免責は開発者または配布者の故意もしくは重大な過失により生じた損害には適用されません。また、消費者契約法その他の適用法令により免責が認められない責任を免除・制限するものではありません。

### 3. 違法・不正利用の禁止と利用者の責任

本ツールを犯罪その他の法令違反、不正アクセス、詐欺、嫌がらせ、個人情報やプライバシーの侵害、著作権その他の第三者の権利の侵害等に利用することを禁止します。アクセス制限の回避、無許可のデータ取得、第三者サービスへの過度な負荷を生じさせる行為も禁止します。

利用者は、自らの利用行為および取得・生成・加工・公開・配布するデータや成果物について、適用法令と利用条件を遵守する責任を負います。利用者による違法・不正な利用から生じる刑事上・民事上その他の責任は、法令に従い当該行為を行った者が負います。本ツールの提供は、違法行為を許可、推奨、援助するものではありません。本項は、開発者・配布者が法令上負う責任を免除するものではありません。

### 4. バックアップと安全な利用

- インストール・更新・アンインストール前に、Mayaの設定、シーン、プロジェクト、テクスチャなどを別の場所にバックアップしてください。重要な制作データは複製したシーンで動作を確認してください。
- 重要な提出物、卒業制作、業務用プロジェクトなどに適用する前に、使用するOS・Maya・プラグインの環境で十分に検証してください。重大な損害を招く用途や人命・安全に関わる用途には使用しないでください。
- 不具合や異常を確認した場合は直ちに利用を中止し、バックアップを保持したうえで、[安全性と復旧](#安全性と復旧) の手順を参照してください。
- インストール・実行にあたっては、大学・所属組織の情報セキュリティ規則、ソフトウェア利用規則およびAutodesk製品の利用条件に従ってください。

### 5. 外部サービス・素材・地図データ

- Sketchfab、Poly Haven、Fab / Megascans、OpenStreetMap、Overpass、Project PLATEAU、国土地理院（GSI）等には、それぞれの利用規約、ライセンス、API利用条件が適用されます。本ツールの利用によって第三者の素材やデータの利用権が追加で付与されることはありません。
- モデル・テクスチャ・HDRI・地図データ等を利用する際は、個別のライセンス、クレジット・出典表示、商用利用・改変・再配布の可否等を確認してください。取得した素材やデータの権利は、それぞれの権利者に帰属します。
- City Builderの建物高、地形、道路、街路設備等には推定・簡略化された情報が含まれます。測量、設計上の安全判断、ナビゲーション等の正確性が必要な用途には使用しないでください。
- 外部サービスの停止、仕様変更、通信制限、料金、データの正確性等について、本ツールは保証しません。ネットワーク通信や外部サービスへのアクセスに伴う利用条件の遵守は利用者の責任です。

### 6. セキュリティと個人情報

- 本ツールはPythonコードをMaya上で実行し、機能に応じてローカルファイルの読み書きや外部サービスとの通信を行います。信頼できる配布元から取得し、内容を確認してから使用してください。
- SketchfabなどのAPIトークン、パスワード、個人情報、大学・企業の機密情報をGitHubの公開リポジトリやIssue、ログ、スクリーンショット等に投稿しないでください。
- 地図機能では選択した地域の座標等が外部サービスに送信されることがあります。各サービスのプライバシーポリシーを確認し、公開・送信に適さない情報を扱わないでください。

### 7. サポート・公式性

本ツールは授業・制作支援のための独立したツールセットであり、Autodeskや各外部サービスの公式製品・公式サポートではありません。継続的な開発、更新、修正、個別サポート、データ復旧を保証するものではありません。配布や機能の提供を変更・終了する場合があります。

## 安全性と復旧

v1.0.10は通常更新でシェルフを再構築せず、Maya.env、userSetup、メニューセット、ワークスペース、他のシェルフを直接編集しない。シェルフ登録・削除の直前にメニュー状態を確認し、関連する設定ファイル（存在するもの）をコピーして保存する。Mayaの標準処理による設定変更はあり得る。

本体はMayaのユーザースクリプトディレクトリ内の `ntools` に保存。バックアップは同じ親フォルダ内の `.ntools-backup-*`、`.ntools-uninstalled-*`、`.ntools-ui-backups`。バックアップを自動で削除しない。シェルフ登録失敗時は本体を保持し、UIを自動削除・全設定復元しない。

UIがおかしくなった場合は操作を中止し、Mayaの再起動・標準のメニューセット復元を試す。設定をリセットする場合は、Mayaを終了してから設定フォルダを削除ではなく名前変更してバックアップする。詳しくは [管理者向けガイド](docs/maintainer.md)。

公開コードを信頼できることを確認してからインストールしてください。SHA-256は配布内の整合性検証であり、署名による作者認証ではありません。

## v1.0.0〜1.0.2の起動エラー復旧（重要）

旧版では `saveShelf` に `.mel` 付きのパスを渡していたため、二重拡張子のシェルフができる可能性があります。`nTools.mel` タブや `Object 'nTools.mel' not found` が出る場合は、旧版を再実行しないでください。

1. Mayaを終了し、2027の設定フォルダをバックアップ。
2. `prefs/shelves` 内のnTools関連ファイル（`shelf_nTools.mel`、`shelf_nTools.mel.mel`、`.deleted` 等）を設定フォルダ外へ移動。他のシェルフは移動しない。
3. `prefs/userPrefs.mel` を設定フォルダ外へ退避して再起動。必要なら `prefs` 全体を名前変更して初期化。設定が一部初期化されるのでバックアップを保持。Maya.envは削除不要。
4. UIが正常に戻った後、最新版の `install.py` からFiles Onlyで導入し、再起動。その後Repair Shelfを実行し、再起動して検証。旧版のUpdateは使わない。

新版は拡張子なしのパスを `saveShelf` に渡し、期待したファイルの存在と異常なシェルフ名を検査します。実際のMaya 2027.2での確認が完了するまでは学生に配布しないでください。
