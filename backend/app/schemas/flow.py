from pydantic import BaseModel, Field, model_validator
from typing import Optional, Dict, Any
from datetime import datetime

class NetworkFlowBase(BaseModel):
    flow_id: str = Field(..., max_length=64)
    src_ip: str = Field(..., max_length=45)
    dst_ip: str = Field(..., max_length=45)
    src_port: int = Field(..., ge=0, le=65535)
    dst_port: int = Field(..., ge=0, le=65535)
    protocol: str = Field("TCP", max_length=10)
    duration: float = 0.0
    bytes_in: int = 0
    bytes_out: int = 0
    pkts_in: int = 0
    pkts_out: int = 0
    tcp_flags: Optional[str] = Field("SYN-ACK", max_length=32)
    flow_rate_bps: Optional[float] = 0.0
    packet_rate_pps: Optional[float] = 0.0
    entropy: Optional[float] = 0.0
    ja3_hash: Optional[str] = Field(None, max_length=64)
    is_attack: bool = False
    attack_type: Optional[str] = Field("BENIGN", max_length=64)
    extra_metadata: Optional[Dict[str, Any]] = {}

class NetworkFlowCreate(NetworkFlowBase):
    pass

class NetworkFlowResponse(NetworkFlowBase):
    id: str
    timestamp: datetime

    class Config:
        from_attributes = True


class SocketSummary(BaseModel):
    """Account-level counts only. Never accept peer identifiers or free text."""
    model_config = {"extra": "forbid", "strict": True, "allow_inf_nan": False}
    sockets_seen: int = Field(ge=1, le=6100)
    new_sockets: int = Field(ge=0, le=6000)
    unique_peers: int = Field(ge=1, le=6100)
    mean_observed_seconds: float = Field(ge=0, le=60)
    peak_segments_per_second: float = Field(ge=0, le=2**32)
    segment_rate_stddev: float = Field(ge=0, le=2**32)
    samples: int = Field(ge=2, le=61)
    truncated: bool

    @model_validator(mode="after")
    def check_counts(self):
        if self.unique_peers > self.sockets_seen or self.new_sockets > self.sockets_seen:
            raise ValueError("Inconsistent socket counts")
        return self


class LaptopWindow(BaseModel):
    """Only window totals can cross the laptop intake boundary."""
    model_config = {"extra": "forbid", "strict": True}
    window_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    duration: float = Field(ge=30, le=60)
    bytes_in: int = Field(ge=0, le=2**53 - 1)
    bytes_out: int = Field(ge=0, le=2**53 - 1)
    pkts_in: int = Field(ge=0, le=2**31 - 1)
    pkts_out: int = Field(ge=0, le=2**31 - 1)

    summary: Optional[SocketSummary] = None

    def as_flow(self):
        metadata = {"source": "laptop_totals"}
        if self.summary is not None:
            metadata["summary"] = self.summary.model_dump()
        return NetworkFlowCreate(
            flow_id="laptop-" + self.window_id, src_ip="0.0.0.0", dst_ip="0.0.0.0",
            src_port=0, dst_port=0, tcp_flags=None, extra_metadata=metadata,
            **self.model_dump(exclude={"window_id", "summary"}),
        )
