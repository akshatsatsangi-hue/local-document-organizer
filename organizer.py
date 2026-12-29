#!/usr/bin/env python3
"""Generic local document organizer, adapted from an earlier personal tool.
Preview by default; explicit copy only; no network and no content inspection.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import csv
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

ALLOWED_TOP_FOLDERS = {"drafts", "event-guides", "references"}
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".txt", ".md"}
IN_PROGRESS = (".crdownload", ".part", ".partial", ".tmp", ".download")

@dataclass(frozen=True)
class Decision:
    folder: Optional[str]
    confidence: float
    reason: str
    kind: str = "review"  # automatic, review, irrelevant


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def has(text: str, *values: str) -> bool:
    return any(normalize(word) in text for word in values)



def classify(filename: str) -> Decision:
    """Recognize only explicit generic filename tags. No private rules or content."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return Decision(None, 0, "Unsupported extension", "irrelevant")
    name = normalize(Path(filename).stem)
    tokens = set(name.split("_"))
    matches = []
    if "document" in tokens and ("draft" in tokens or "revision" in tokens):
        matches.append("drafts")
    if "event" in tokens and ("guidelines" in tokens or "outline" in tokens):
        matches.append("event-guides")
    if "reference" in tokens and ("guide" in tokens or "material" in tokens):
        matches.append("references")
    if len(matches) != 1:
        return Decision(None, 0.0, "Unclear or conflicting filename tags", "review")
    return Decision(matches[0], 1.0, "Explicit category tags", "automatic")


def validate_relative_folder(relative: str, root: Path) -> Path:
    if relative not in ALLOWED_TOP_FOLDERS:
        raise ValueError("Unsupported destination category")
    target = root / relative
    if target.is_symlink() or target.resolve().parent != root.resolve():
        raise ValueError("Symlink or destination escape")
    if not target.is_dir():
        raise ValueError("Create the destination category directory first")
    return target


def destination_for(source: Path, folder: Path, checksum: str) -> tuple[Path, bool]:
    """Never overwrite; deduplicate by exact SHA-256, choose stable suffix on collision."""
    candidates = [folder / source.name, folder / f"{source.stem}__{checksum[:10]}{source.suffix}"]
    for candidate in candidates:
        if candidate.is_symlink():
            continue
        if not candidate.exists():
            return candidate, False
        if candidate.is_file() and sha256(candidate) == checksum:
            return candidate, True
    for suffix in range(1, 1001):
        candidate = folder / f"{source.stem}__{checksum[:10]}_{suffix}{source.suffix}"
        if candidate.is_symlink():
            continue
        if not candidate.exists():
            return candidate, False
        if candidate.is_file() and sha256(candidate) == checksum:
            return candidate, True
    raise FileExistsError("Too many colliding destination filenames")


def confirmed_copy(source: Path, target: Path, checksum: str) -> None:
    """Stage and hash-verify, then atomically link without replacement; fail closed."""
    if source.is_symlink() or target.parent.is_symlink():
        raise ValueError("Symlink source or destination")
    fd, tmp_name = tempfile.mkstemp(prefix=".organizer_", suffix=".partial", dir=target.parent)
    os.close(fd)
    temp_path = Path(tmp_name)
    try:
        shutil.copy2(source, temp_path)
        if sha256(temp_path) != checksum or sha256(source) != checksum:
            raise IOError("Source changed during copy, or copy verification failed")
        os.link(temp_path, target)  # destination exists => failure, including race
        if sha256(target) != checksum:
            raise IOError("Post-copy integrity check failed; original retained")
    finally:
        temp_path.unlink(missing_ok=True)

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(2 ** 20), b""):
            digest.update(block)
    return digest.hexdigest()


def append_event(event: dict, log_folder: Path) -> None:
    log_folder.mkdir(parents=True, exist_ok=True)
    with (log_folder / "history.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")


def write_reports(rows: list[dict], log_folder: Path, cfg: dict, mode: str, preview: bool) -> None:
    log_folder.mkdir(parents=True, exist_ok=True)
    columns = ["Filename", "Decision", "Destination", "Reason", "Confidence"]
    pending = [r for r in rows if r["Decision"] == "REVIEW"]
    def csv_safe(value) -> str:
        # Avoid spreadsheet formula execution from malicious downloaded filenames.
        cell = str(value or "")
        return "'" + cell if cell and (cell[0] in "=+-@" or cell[0] in "\t\r\n") else cell

    with (log_folder / "pending_review.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows({col: csv_safe(item.get(col, "")) for col in columns} for item in pending)

    body = []
    for item in rows:
        cells = "".join(f"<td>{html.escape(str(item.get(col, '')))}</td>" for col in columns)
        css = 'review' if item['Decision'] == 'REVIEW' else ('success' if item['Decision'] in ('COPIED', 'MOVED') else 'neutral')
        body.append(f'<tr class="{css}">{cells}</tr>')
    action = "PREVIEW ONLY - no document files changed" if preview else f"EXECUTED - {mode.upper()}"
    report = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Local Document Organizer — Latest Report</title><style>
body{{font:15px Segoe UI,Arial,sans-serif;max-width:1420px;margin:36px auto;padding:0 20px;color:#1d2939}}
h1{{margin-bottom:8px}}.tag{{background:#e8f1fd;display:inline-block;padding:9px 14px;border-radius:8px}}
p{{line-height:1.5}}table{{border-collapse:collapse;width:100%;margin-top:22px}}
th,td{{padding:10px;border-bottom:1px solid #e2e8f0;text-align:left;vertical-align:top;word-break:break-word}}
th{{background:#f1f5f9;position:sticky;top:0}}tr.review{{background:#fff8e4}}tr.success{{background:#edf9f2}}
code{{font:13px Consolas,monospace}}.small{{color:#5b6474}}
</style></head><body><h1>Local Document Organizer</h1>
<p class="tag">{html.escape(action)}</p>
<p class="small">Generated {html.escape(dt.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z'))}<br>
Downloads: <code>{html.escape(str(cfg['_downloads']))}</code><br>
Output root: <code>{html.escape(str(cfg['_root']))}</code></p>
<p><strong>{len(rows)}</strong> files evaluated; <strong>{len(pending)}</strong> need review. Unclear files are left alone.</p>
<table><thead><tr>{''.join(f'<th>{x}</th>' for x in columns)}</tr></thead><tbody>
{''.join(body)}</tbody></table>
<p>Review unclear files manually. The organizer never uploads content to any service.</p>
</body></html>"""
    (log_folder / "LATEST_REPORT.html").write_text(report, encoding="utf-8")


def collect_candidates(downloads: Path) -> list[Path]:
    try:
        paths = [p for p in downloads.iterdir() if p.is_file() and not p.is_symlink()]
    except OSError as err:
        raise RuntimeError(f"Cannot read Downloads folder: {err}") from err
    return sorted(paths, key=lambda p: p.name.lower())


@contextmanager
def single_instance(log_folder: Path):
    """Prevent two copies of the watcher from writing the same files concurrently."""
    log_folder.mkdir(parents=True, exist_ok=True)
    lock_path = log_folder / "organizer.lock"
    with lock_path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if sys.platform == "win32":
            import msvcrt
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError("Another organizer may already be running. Stop it before continuing.") from exc
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RuntimeError("Another organizer may already be running. Stop it before continuing.") from exc
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def disjoint_dirs(source: Path, root: Path, logs: Path) -> tuple[Path, Path, Path]:
    paths = tuple(x.resolve() for x in (source, root, logs))
    for item in paths:
        if not item.is_dir():
            raise ValueError("All three directories must exist")
    for index, a in enumerate(paths):
        for b in paths[index+1:]:
            if a == b or a in b.parents or b in a.parents:
                raise ValueError("Input, output and report directories must be separate siblings")
    return paths


def scan(source: Path, root: Path, logs: Path, copy: bool = False,
         min_age: int = 90, max_mb: int = 60) -> list[dict]:
    source, root, logs = disjoint_dirs(source, root, logs)
    if min_age < 0 or max_mb < 1:
        raise ValueError("Invalid age or size limit")
    rows = []
    with single_instance(logs):
        for item in collect_candidates(source):
            if item.name.startswith(("~$", ".")) or item.name.lower().endswith(IN_PROGRESS):
                continue
            decision = classify(item.name)
            if decision.kind == "irrelevant":
                continue
            dest = ""
            status = "REVIEW"
            try:
                stat = item.stat()
                if stat.st_size == 0 or stat.st_size > max_mb * (1024 ** 2):
                    status = "SKIPPED_SIZE"
                elif time.time() - stat.st_mtime < min_age:
                    status = "WAITING_DOWNLOAD"
                elif decision.folder:
                    folder = validate_relative_folder(decision.folder, root)
                    checksum = sha256(item)
                    target, duplicate = destination_for(item, folder, checksum)
                    dest = str(target)
                    if duplicate:
                        status = "DUPLICATE_SAME_CONTENT"
                    elif not copy:
                        status = "WOULD_COPY"
                    else:
                        confirmed_copy(item, target, checksum)
                        status = "COPIED"
                        append_event({"timestamp": dt.datetime.now().isoformat(), "file": item.name,
                                      "status": status, "target": dest, "checksum": checksum}, logs)
            except (OSError, ValueError) as err:
                status, decision = "ERROR", Decision(None, 0, str(err), "review")
            row = {"Filename": item.name, "Decision": status, "Destination": dest,
                   "Reason": decision.reason, "Confidence": f"{decision.confidence:.0%}"}
            rows.append(row)
        write_reports(rows, logs, {"_downloads": source, "_root": root}, "copy", not copy)
    return rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--reports", required=True, type=Path)
    parser.add_argument("--copy", action="store_true", help="Explicitly copy matching files (preview otherwise)")
    parser.add_argument("--min-age", type=int, default=90, help="Minimum completed-file age in seconds")
    parser.add_argument("--max-mb", type=int, default=60)
    args = parser.parse_args(argv)
    try:
        rows = scan(args.input, args.output, args.reports, args.copy, args.min_age, args.max_mb)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    for row in rows:
        print(f"{row['Decision']}: {row['Filename']}")
    return 2 if any(row["Decision"] == "ERROR" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
