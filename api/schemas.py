from datetime import datetime
from typing import Literal

from pydantic import BaseModel,Field

class LogEntry(BaseModel):
    timestamp:datetime
    service:str=Field(min_length=1,max_length=100)
    level:Literal["DEBUG", "INFO", "WARN", "ERROR", "CRITICAL"]
    message:str=Field(min_length=1, max_length=5000)

class LogBatch(BaseModel):
    logs:list[LogEntry]=Field(min_length=1,max_length=1000)
