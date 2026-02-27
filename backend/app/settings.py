from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # GitHub App
    github_app_id: str = ""
    github_private_key_path: str = "./private-key.pem"
    github_webhook_secret: str = ""

    # MongoDB
    mongodb_url: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "ai_pr_reviewer"

    # Redis
    redis_url: str = "redis://localhost:6379"

    # AI Providers
    openrouter_api_key: str = ""
    groq_api_key: str = ""
    huggingface_api_key: str = ""
    cerebras_api_key: str = ""

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "info"
    cors_origins: list[str] = ["http://localhost:3000"]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
