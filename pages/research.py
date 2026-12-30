from __future__ import annotations

import pandas as pd
import streamlit as st

from config import CACHE_FILE, get_settings
from services.cache import JsonCache
from services.export import results_frame, to_excel_csv, keywords_from_csv
from services.google_ads import create_provider
from services.keyword import KeywordResearchService, normalize_keywords


def _service() -> KeywordResearchService:
    settings = get_settings()
    return KeywordResearchService(create_provider(settings), JsonCache(CACHE_FILE), settings)


def _restore_cached_results() -> list[dict]:
    settings = get_settings()
    return JsonCache(CACHE_FILE).values("metrics", settings.metrics_cache_days)


def _filtered_results(results: list[dict]) -> pd.DataFrame:
    frame = results_frame(results)
    if frame.empty:
        return frame
    text = st.text_input("キーワードで絞り込み")
    competitions = st.multiselect("競合性", ["低", "中", "高", "不明"], default=["低", "中", "高", "不明"])
    volumes = pd.to_numeric(frame["月間平均検索ボリューム"], errors="coerce")
    volume_max = max(0, int(volumes.max())) if volumes.notna().any() else 0
    include_unknown = st.checkbox("検索ボリューム不明を含める", value=True)
    # Streamlit の slider は min_value と max_value に同じ値を許可しない。
    # 全件 0 の場合にも上限を 1 にして、スライダー自体は無効化する。
    slider_max = max(1, volume_max)
    min_volume, max_volume = st.slider(
        "月間平均検索ボリューム",
        0,
        slider_max,
        (0, slider_max),
        disabled=volume_max == 0,
    )
    if volume_max == 0:
        st.caption("検索ボリュームがすべて 0 または不明のため、ボリュームでの絞り込みはできません。")
    filtered = frame[
        frame["競合性"].isin(competitions)
        & (volumes.between(min_volume, max_volume) | (volumes.isna() & include_unknown))
        & frame["キーワード"].str.contains(text, case=False, na=False, regex=False)
    ]
    return filtered.sort_values("月間平均検索ボリューム", ascending=False)


def _standalone_page(render_page):
    if __name__ == "__main__":
        render_page()
    return render_page


@_standalone_page
def render() -> None:
    st.title("キーワード調査")
    settings = get_settings()
    if "results" not in st.session_state:
        st.session_state.results = _restore_cached_results()
    if settings.ads_configured:
        st.success("Google Ads API モード（日本・日本語）")
    else:
        missing = "、".join(settings.missing_ads_settings)
        st.info(
            "ダミーモード: 設定画面で Google Ads API の認証情報を保存すると実データに切り替わります。"
            f" 未設定: {missing}"
        )

    uploaded = st.file_uploader("CSVからキーワードを読み込む（先頭列、UTF-8 / CP932）", type="csv")
    imported = []
    if uploaded:
        try:
            imported = keywords_from_csv(uploaded.getvalue())
            st.caption(f"{len(imported)} 件を読み込みました。")
        except ValueError as error:
            st.error(str(error))
    keyword_text = st.text_area("キーワード（1行に1件）", value="\n".join(imported), height=170, placeholder="創作 ブログ\n小説 書き方")
    force_refresh = st.checkbox("キャッシュを無視して再取得", value=settings.force_refresh)
    keywords = normalize_keywords(keyword_text)
    input_count = sum(bool(line.strip()) for line in keyword_text.splitlines())
    st.caption(f"入力 {input_count} 件／調査対象 {len(keywords)} 件（重複 {input_count - len(keywords)} 件を除外、空行は対象外）")
    if st.button("検索指標を取得", type="primary"):
        keywords = normalize_keywords(keyword_text)
        if not keywords:
            st.warning("キーワードを1件以上入力してください。")
        else:
            try:
                with st.spinner(f"{len(keywords)} 件を調査中…"):
                    st.session_state.results = _service().research(keywords, force_refresh)
                unknown = sum(item.get("average_monthly_searches") is None for item in st.session_state.results)
                st.success(f"調査対象 {len(keywords)} 件の結果を表示します。検索ボリュームあり {len(keywords) - unknown} 件／不明 {unknown} 件。")
            except Exception as error:
                st.error(f"取得に失敗しました: {error}")

    st.divider()
    st.subheader("関連キーワード")
    source_type = st.radio("起点", ["キーワード", "URL"], horizontal=True)
    seed = st.text_input("起点キーワードまたはURL", placeholder="創作 ブログ または https://example.com/")
    if st.button("関連キーワードを取得"):
        if not seed.strip():
            st.warning("起点を入力してください。")
        else:
            try:
                with st.spinner("候補を取得中…"):
                    st.session_state.related_keywords = _service().related(seed.strip(), source_type == "URL", force_refresh)
            except Exception as error:
                st.error(f"取得に失敗しました: {error}")
    related = st.session_state.get("related_keywords", [])
    if related:
        chosen = st.multiselect("追加調査する関連キーワード", related, default=related)
        if st.button("選択した関連キーワードを調査"):
            try:
                with st.spinner("検索指標を取得中…"):
                    new_results = _service().research(chosen, force_refresh)
                existing = {item["keyword"].casefold(): item for item in st.session_state.get("results", [])}
                added = sum(item["keyword"].casefold() not in existing for item in new_results)
                existing.update({item["keyword"].casefold(): item for item in new_results})
                st.session_state.results = list(existing.values())
                st.success(f"{len(new_results)} 件を調査しました。新規追加 {added} 件／既存更新 {len(new_results) - added} 件。")
            except Exception as error:
                st.error(f"取得に失敗しました: {error}")

    results = st.session_state.get("results", [])
    if results:
        st.divider()
        st.subheader("検索結果")
        filtered = _filtered_results(results)
        unknown = sum(item.get("average_monthly_searches") is None for item in results)
        st.caption(f"表示 {len(filtered)} 件／全 {len(results)} 件（検索ボリュームあり {len(results) - unknown} 件／不明 {unknown} 件）")
        st.caption("「類似語と統合」の指標はAPI代表語と類似語をまとめた値です。各行の個別検索数ではありません。")
        st.dataframe(filtered.style.format(na_rep="不明"), use_container_width=True, hide_index=True)
        st.download_button("CSVをエクスポート", to_excel_csv(filtered), "keyword_results.csv", "text/csv")
