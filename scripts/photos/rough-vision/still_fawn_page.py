"""Render exact retained witnesses, including on the K3s Daft worker."""
import base64
import hashlib
import io
import json
import os
import sys


def draw_page(items: list[dict]) -> bytes:
    """Check original bytes and draw the existing unscaled contact page."""
    from PIL import Image, ImageDraw

    if not 1 <= len(items) <= 4:
        raise ValueError('page_size')
    tiles = []
    for item in items:
        raw = base64.b64decode(item['jpeg'], validate=True)
        sample = item['sample']
        if hashlib.sha256(raw).hexdigest() != sample['sha256']:
            raise ValueError('retained_frame_changed')
        with Image.open(io.BytesIO(raw)) as source:
            if list(source.size) != sample['geometry']['output']:
                raise ValueError('retained_frame_geometry')
            image = source.convert('RGB')
        draw = ImageDraw.Draw(image)
        for row in item['observations']:
            draw.rectangle(row['box'], outline='yellow', width=2)
            draw.text((row['box'][0], max(0, row['box'][1]-12)), row['track'],
                      fill='yellow', stroke_width=1, stroke_fill='black')
        tile = Image.new('RGB', (image.width, image.height+35), 'white')
        tile.paste(image, (0,35))
        ImageDraw.Draw(tile).text((8,8), f'F{item["frame_index"]} | {sample["time"]:.3f}s', fill='black')
        tiles.append(tile)
    width, height = max(t.width for t in tiles), max(t.height for t in tiles)
    page = Image.new('RGB', (width*2, height*2), '#dddddd')
    for i, tile in enumerate(tiles):
        page.paste(tile, ((i%2)*width, (i//2)*height))
    stream = io.BytesIO()
    page.save(stream, format='PNG')
    return stream.getvalue()


def main() -> None:
    """Run one page through Daft on the pinned Still-Fawn pod."""
    import daft

    if os.environ.get('WORKER_NODE') != 'k3s-vm-still-fawn':
        raise ValueError('wrong_worker_node')
    raw = sys.stdin.buffer.read(8 * 1024 * 1024 + 1)
    if not raw or len(raw) > 8 * 1024 * 1024:
        raise ValueError('page_request_size')

    @daft.func(return_dtype=daft.DataType.string(), max_retries=1)
    def page(packet: str) -> str:
        return base64.b64encode(draw_page(json.loads(packet))).decode()

    frame = daft.from_pylist([{'packet':raw.decode()}])
    result = frame.select(page(frame['packet']).alias('png')).to_arrow().to_pylist()[0]
    print(json.dumps({**result, 'physical_host':'Still-Fawn', 'engine':'Daft',
                      'input_sha256':hashlib.sha256(raw).hexdigest()}))


if __name__ == '__main__':
    main()
