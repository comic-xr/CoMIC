#!/usr/bin/env python3
"""Extract the course resources and reproduce the saved-data analysis."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ARCHIVE_SHA256 = {
    "code.zip": "0e4d102f267eb01ddde00f7988985be10e46443fb749e38aa0d056cad69eebf6",
    "data.zip": "747bdb998e0d9af9a2ae1508f141e9b0c9beb364b671b7156bc38603d2f08174",
    "figures.zip": "18d0f67547f8bcede3675710ce106a2c54b315c13cdf50f56e3f3e1b14944ce2"
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify report numbers against saved records')
    parser.add_argument('--figures', action='store_true', help='Regenerate all 11 report figures')
    parser.add_argument('--extract', type=Path, help='Extract the complete working project to this directory')
    args = parser.parse_args()
    if not (args.check or args.figures or args.extract):
        parser.error('Choose --check, --figures or --extract DIRECTORY')
    source = Path(__file__).resolve().parent
    for name, expected in ARCHIVE_SHA256.items():
        digest = hashlib.sha256((source / name).read_bytes()).hexdigest()
        if digest != expected:
            raise ValueError('Archive checksum mismatch: ' + name)
    identity = hashlib.sha256(json.dumps(ARCHIVE_SHA256, sort_keys=True).encode()).hexdigest()[:16]
    work = (args.extract or Path(tempfile.gettempdir()) / ('cs692_' + identity)).resolve()
    if work == source or source in work.parents:
        parser.error('Choose an extraction directory outside the repository submission directory')
    work.mkdir(parents=True, exist_ok=True)
    for name in ARCHIVE_SHA256:
        with zipfile.ZipFile(source / name) as archive:
            for entry in archive.infolist():
                target = (work / entry.filename).resolve()
                if work not in target.parents:
                    raise ValueError('Unsafe archive path: ' + entry.filename)
                if entry.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                data = archive.read(entry)
                if target.exists():
                    if target.read_bytes() != data:
                        raise FileExistsError('Existing file differs; choose a new extraction directory: ' + str(target))
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                mode = entry.external_attr >> 16
                if mode & 0o111:
                    target.chmod(target.stat().st_mode | 0o111)
    for name in ['final_report.pdf', 'final_slides.pptx']:
        target = work / name
        data = (source / name).read_bytes()
        if target.exists() and target.read_bytes() != data:
            raise FileExistsError('Existing file differs; choose a new extraction directory: ' + str(target))
        if not target.exists():
            target.write_bytes(data)
    print('Working project: ' + str(work), flush=True)
    if args.check:
        subprocess.run([sys.executable, '-m', 'reproduction.verify_report'], cwd=work, check=True)
    if args.figures:
        env = dict(os.environ)
        env['CS692_RESULTS_DIR'] = str(work / 'reruns/final_figures')
        for script in ['build_figures.py', 'build_additional_figures.py']:
            subprocess.run([sys.executable, str(work / 'deliverables/final/analysis' / script)], cwd=work, env=env, check=True)
        print('Regenerated figures: ' + str(work / 'reruns/final_figures/figures'))


if __name__ == '__main__':
    main()
