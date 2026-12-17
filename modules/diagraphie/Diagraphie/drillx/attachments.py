"""Validated plot image attachments and digitization provenance."""
import math
import struct
import uuid
from pathlib import Path

from .parser import DataError

MAX_IMAGE = 10 * 1024 * 1024
MAX_IMAGES = 8


def image_record(data, filename):
    if not data or len(data) > MAX_IMAGE:
        raise DataError('Choose a plot image smaller than 10 MB.')
    if data.startswith(b'\x89PNG\r\n\x1a\n') and len(data) >= 24 and data[12:16] == b'IHDR':
        width, height = struct.unpack('>II', data[16:24])
        if not 0 < width <= 20000 or not 0 < height <= 20000:
            raise DataError('The image dimensions are unsupported.')
        mime, suffix = 'image/png', '.png'
    elif data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9'):
        mime, suffix = 'image/jpeg', '.jpg'
    elif len(data) >= 16 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        mime, suffix = 'image/webp', '.webp'
    else:
        raise DataError('Choose a valid PNG, JPEG or WebP plot image.')
    identity = uuid.uuid4().hex
    return {'id': identity, 'filename': Path(filename).name[:200], 'content_type': mime,
            'storage_name': 'plot_' + identity + suffix}


def validate_digitization(value, dataset):
    if not isinstance(value, dict) or not isinstance(value.get('tracks'), dict):
        raise DataError('Missing digitization calibration.')
    def finite(number):
        return isinstance(number, (int, float)) and not isinstance(number, bool) and math.isfinite(number)
    depth = value.get('depth', {})
    if not isinstance(depth, dict) or not all(finite(depth.get(key)) for key in ('top_px', 'bottom_px', 'top_m', 'bottom_m')):
        raise DataError('Calibrate the image depth axis.')
    if depth['bottom_px'] <= depth['top_px'] or depth['bottom_m'] <= depth['top_m']:
        raise DataError('Depth must increase down the image.')
    if not any(image['id'] == value.get('image_id') for image in dataset.get('plot_images', [])):
        raise DataError('Attach the original digitized image first.')
    tracks = {}
    for key in ('K_pct', 'U_ppm', 'Th_ppm'):
        track = value['tracks'].get(key)
        if not isinstance(track, dict) or not all(finite(track.get(field)) for field in ('left_px', 'right_px', 'left_value', 'right_value')):
            raise DataError('Calibrate all three K, U and Th axes.')
        if track['right_px'] <= track['left_px'] or track['right_value'] <= track['left_value']:
            raise DataError('Value axes must increase from left to right.')
        points = track.get('points')
        if not isinstance(points, list) or not 2 <= len(points) <= 5000:
            raise DataError('Pick at least two trace points for each curve.')
        if any(not isinstance(point, list) or len(point) != 2 or not all(finite(v) for v in point) for point in points):
            raise DataError('Invalid digitized trace points.')
        if any(not track['left_px'] <= x <= track['right_px'] or not depth['top_px'] <= y <= depth['bottom_px'] for x, y in points):
            raise DataError('Trace points must lie within the calibrated axes.')
        tracks[key] = {field: track[field] for field in ('left_px', 'right_px', 'left_value', 'right_value', 'points')}
    for dimension in ('image_width', 'image_height'):
        if not finite(depth.get(dimension)) or not 1 <= depth[dimension] <= 20000:
            raise DataError('Missing digitization image dimensions.')
    if not 0 <= depth['top_px'] < depth['bottom_px'] <= depth['image_height']:
        raise DataError('Depth calibration lies outside the image.')
    for track in tracks.values():
        if not 0 <= track['left_px'] < track['right_px'] <= depth['image_width']:
            raise DataError('Track calibration lies outside the image.')
    return {'image_id': value['image_id'], 'depth': {key: depth[key] for key in ('top_px', 'bottom_px', 'top_m', 'bottom_m', 'image_width', 'image_height')},
            'tracks': tracks, 'method': 'Reviewed image trace; linear interpolation between picked points; no extrapolation'}
