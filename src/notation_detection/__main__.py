"""Run sequential conversions from the command line."""

import argparse
import sys
from pathlib import Path

from .pipeline import NotationPipeline
from .preprocessing import PreprocessConfig


def main():
    parser = argparse.ArgumentParser(description='Konversi gambar not angka ke PPTX Mazmur.')
    parser.add_argument('images', type=Path, nargs='+', help='Gambar partitur')
    parser.add_argument('--jobs-dir', type=Path, default=Path('data/jobs'), help='Folder induk pekerjaan')
    parser.add_argument('--crop-top', type=int, metavar='PX', help='Potong tepi atas semua gambar (piksel)')
    args = parser.parse_args()
    config = PreprocessConfig(crop_top_px=args.crop_top) if args.crop_top is not None else None

    def progress(status):
        if status['stage'] == 'input' and status['state'] == 'running':
            print(f"{status['image']} → {args.jobs_dir / status['id']}", file=sys.stderr)
        print(f"{status['percent']:3}% {status['stage']} · {status['state']}", file=sys.stderr)
        if status['state'] == 'completed' and status['needs_review']:
            print('Periksa kembali not atau lirik yang ditandai.', file=sys.stderr)

    pipeline = NotationPipeline()
    failed = False
    for image in args.images:
        try:
            folder = pipeline.convert(image, config=config, jobs_dir=args.jobs_dir, on_progress=progress)
        except Exception as error:
            failed = True
            print(f'{image}: {type(error).__name__}: {error}', file=sys.stderr)
        else:
            print(folder / 'output/notation.pptx', flush=True)
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
