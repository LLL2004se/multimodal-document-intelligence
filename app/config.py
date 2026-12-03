from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Multimodal Document Intelligence"
    database_path: str = "data/documents.db"
    upload_dir: str = "data/uploads"
    max_upload_mb: int = 15
    tesseract_cmd: str | None = None
    vlm_enabled: bool = False
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    vlm_model: str = "gpt-4o-mini"
    review_confidence_threshold: float = 0.75
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
