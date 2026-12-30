import json
from datetime import UTC, datetime
from typing import Any, TextIO


class EventLogger:
    def log(self, event: str, **fields: Any) -> None:
        raise NotImplementedError

class NullLogger(EventLogger):
    def log(self, event: str, **fields: Any) -> None:
        ...

class JsonlLogger(EventLogger):
    def __init__(self, stream: TextIO):
        self.stream = stream
    
    def log(self, event: str, **fields: Any) -> None:
        record = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "event": event,
            **fields
            }
        self.stream.write(json.dumps(record, default = str) + "\n")
        self.stream.flush()
        
class ListLogger(EventLogger):
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def log(self, event: str, **fields: Any) -> None:
        self.events.append({"event": event, **fields})
