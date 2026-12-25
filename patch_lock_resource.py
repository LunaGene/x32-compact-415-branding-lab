"""Replace only the stock X32 lock fallback bitmap in a plaintext .rsrc.z.

This does not edit a DCP firmware package. The input image must already be
311x222 indexed against the stock CustomLock palette.
"""

import argparse
import gzip
import pathlib
import struct
import zlib

from PIL import Image


RESOURCE_ID = 107
VARIANT = 0
WIDTH, HEIGHT = 311, 222
RESOURCE_COUNT = 1461
GZIP_HEADER = bytes.fromhex('1f8b0800000000000003')


def inflate_bundle(blob):
    if len(blob) < 24:
        raise ValueError('Resource bundle is too small')
    version, count, compressed_size, raw_size = struct.unpack_from('<4I', blob)
    if version != 1 or count != RESOURCE_COUNT:
        raise ValueError(f'Unexpected resource header: {version}, {count}')
    if compressed_size != len(blob) - 6:
        raise ValueError('Compressed size field does not match gzip member length')
    # The custom 16-byte header stands in for a conventional 10-byte gzip header.
    raw = gzip.decompress(GZIP_HEADER + blob[16:])
    if len(raw) != raw_size:
        raise ValueError('Uncompressed size mismatch')
    return raw


def bitmap_pixel_offset(raw):
    table_offset = RESOURCE_ID * 8
    resource_type, data_offset = struct.unpack_from('<II', raw, table_offset)
    if resource_type != 0x02000003:
        raise ValueError(f'Unexpected resource type {resource_type:#x}')
    base = RESOURCE_COUNT * 8 + data_offset
    subcount = struct.unpack_from('<I', raw, base)[0]
    if subcount != 3:
        raise ValueError(f'Unexpected subimage count {subcount}')
    relative_offset = struct.unpack_from('<I', raw, base + 4 + 4 * VARIANT)[0]
    image_offset = base + relative_offset
    width, height = struct.unpack_from('<II', raw, image_offset)
    if (width, height) != (WIDTH, HEIGHT):
        raise ValueError(f'Unexpected bitmap dimensions {width}x{height}')
    pixels_offset = image_offset + 8
    pixels_end = pixels_offset + width * height
    if pixels_end > len(raw):
        raise ValueError('Bitmap exceeds uncompressed bundle')
    return pixels_offset, pixels_end


def read_indexed_image(path, palette_reference):
    with Image.open(path) as im, Image.open(palette_reference) as ref:
        if im.mode != 'P' or im.size != (WIDTH, HEIGHT):
            raise ValueError('Replacement must be a 311x222 indexed image')
        if im.getpalette() != ref.getpalette():
            raise ValueError('Replacement palette differs from CustomLock palette')
        if max(im.tobytes()) > 63:
            raise ValueError('Internal lock fallback must use palette indices 0..63')
        return im.tobytes()


def exact_size_gzip_payload(raw, target_stream_size):
    # SYNC_FLUSH leaves a valid, byte-aligned, nonfinal DEFLATE stream.
    # Empty stored blocks fill the original stream slot without changing output.
    choices = []
    for level in (8, 9, 7, 6):
        for mem_level in (8, 7, 6, 5, 4, 3, 2, 1, 9):
            compressor = zlib.compressobj(level, wbits=-15, memLevel=mem_level)
            stream = compressor.compress(raw) + compressor.flush(zlib.Z_SYNC_FLUSH)
            remainder = target_stream_size - len(stream) - 5
            if remainder >= 0 and remainder % 5 == 0:
                choices.append((remainder, level, mem_level, stream))
        if choices:
            break
    if not choices:
        raise ValueError('No exact-size DEFLATE encoding found')
    remainder, level, mem_level, stream = min(choices)
    stream += b'\x00\x00\x00\xff\xff' * (remainder // 5)
    stream += b'\x01\x00\x00\xff\xff'
    if len(stream) != target_stream_size:
        raise AssertionError('Stream size mismatch')
    trailer = struct.pack('<II', zlib.crc32(raw), len(raw) & 0xffffffff)
    return stream + trailer, (level, mem_level, remainder // 5)


def patch_bundle(original_path, image_path, palette_path, output_path):
    original = original_path.read_bytes()
    raw = bytearray(inflate_bundle(original))
    before = bytes(raw)
    start, end = bitmap_pixel_offset(raw)
    pixels = read_indexed_image(image_path, palette_path)
    raw[start:end] = pixels
    changed = sum(a != b for a, b in zip(before, raw))
    if before[:start] != raw[:start] or before[end:] != raw[end:]:
        raise AssertionError('Bytes outside lock bitmap were changed')
    target_stream_size = len(original) - 16 - 8
    payload, encoding = exact_size_gzip_payload(raw, target_stream_size)
    patched = original[:16] + payload
    if len(patched) != len(original):
        raise AssertionError('Bundle size mismatch')
    if inflate_bundle(patched) != raw:
        raise AssertionError('Round-trip decompression mismatch')
    output_path.write_bytes(patched)
    print(f'pixel offset in raw bundle: {start:#x}..{end:#x}')
    print(f'pixel bytes changed: {changed:,} / {end-start:,}')
    print(f'bundle bytes: {len(patched):,}; DEFLATE level/mem/empty blocks: {encoding}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('original_bundle', type=pathlib.Path)
    parser.add_argument('indexed_image', type=pathlib.Path)
    parser.add_argument('palette_reference', type=pathlib.Path)
    parser.add_argument('output_bundle', type=pathlib.Path)
    args = parser.parse_args()
    patch_bundle(args.original_bundle, args.indexed_image, args.palette_reference, args.output_bundle)
