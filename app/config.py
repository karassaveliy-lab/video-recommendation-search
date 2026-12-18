from pathlib import Path
from typing import Literal
import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

ROOT = Path(__file__).resolve().parent.parent

def config(name: str) -> dict:
    return yaml.safe_load((ROOT / "configs" / name).read_text(encoding="utf-8"))

TAX = config("taxonomy_v1.yaml")
RANK = config("ranking.yaml")
MODELS = config("models.yaml")

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_mode: Literal["demo", "live"] = "demo"
    database_url: str = "postgresql+psycopg://video:video@localhost:5432/video"
    qdrant_url: str = "http://localhost:6333"
    ranker_url: str = "http://localhost:8081"
    groq_api_key: str = Field(default="", repr=False)
    gemini_api_key: str = Field(default="", repr=False)
    asr_model: str = "whisper-large-v3-turbo"
    vision_model: str = "gemini-3.5-flash-lite"
    aggregator_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = Field(default=768, ge=768, le=768)
    max_video_seconds: int = Field(default=120, gt=0)
    max_video_bytes: int = 52428800
    max_frames: int = Field(default=8, ge=1, le=32)
    max_api_retries: int = Field(default=2, ge=0, le=2)
    max_job_cost_usd: float = 0.25
    max_daily_api_cost_usd: float = 5
    cost_asr_usd: float = 0
    cost_vision_usd: float = 0
    cost_aggregation_usd: float = 0
    cost_embedding_usd: float = 0
    media_dir: str = "./data"

settings = Settings()

