from __future__ import annotations

import streamlit as st

from config import CACHE_FILE, get_settings, save_settings
from services.cache import JsonCache
from services.oauth import GoogleConnection, REDIRECT_URI


@st.fragment(run_every="1s")
def _connection_status() -> None:
    connection = st.session_state.get("google_connection")
    if connection is None:
        return
    if connection.done.is_set():
        if connection.error:
            st.error(connection.error)
            del st.session_state["google_connection"]
            st.session_state["google_connection_error"] = connection.error
            st.rerun()
        try:
            save_settings({"client_id": connection.client_id,
                           "client_secret": connection.client_secret,
                           "refresh_token": connection.refresh_token})
        except OSError:
            st.error("認証は完了しましたが、設定を保存できませんでした。保存先の書き込み権限を確認し、再試行してください。")
            return
        del st.session_state["google_connection"]
        st.session_state["google_connection_success"] = True
        st.rerun()
    st.info("ブラウザでGoogleアカウントを選び、アクセスを許可してください。認証の待ち時間は3分です。")
    if connection.authorization_url:
        st.link_button("認証画面を開く（自動で開かない場合）", connection.authorization_url)


def _standalone_page(render_page):
    if __name__ == "__main__":
        render_page()
    return render_page


@_standalone_page
def render() -> None:
    st.title("設定")
    settings = get_settings()
    st.caption("認証情報はローカルの `.env` に保存され、Gitの管理対象外です。")
    if st.session_state.pop("google_connection_success", False):
        st.success("Googleと連携しました。リフレッシュトークンを自動保存しました。")
    if error := st.session_state.pop("google_connection_error", None):
        st.error(error)
    _connection_status()
    connecting = "google_connection" in st.session_state
    with st.expander("Google連携の初回設定・うまくいかない場合"):
        st.markdown(
            "このPC上でブラウザとアプリを使用してください。クライアントIDとシークレットを入力して"
            "「Googleと連携」を押すと、認証後にトークンを自動保存します。お客様IDなどは「設定を保存」で保存してください。\n\n"
            "**ウェブアプリケーション用のOAuthクライアントの場合**は、Google Cloud Consoleで"
            "「承認済みのリダイレクトURI」に次のURLを追加してください（末尾の `/` も必要です）。"
        )
        st.code(REDIRECT_URI)
        st.caption("デスクトップアプリ用クライアントの場合、このURLの登録は不要です。Google Adsにアクセスできるアカウントで認証してください。")
    with st.form("settings"):
        st.subheader("Google Ads API 認証")
        client_id = st.text_input("OAuth クライアントID", value=settings.client_id, type="password")
        client_secret = st.text_input("OAuth クライアントシークレット", value=settings.client_secret, type="password")
        refresh_token = st.text_input("リフレッシュトークン", value=settings.refresh_token, type="password")
        customer_id = st.text_input("Google Ads お客様ID（ハイフンなし）", value=settings.customer_id)
        login_customer_id = st.text_input("ログインお客様ID（任意、MCC用）", value=settings.login_customer_id)
        st.subheader("対象・キャッシュ")
        location_id = st.text_input("地域ID（日本: 2392）", value=settings.location_id)
        language_id = st.text_input("言語ID（日本語: 1005）", value=settings.language_id)
        related_days = st.number_input("関連キーワードのキャッシュ日数", min_value=0, value=settings.related_cache_days)
        metrics_days = st.number_input("検索指標のキャッシュ日数", min_value=0, value=settings.metrics_cache_days)
        batch_size = st.number_input("API一括取得数", min_value=1, max_value=10000, value=settings.batch_size)
        force_refresh = st.checkbox("常にキャッシュを無視する", value=settings.force_refresh)
        connect = st.form_submit_button("Googleと連携", disabled=connecting)
        submitted = st.form_submit_button("設定を保存", disabled=connecting)
    if connect:
        if not client_id.strip() or not client_secret.strip():
            st.error("OAuth クライアントIDとシークレットを入力してください。")
        else:
            connection = GoogleConnection(client_id, client_secret)
            st.session_state["google_connection"] = connection
            connection.start()
            st.rerun()
    if submitted:
        save_settings({"client_id": client_id, "client_secret": client_secret,
                       "refresh_token": refresh_token, "customer_id": customer_id, "login_customer_id": login_customer_id,
                       "location_id": location_id, "language_id": language_id, "related_cache_days": related_days,
                       "metrics_cache_days": metrics_days, "batch_size": batch_size, "force_refresh": force_refresh})
        st.success("設定を保存しました。")
    st.divider()
    st.subheader("キャッシュ")
    if st.button("キャッシュを全削除", type="secondary"):
        JsonCache(CACHE_FILE).clear()
        st.success("キャッシュを削除しました。")
