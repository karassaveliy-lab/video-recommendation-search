from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4
from pydantic import BaseModel, Field, model_validator
from app.config import TAX

Category = Literal["food","travel","sport","beauty","shopping","technology","culture","entertainment","education","other"]
Genre = Literal["review","tutorial","promo","vlog","humor","documentary","other"]
EventType = Literal["impression","view_end","like","unlike","save","unsave","share","follow","comment","not_interested","service_click"]

class Location(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

class Filters(BaseModel):
    city: str | None = None
    category: Category | None = None
    location: Location | None = None
    radius_km: float | None = Field(default=None, gt=0, le=20000)
    excluded_tags: list[str] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def paired(self):
        if (self.location is None) != (self.radius_km is None):
            raise ValueError("location and radius_km must be supplied together")
        return self

class Features(BaseModel):
    genre: Genre | None = None
    mood: dict[str, float] | None = None
    pace: float | None = Field(default=None, ge=0, le=1)
    occasion: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def normalize(self):
        if self.mood is not None:
            if set(self.mood) - set(TAX["moods"]) or any(not 0 <= v <= 1 for v in self.mood.values()):
                raise ValueError("invalid mood")
            total = sum(self.mood.values())
            if total <= 0:
                raise ValueError("empty mood distribution")
            self.mood = {k: v / total for k,v in self.mood.items()}
        if set(self.occasion) - set(TAX["occasions"]):
            raise ValueError("invalid occasion")
        return self

class Analysis(BaseModel):
    summary: str
    transcript: str = ""
    tags: list[str] = Field(default_factory=list, max_length=30)
    keywords: list[str] = Field(default_factory=list, max_length=30)
    features: Features
    language: str = "unknown"

    @model_validator(mode="after")
    def normalize_tags(self):
        self.tags = sorted({x.strip().casefold() for x in self.tags if x.strip()})
        self.keywords = sorted({x.strip().casefold() for x in self.keywords if x.strip()})
        return self

class Event(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    user_id: str = Field(min_length=1, max_length=100)
    video_id: str
    event_type: EventType
    event_ts: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    impression_id: str | None = None
    session_id: str | None = None
    properties: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_view(self):
        if self.event_ts.tzinfo is None:
            raise ValueError("event_ts requires timezone")
        if self.event_type == "view_end":
            active = self.properties.get("active_watch_ms")
            duration = self.properties.get("duration_ms")
            if not isinstance(active, (int,float)) or not isinstance(duration, (int,float)) or duration <= 0 or not 0 <= active <= duration:
                raise ValueError("invalid watch duration")
        return self

class SessionContext(BaseModel):
    mood: Literal["romantic","sad","joyful","calm","energetic","tense","neutral"] | None = None
    occasion: Literal["solo","couple","friends","family","group"] | None = None

class FeedRequest(BaseModel):
    user_id: str
    limit: int = Field(default=10, ge=1, le=50)
    filters: Filters = Field(default_factory=Filters)
    session_context: SessionContext = Field(default_factory=SessionContext)
    strategy: Literal["popular","onboarding","hybrid"] = "hybrid"

class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=10, ge=1, le=50)
    filters: Filters = Field(default_factory=Filters)
    mode: Literal["lexical","dense","hybrid"] = "hybrid"

class Preferences(BaseModel):
    interests: list[Category] = Field(default_factory=list, max_length=10)
    blocked_tags: list[str] = Field(default_factory=list, max_length=50)

class UserCreate(BaseModel):
    id: str = Field(min_length=1, max_length=100)

