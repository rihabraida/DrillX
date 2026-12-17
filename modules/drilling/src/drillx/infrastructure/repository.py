class InMemoryRepository:
    def __init__(self):
        self._records = {}
    def save(self, measurement):
        key = (measurement.machine_id, measurement.borehole_id, measurement.measurement_id)
        if key in self._records and self._records[key] != measurement:
            raise ValueError("Conflicting measurement ID")
        self._records[key] = measurement
    def get_recent(self, machine_id, borehole_id, limit):
        if limit < 0:
            raise ValueError("Negative limit")
        records = sorted((m for k,m in self._records.items() if k[:2] == (machine_id,borehole_id)), key=lambda m: (m.timestamp,m.measurement_id))
        return tuple(records[-limit:]) if limit else ()
