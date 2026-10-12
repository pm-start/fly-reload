"""Convert existing PNG art to uncompressed GBA 4bpp OBJ assets.

Format conversion only: no drawing, interpolation, dithering, or independent
per-frame bbox centering. Fixed cells preserve the rider's animation anchor.
"""
from __future__ import annotations
import argparse
import json
import shutil
from collections import Counter
from pathlib import Path
from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_MALE = PROJECT / 'src' / 'assets' / 'bw-male-original.png'
DEFAULT_FEMALE = PROJECT / 'src' / 'assets' / 'bw-female-original.png'
DIRECTIONS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']


def gba_color(rgb):
    values = [(int(c) * 31 + 127) // 255 for c in rgb]
    return values[0] | values[1] << 5 | values[2] << 10


def rgb_color(color):
    return tuple((((color >> shift) & 31) * 255 + 15) // 31 for shift in (0, 5, 10))


def source_frames(image, y_origin):
    """All poses use the same 224px square, horizontal center, and row pitch."""
    frames = []
    for direction in range(8):
        poses = []
        x0 = round(direction * image.width / 8)
        x1 = round((direction + 1) * image.width / 8)
        for pose in range(3):
            y0 = y_origin + pose * 222
            crop = image.crop((x0, y0, x1, y0 + 222))
            cell = Image.new('RGBA', (224, 224), (0, 0, 0, 0))
            cell.paste(crop, ((224 - crop.width) // 2, 1))
            small = cell.resize((46, 46), Image.Resampling.NEAREST)
            frame = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
            frame.paste(small, (9, 9))
            poses.append(frame)
        frames.append(poses)
    return frames


def make_palette(frames):
    pixels = [pixel[:3] for gender in frames for direction in gender
              for frame in direction for pixel in frame.get_flattened_data()
              if pixel[3] >= 128]
    # A sprite's small bright/saturated clothing areas must survive the 15-color
    # limit instead of losing every palette slot to the much larger dark wings.
    # This weights the source colors during quantization; it never adds pixels.
    weighted = []
    for pixel in pixels:
        high, low = max(pixel), min(pixel)
        weight = 1 + (7 if high >= 180 else 0) + (11 if high >= 90 and high - low >= 55 else 0)
        weighted.extend([pixel] * weight)
    samples = Image.new('RGB', (len(weighted), 1))
    samples.putdata(weighted)
    quantized = samples.quantize(colors=15, method=Image.Quantize.MEDIANCUT,
                                dither=Image.Dither.NONE)
    colors = quantized.getpalette()
    palette = []
    for index, _ in sorted(Counter(quantized.get_flattened_data()).items(),
                           key=lambda pair: -pair[1]):
        color = gba_color(colors[index * 3:index * 3 + 3])
        if color not in palette:
            palette.append(color)
    # Rounding to hardware 5-bit channels may merge a quantization pair.
    for color, _ in Counter(map(gba_color, pixels)).most_common():
        if len(palette) == 15:
            break
        if color not in palette:
            palette.append(color)
    assert len(palette) == len(set(palette)) == 15
    return [0] + palette


def index_frame(frame, palette):
    rgb = [rgb_color(color) for color in palette]
    result = Image.new('P', (64, 64), 0)
    result.putpalette([component for color in rgb for component in color] + [0] * (768 - 48))
    result.info['transparency'] = 0
    cache = {}
    indices = []
    for pixel in frame.get_flattened_data():
        if pixel[3] < 128:
            indices.append(0)
        else:
            key = pixel[:3]
            if key not in cache:
                cache[key] = min(range(1, 16), key=lambda index:
                    sum((key[channel] - rgb[index][channel]) ** 2 for channel in range(3)))
            indices.append(cache[key])
    result.putdata(indices)
    return result


def pack_tiles(image):
    """GBA OBJ 1D ordering: row-major 8x8 tiles, left pixel in low nibble."""
    pixels = list(image.get_flattened_data())
    data = bytearray()
    for tile_y in range(8):
        for tile_x in range(8):
            for y in range(8):
                offset = (tile_y * 8 + y) * 64 + tile_x * 8
                for x in range(0, 8, 2):
                    data.append(pixels[offset + x] | pixels[offset + x + 1] << 4)
    assert len(data) == 2048
    return data


def unpack_tiles(data):
    pixels = [0] * 4096
    offset = 0
    for tile_y in range(8):
        for tile_x in range(8):
            for y in range(8):
                for x in range(0, 8, 2):
                    value = data[offset]
                    offset += 1
                    position = (tile_y * 8 + y) * 64 + tile_x * 8 + x
                    pixels[position:position + 2] = [value & 15, value >> 4]
    return pixels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--male', type=Path, default=DEFAULT_MALE)
    parser.add_argument('--female', type=Path, default=DEFAULT_FEMALE)
    parser.add_argument('--preview-dir', type=Path,
        default=Path(r'C:\Users\liru55\Documents\agents\fly-reloaded\screenshots\art'))
    parser.add_argument('--previews-only', action='store_true',
                        help='Refresh palette PNG previews without rewriting compiled asset include.')
    args = parser.parse_args()
    assets = PROJECT / 'src' / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    images = []
    for name, source in [('male', args.male), ('female', args.female)]:
        preserved = assets / f'bw-{name}-original.png'
        if source.resolve() != preserved.resolve():
            shutil.copyfile(source, preserved)
        images.append(Image.open(preserved).convert('RGBA'))
    assert all(image.size == (1774, 887) for image in images), 'Fixed cells require original image sizes.'
    frames = [source_frames(images[0], 42), source_frames(images[1], 42)]
    palette = make_palette(frames)
    indexed = [[[index_frame(frame, palette) for frame in direction]
                for direction in gender] for gender in frames]
    args.preview_dir.mkdir(parents=True, exist_ok=True)
    report = {'directions': DIRECTIONS, 'unique_frames': 3,
              'animation_phases': [0, 1, 2, 1], 'alpha_cutoff': 128,
              'source_size': [1774, 887], 'source_cell_size': [224, 224],
              'source_row_pitch': 222, 'source_crop_height': 222,
              'source_y_origin': [42, 42],
              'downsample_size': [46, 46], 'opaque_palette_count': 15,
              'transparent_index': 0, 'shared_gender_palette': True,
              'palette_bgr555': palette, 'native_preview_mode': 'P',
              'tile_bytes': 2 * 8 * 3 * 2048, 'palette_bytes': 64,
              'frames': []}
    lines = ['/* Generated by verification/convert_flight_art.py; do not draw/edit here. */',
             '/* gender male/female; N NE E SE S SW W NW; poses up/mid/down. */',
             'static const unsigned short sFlightPalette[2][16] = {']
    palette_row = '    {' + ','.join(f'0x{color:04X}' for color in palette) + '},'
    lines += [palette_row, palette_row, '};',
              'static const unsigned char sFlightTiles[2][8][6144] = {']
    for gender, directions in enumerate(indexed):
        lines.append('  {')
        preview = Image.new('P', (512, 256), 0)
        preview.putpalette(directions[0][0].getpalette())
        preview.info['transparency'] = 0
        for direction, poses in enumerate(directions):
            data = bytearray()
            for pose, frame in enumerate(poses):
                packed = pack_tiles(frame)
                assert unpack_tiles(packed) == list(frame.get_flattened_data()), 'Tile packing mismatch'
                data += packed
                bounds = frame.convert('RGBA').getchannel('A').getbbox()
                assert bounds and bounds[2] - bounds[0] <= 46 and bounds[3] - bounds[1] <= 38
                report['frames'].append({'gender': gender, 'direction': DIRECTIONS[direction],
                    'pose': pose, 'bounds': bounds,
                    'opaque_pixels': sum(value != 0 for value in frame.get_flattened_data())})
            lines.append(f'    {{ /* {DIRECTIONS[direction]}: 6144 bytes */')
            for offset in range(0, len(data), 32):
                lines.append('      ' + ','.join(f'0x{value:02X}' for value in data[offset:offset + 32]) + ',')
            lines.append('    },')
            for phase, pose in enumerate([0, 1, 2, 1]):
                preview.paste(poses[pose], (direction * 64, phase * 64))
        lines.append('  },')
        name = ['male', 'female'][gender]
        preview.save(args.preview_dir / f'bw-{name}-indexed-native.png')
        preview.resize((2048, 1024), Image.Resampling.NEAREST).save(args.preview_dir / f'bw-{name}-indexed-4x.png')
    lines.append('};')
    destination = PROJECT / 'src' / 'flight_sprite_data.inc'
    if not args.previews_only:
        destination.write_text('\n'.join(lines) + '\n', encoding='ascii')
    (args.preview_dir / 'asset-conversion-report.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key:value for key,value in report.items() if key != 'frames'}))
    print(destination)


if __name__ == '__main__':
    main()
