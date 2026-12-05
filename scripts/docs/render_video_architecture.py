"""Render the target video architecture from editable Mermaid sources."""
import argparse
import subprocess
from pathlib import Path


def main() -> None:
    """Render committed SVGs and optional private PNGs for visual inspection."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview-dir', type=Path)
    parser.add_argument('--diagram', action='append', help='Render only these diagram stems')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[2]
    diagrams = repo / 'docs/architecture/diagrams/video-enrichment'
    if args.preview_dir:
        args.preview_dir.mkdir(parents=True, exist_ok=True)
    for source in sorted(diagrams.glob('*.mmd')):
        if args.diagram and source.stem not in args.diagram:
            continue
        command = ['mmdc', '-i', str(source), '-t', 'neutral', '-b', 'white', '-w', '1800']
        subprocess.run(command + ['-o', str(source.with_suffix('.svg'))], check=True)
        if args.preview_dir:
            subprocess.run(command + ['-o', str(args.preview_dir / (source.stem + '.png'))], check=True)


if __name__ == '__main__':
    main()
