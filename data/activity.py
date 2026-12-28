"""Local recording schema. Activity is context, never a threat verdict."""
from typing import Literal

from pydantic import Field, model_validator

from backend.app.schemas.flow import LaptopWindow, SocketSummary


class ActivityWindow(LaptopWindow):
    activity: Literal["browsing", "streaming", "upload", "download", "video_call",
                      "backup", "idle", "lab", "mixed"]
    session_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    summary: SocketSummary

    @model_validator(mode="after")
    def check_observation(self):
        if self.summary.mean_observed_seconds > self.duration + 0.001:
            raise ValueError("Observation exceeds duration")
        return self
