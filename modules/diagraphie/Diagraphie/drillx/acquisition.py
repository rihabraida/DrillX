"""Import measurement workbooks without changing the existing acquisition model."""
import csv
import io
import math
import posixpath
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from .parser import DataError, parse_csv
from .laboratory import _xlsx_sheets, normalize_name

ALIASES = {
    'depth_m': ('depth_m', 'depth', 'depth (m)', 'profondeur', 'profondeur (m)', 'profondeur_m', 'profondeur mesurée (m)'),
    'K_pct': ('K', 'K_pct', 'K (%)', 'potassium', 'potassium (%)'),
    'U_ppm': ('U', 'U_ppm', 'U (ppm)', 'uranium', 'uranium (ppm)'),
    'Th_ppm': ('Th', 'Th_ppm', 'Th (ppm)', 'thorium', 'thorium (ppm)'),
    'GR_API': ('GR_API', 'GR (API)', 'gamma ray (API)'),
    'sample': ('sample', 'sample_id', 'échantillon', 'mesure'),
}
NAMES = {normalize_name(alias): key for key, values in ALIASES.items() for alias in values}


def percentage_rows(data, sheet_name, column):
    """Excel stores a cell displayed as 1% as 0.01; K is imported in percent points."""
    ns = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if 'xl/styles.xml' not in archive.namelist():
            return set()
        styles = ET.fromstring(archive.read('xl/styles.xml'))
        formats = {int(node.get('numFmtId')): node.get('formatCode', '') for node in styles.findall('s:numFmts/s:numFmt', ns)}
        percentage = {index for index, node in enumerate(styles.findall('s:cellXfs/s:xf', ns))
                      if int(node.get('numFmtId', '0')) in (9, 10) or '%' in re.sub(r'"[^"]*"|\\.', '', formats.get(int(node.get('numFmtId', '0')), ''))}
        if not percentage:
            return set()
        workbook = ET.fromstring(archive.read('xl/workbook.xml'))
        relationships = {node.get('Id'): node.get('Target') for node in ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))}
        sheet = next(node for node in workbook.findall('s:sheets/s:sheet', ns) if node.get('name') == sheet_name)
        relative = relationships[sheet.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')]
        path = relative.lstrip('/') if relative.startswith('/') else posixpath.normpath('xl/'+relative)
        result = set()
        for cell in ET.fromstring(archive.read(path)).findall('s:sheetData/s:row/s:c', ns):
            match = re.fullmatch(r'([A-Z]+)(\d+)', cell.get('r', ''))
            if not match or int(cell.get('s', '0')) not in percentage or cell.get('t') in ('s', 'inlineStr'):
                continue
            index = 0
            for letter in match[1]:
                index = index*26+ord(letter)-64
            if index-1 == column:
                result.add(int(match[2]))
        return result


def parse_workbook(data, filename):
    candidates = []
    for sheet, rows in _xlsx_sheets(data):
        for index, cells in enumerate(rows[:30]):
            columns = {}
            for position, value in enumerate(cells):
                key = NAMES.get(normalize_name(value))
                if key:
                    if key in columns:
                        raise DataError(f'Worksheet {sheet}: duplicate {key} column.')
                    columns[key] = position
            if {'depth_m', 'K_pct', 'U_ppm', 'Th_ppm'} <= columns.keys():
                candidates.append((sheet, rows, index, columns))
                break
    if len(candidates) != 1:
        raise DataError('Keep one measurement worksheet with Depth / Profondeur (m), K (%), U (ppm) and Th (ppm) columns.'
                        if not candidates else 'Several measurement worksheets were found. Keep the acquisition to import in one worksheet.')
    sheet, rows, header, columns = candidates[0]
    try:
        percentage = percentage_rows(data, sheet, columns['K_pct'])
    except (KeyError, ValueError, StopIteration, ET.ParseError) as error:
        raise DataError('The workbook number formats could not be read. Save a new .xlsx copy.') from error
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(columns)
    count = 0
    for offset, cells in enumerate(rows[header + 1:], header + 2):
        if not any(str(value).strip() for value in cells):
            continue
        values = []
        for key, position in columns.items():
            value = cells[position] if position < len(cells) else ''
            if str(value).strip():
                try:
                    value = float(str(value).strip().replace(',', '.'))
                except ValueError as error:
                    raise DataError(f'Worksheet {sheet}, row {offset}: {key} must be numeric (save formulas with calculated values).') from error
                if not math.isfinite(value):
                    raise DataError(f'Worksheet {sheet}, row {offset}: {key} must be finite.')
                if key == 'K_pct' and offset in percentage:
                    value *= 100
                if key == 'sample':
                    if not value.is_integer():
                        raise DataError(f'Worksheet {sheet}, row {offset}: sample must be an integer.')
                    value = int(value)
            values.append(value)
        writer.writerow(values)
        count += 1
    if not count:
        raise DataError('The measurement worksheet contains no readings.')
    dataset = parse_csv(output.getvalue().encode(), filename)
    dataset['metadata'].update(format='XLSX', worksheet=sheet,
                               imported_columns={key: str(rows[header][position]) for key, position in columns.items()})
    dataset['metadata']['warnings'] = [
        'Imported Excel units: depth in metres, K in %, U and Th in ppm. Confirm these match the source workbook.',
        'Hole ID is inferred from the filename; confirm before export.',
    ]
    return dataset
