from typing import Protocol
from drillx.application.context import ProcessingContext
class Processor(Protocol):
    requires: frozenset[str]
    provides: frozenset[str]
    def process(self, context: ProcessingContext) -> ProcessingContext: ...

class ProcessingPipeline:
    def __init__(self, processors):
        self.processors = tuple(processors)
        available = {"measurement"}
        for processor in self.processors:
            if not processor.requires <= available:
                raise ValueError(f"Missing capabilities: {processor.requires - available}")
            if processor.provides & available:
                raise ValueError("Duplicate capability provider")
            available.update(processor.provides)

    def process(self, context):
        for processor in self.processors:
            if not processor.requires <= context.capabilities:
                raise ValueError("Missing runtime capabilities")
            context = processor.process(context)
            context.capabilities.update(processor.provides)
        return context
