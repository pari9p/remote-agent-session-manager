from typing import Literal
from pydantic import BaseModel, Field, field_validator
from app.config import MAX_ARG_LENGTH, MAX_COMMAND_ARGS

TaskStatus = Literal["queued", "running", "completed", "failed", "cancelled", "interrupted"]

class CreateTaskRequest(BaseModel):
    command: list[str] = Field(min_length=1, max_length=MAX_COMMAND_ARGS)
    working_directory: str = Field(default="/workspace", min_length=1, max_length=512)

    @field_validator("command")
    @classmethod
    def validate_command(cls, command: list[str]) -> list[str]:
        if any(not part or len(part) > MAX_ARG_LENGTH or "\x00" in part for part in command):
            raise ValueError("Each command argument must be non-empty, bounded, and contain no NUL bytes")
        return command

class TaskResponse(BaseModel):
    id: str
    command: list[str]
    working_directory: str
    status: TaskStatus
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    exit_code: int | None = None
    logs: list[str] = Field(default_factory=list)
