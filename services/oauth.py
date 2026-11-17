"""Local Google OAuth consent flow; never log credentials or callback URLs."""
from __future__ import annotations

from threading import Event, Thread

from google_auth_oauthlib.flow import InstalledAppFlow
from oauthlib.oauth2 import AccessDeniedError, MismatchingStateError

REDIRECT_URI = "http://localhost:8765/"
ADS_SCOPE = "https://www.googleapis.com/auth/adwords"


class GoogleConnection:
    """One bounded authorization attempt, owned by a Streamlit session."""

    def __init__(self, client_id: str, client_secret: str) -> None:
        self.client_id = client_id.strip()
        self.client_secret = client_secret.strip()
        self.authorization_url = ""
        self.refresh_token = ""
        self.error = ""
        self.done = Event()

    def start(self) -> None:
        Thread(target=self._authorize, daemon=True).start()

    def _authorize(self) -> None:
        connection = self

        class LocalFlow(InstalledAppFlow):
            def authorization_url(self, **kwargs):
                url, state = super().authorization_url(**kwargs)
                connection.authorization_url = url
                return url, state

        try:
            flow = LocalFlow.from_client_config(
                {"installed": {
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }},
                scopes=[ADS_SCOPE],
                autogenerate_code_verifier=True,
            )
            credentials = flow.run_local_server(
                host="localhost", bind_addr="127.0.0.1", port=8765,
                open_browser=True, authorization_prompt_message=None,
                success_message="Google authorization received. Return to the app to check the connection result.",
                timeout_seconds=180, prompt="consent", access_type="offline",
            )
            if not credentials.refresh_token:
                self.error = "リフレッシュトークンが取得できませんでした。もう一度連携し、アクセスを許可してください。"
            else:
                self.refresh_token = credentials.refresh_token
        except AccessDeniedError:
            self.error = "Googleとの連携がキャンセルされました。必要なアクセスを許可して、もう一度お試しください。"
        except MismatchingStateError:
            self.error = "認証の確認に失敗しました。古い認証タブを閉じ、もう一度連携してください。"
        except OSError:
            self.error = "認証用ポート8765を開けないか、Googleに接続できませんでした。他の認証処理やネットワークを確認してください。"
        except AttributeError:
            # Includes WSGITimeoutError (and older library timeout behavior).
            self.error = "認証が完了しませんでした。3分以内にGoogleでの認証を完了してください。"
        except Exception:
            self.error = "Googleとの連携に失敗しました。クライアントID・シークレット、戻り先URL、Google側のエラー表示を確認して再試行してください。"
        finally:
            self.done.set()
