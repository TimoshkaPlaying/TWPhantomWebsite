from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "TW Phantom Donate"
    db_path: str = "donate.db"
    webhook_secret: str = "change_me"
    payment_base_url: str = "https://example-payments.local/pay"

    plugin_token: str = "change_me_plugin_token"
    admin_password: str = "change_me_admin_password"
    session_secret: str = "change_me_session_secret"
    server_ip: str = "mc.phantomworld.ru"
    server_online: str = "0/200"
    rillik_grant_command: str = "rilliks add {nickname} {amount}"


settings = Settings()
