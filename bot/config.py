from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    token: str
    log_dir: str = "logs"
    poll_interval: float = 1.0
    poll_timeout: int = 60
    drop_pending_updates: bool = True
    close_loop: bool = False

    standart_puzzle_count: int = 18
    contributor_puzzle_count: int = 3
    graffiti_puzzle_count: int = 9
    count_puzzle_in_row: int = 4

    puzzle_photo_path: str = "photo_hint"
    puzzle_answer_photo_path: str = "photo_answer"
    team_answers_dir: str = "team_answers"
    puzzle_type_contributor: str = "contributor"
    puzzle_type_standart: str = "standart"
    puzzle_type_graffiti: str = "graffiti"
    puzzle_type_bereal: str = "bereal"

    db_host: str
    db_port: str
    db_user: str
    db_pass: str
    db_name: str
    connection_string_async: str
    connection_string_sync: str

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
