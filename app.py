from __future__ import annotations

import streamlit as st

from pages import research

st.set_page_config(page_title="キーワード調査", page_icon="🔎", layout="wide")


@st.dialog("このアプリの使い方", width="large")
def show_usage() -> None:
    st.markdown(
        """
### 1. キーワードを入力する

「キーワード調査」画面で、調べたい語句を1行に1件ずつ入力します。CSVを選択した場合は、ヘッダーなしの**1列目**をキーワードとして読み込みます。UTF-8（BOM付き）とCP932のCSVに対応しています。

### 2. 調査を実行する

「検索指標を取得」を押すと、各キーワードの月間平均検索ボリューム、競合性、入札単価の目安を取得します。Google Ads APIを設定していない場合は、画面確認用のダミーデータを表示します。

### 3. 結果を絞り込み・保存する

結果一覧のキーワード検索、競合性、検索ボリュームの範囲で絞り込めます。「CSVをエクスポート」では、現在絞り込んでいる結果だけを保存できます。

### 4. グラフを確認する

「グラフ」画面で比較したいキーワードを選ぶと、月ごとの検索ボリューム推移を折れ線で確認できます。線が高いほどその月の検索ボリュームが多く、線の上下は季節性や需要変化の目安です。複数の線を比べることで、キーワードごとの規模や時期による違いを把握できます。

### 補足

- 「関連キーワード」では、起点のキーワードまたはURLから候補を取得し、選択した候補を追加調査できます。
- 数値は広告プランニング用の指標です。ダミーモードの数値は実測値ではありません。
        """
    )


st.sidebar.caption("ローカル専用・Google Ads API 対応")
if st.sidebar.button("使い方を開く", use_container_width=True):
    show_usage()

research.render()
