from drillx.application.context import ProcessingContext
from drillx.application.events import Event
class ProcessMeasurement:
    def __init__(self, pipeline, repository, publisher, parameters):
        self.pipeline = pipeline
        self.repository = repository
        self.publisher = publisher
        self.parameters = parameters
    def execute(self, measurement):
        def emit(kind):
            return self.publisher.publish(Event(kind, measurement.measurement_id, measurement.machine_id, measurement.borehole_id))
        errors = list(emit("MeasurementReceived"))
        context = ProcessingContext(measurement)
        missing = self.parameters.missing(measurement.parameters)
        unknown = set(measurement.parameters) - {d.id for d in self.parameters.definitions()}
        if missing or unknown:
            context.quality_flags.extend([f"missing:{x}" for x in missing] + [f"unknown:{x}" for x in sorted(unknown)])
            errors.extend(emit("MeasurementRejected"))
            return context, tuple(errors)
        context = self.pipeline.process(context)
        self.repository.save(measurement)
        errors.extend(emit("MeasurementProcessed"))
        return context, tuple(errors)
