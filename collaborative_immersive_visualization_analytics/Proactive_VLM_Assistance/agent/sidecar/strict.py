"""What every form the sidecar reads or asks the model for is built on: an object that forbids properties it doesn't
list."""

from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")
