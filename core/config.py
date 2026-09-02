from pydantic_settings import BaseSettings, SettingsConfigDict


class WebSettings(BaseSettings):
    session_secret: str = "dev-insecure-change-me"
    max_upload_mb: int = 8
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    session_max_age: int = 60 * 60 * 16
    disable_watchdog: bool = False

    team_answers_dir: str = "team_answers"
    puzzle_photo_path: str = "photo_hint"
    puzzle_answer_photo_path: str = "photo_answer"
    bereal_photo_path: str = "photo_bereal"

    standart_puzzle_count: int = 18
    contributor_puzzle_count: int = 3
    graffiti_puzzle_count: int = 9

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


web_settings = WebSettings()
