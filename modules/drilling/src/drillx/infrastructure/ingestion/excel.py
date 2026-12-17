"""Replay an Excel workbook using only registered production columns."""
import asyncio
from datetime import datetime, timezone
from math import isfinite
from uuid import uuid5, NAMESPACE_URL
from zoneinfo import ZoneInfo
from openpyxl import load_workbook
from drillx.domain.measurement import DrillingMeasurement

METADATA = ('Sondage', 'De (m)', 'À (m)', 'Horodatage')

class ExcelDataSource:
    def __init__(self, path, registry, *, machine_id, source_timezone,
                 borehole=None, delay=1.0, sheet='Mesures (simulées)', on_error=None):
        if not isfinite(delay) or delay < 0:
            raise ValueError('Delay must be finite and nonnegative')
        self.path, self.registry = path, registry
        self.machine_id, self.borehole = machine_id, borehole
        self.zone, self.delay = ZoneInfo(source_timezone), delay
        self.sheet, self.on_error = sheet, on_error

    def read(self):
        workbook = load_workbook(self.path, read_only=True, data_only=True)
        try:
            rows = iter(workbook[self.sheet].values)
            headers = next(rows)
            if any(headers.count(h) != 1 for h in METADATA):
                raise ValueError('Missing or duplicate metadata headers')
            meta = {h: headers.index(h) for h in METADATA}
            columns = {}
            for definition in self.registry.definitions():
                matches = [i for i,h in enumerate(headers) if h in (definition.id,*definition.aliases)]
                if len(matches)>1 or (definition.required and not matches):
                    raise ValueError(f'Missing or ambiguous column: {definition.id}')
                if matches:
                    columns[definition.id] = matches[0]
            seen, previous = set(), {}
            selected = False
            for number,row in enumerate(rows,2):
                if not any(v is not None for v in row):
                    continue
                borehole = row[meta['Sondage']]
                if self.borehole is not None and borehole != self.borehole:
                    continue
                selected = True
                try:
                    if not isinstance(borehole,str) or not borehole.strip():
                        raise ValueError('Invalid borehole')
                    start,end = (row[meta[h]] for h in METADATA[1:3])
                    if any(isinstance(v,bool) or not isinstance(v,(int,float)) for v in (start,end)):
                        raise ValueError('Invalid depth')
                    stamp = row[meta['Horodatage']]
                    if not isinstance(stamp,datetime):
                        raise ValueError('Invalid timestamp')
                    if stamp.tzinfo is None:
                        stamp = stamp.replace(tzinfo=self.zone)
                    stamp = stamp.astimezone(timezone.utc)
                    key = (borehole,float(start),float(end))
                    if key in seen:
                        raise ValueError('Duplicate depth interval')
                    if borehole in previous and (start < previous[borehole][0] or stamp <= previous[borehole][1]):
                        raise ValueError('Out-of-order depth or timestamp')
                    values = {k:row[i] for k,i in columns.items()}
                    missing = self.registry.missing(values)
                    if missing:
                        raise ValueError(f'Missing parameters: {missing}')
                    identifier = str(uuid5(NAMESPACE_URL,repr((self.machine_id,key,stamp.isoformat()))))
                    measurement = DrillingMeasurement(identifier,self.machine_id,borehole,start,end,stamp,values)
                except (ValueError,TypeError,OverflowError) as exc:
                    if self.on_error is None:
                        raise ValueError(f'Excel row {number}: {exc}') from exc
                    self.on_error(number,str(exc))
                    continue
                seen.add(key)
                previous[borehole] = (end,stamp)
                yield measurement
            if self.borehole is not None and not selected:
                raise ValueError(f'Unknown borehole: {self.borehole}')
        finally:
            workbook.close()

    async def stream(self):
        # Small historical workbook: load off the event loop, then replay in order.
        records = await asyncio.to_thread(lambda: list(self.read()))
        for index,measurement in enumerate(records):
            if index:
                await asyncio.sleep(self.delay)
            yield measurement
