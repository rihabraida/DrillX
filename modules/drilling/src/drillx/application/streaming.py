"""Source-independent streaming use case."""
from dataclasses import dataclass
from datetime import datetime, timezone
from drillx.application.ports.data_source import DataSource
from drillx.application.use_cases import ProcessMeasurement

@dataclass(frozen=True)
class StreamResult:
    context: object
    received_at: datetime
    subscriber_errors: tuple

class ProcessStream:
    def __init__(self, source: DataSource, processor: ProcessMeasurement):
        self.source, self.processor = source, processor

    async def run(self, limit=None):
        if limit is not None and limit < 0:
            raise ValueError('Negative limit')
        if limit == 0:
            return
        stream = self.source.stream()
        count = 0
        try:
            async for measurement in stream:
                received = datetime.now(timezone.utc)
                context, errors = self.processor.execute(measurement)
                yield StreamResult(context, received, errors)
                count += 1
                if limit is not None and count >= limit:
                    break
        finally:
            close = getattr(stream,'aclose',None)
            if close is not None:
                await close()
