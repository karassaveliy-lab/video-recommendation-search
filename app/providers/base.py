from dataclasses import dataclass, field
from typing import Protocol

@dataclass
class Result:
    value: object
    usage: dict = field(default_factory=dict)

class ASRProvider(Protocol):
    def transcribe(self, audio: bytes) -> Result: ...

class VisionProvider(Protocol):
    def describe(self, frames: list[bytes]) -> Result: ...

class AggregationProvider(Protocol):
    def aggregate(self, title: str, category: str, visual: str, transcript: str) -> Result: ...

class EmbeddingProvider(Protocol):
    def embed(self, text: str, query: bool = False) -> Result: ...

