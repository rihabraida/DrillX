"""Terminal replay demonstration; no actual machine connection."""
import argparse
from dataclasses import asdict
import asyncio
import json
from pathlib import Path
from drillx.bootstrap import build_monitoring_application, load_parameters
from drillx.infrastructure.ingestion.excel import ExcelDataSource
from drillx.application.streaming import ProcessStream

async def run(args):
    config = Path(args.config)
    machine = args.machine or json.loads((config/'machine.json').read_text())['machine_id']
    source = ExcelDataSource(args.workbook,load_parameters(config/'parameters.json'),machine_id=machine,
        source_timezone=args.timezone,borehole=args.borehole,delay=args.delay)
    runner = ProcessStream(source,build_monitoring_application(config))
    async for result in runner.run(args.limit):
        from drillx.presentation.serialization import serialize
        print(json.dumps(serialize(result),ensure_ascii=False),flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook'); parser.add_argument('--config',default='config')
    parser.add_argument('--machine'); parser.add_argument('--borehole')
    parser.add_argument('--timezone',required=True,help='Timezone of naive workbook timestamps')
    parser.add_argument('--delay',type=float,default=1.0); parser.add_argument('--limit',type=int)
    asyncio.run(run(parser.parse_args()))

if __name__ == '__main__':
    main()
