import os

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
TASK_TTL_SECONDS = int(os.getenv("TASK_TTL_SECONDS", "86400"))
MAX_COMMAND_ARGS = int(os.getenv("MAX_COMMAND_ARGS", "32"))
MAX_ARG_LENGTH = int(os.getenv("MAX_ARG_LENGTH", "2048"))
MAX_LOG_LINES = int(os.getenv("MAX_LOG_LINES", "500"))
