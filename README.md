# Local document organizer

A de-identified, copy-only adaptation of an earlier AI-assisted personal Python organizer (October 2026). It solves the problem of sorting explicitly tagged documents without uploading contents, guessing ambiguous categories or overwriting files. It is not the original private document workflow and contains no actual materials, private rules, or user paths.

## How it works

```mermaid
flowchart LR
  A[Input folder] --> B[Stable-file and extension checks]
  B --> C[Generic filename tags]
  C -->|Unclear or conflicting| D[Review report]
  C -->|Explicit category| E[Preview]
  E -->|Explicit copy flag| F[SHA256 staged copy]
  F --> G[Atomic no-overwrite publication]
  G --> H[JSONL audit and HTML report]
```

## Run

Python 3.10+; standard library only. Uses hard-link support on the output filesystem (e.g. NTFS, ext4); unsupported filesystems fail safely. Run only in directories you control, not directories other processes or untrusted users can modify concurrently. Start with disposable documents. Create three separate sibling directories: input, output, and reports; create output/drafts, output/event-guides, and output/references. Place a fictional file called document_draft.txt in input. Then:

```bash
python organizer.py --input input --output output --reports reports --min-age 0
python organizer.py --input input --output output --reports reports --min-age 0 --copy
```

The first command prints WOULD_COPY and writes only local reports; the second prints COPIED. Repeating prints DUPLICATE_SAME_CONTENT. Real downloads should retain the default 90-second age gate. Do not place report directories in public or synchronized folders. Local logs include filenames and absolute paths; they are ignored by Git.

Supported tags: document + draft/revision; event + guidelines/outline; reference + guide/material. Unclear filenames stay for manual review. No content parsing, auto-start scripts, source deletion, user-specific overrides, or restricted datasets are included.

## Test
Run `python -m unittest discover -s tests -v`. Tests use only temporary synthetic files. The same test suite passed 13/13 on Linux and 12/13 on Windows (Python 3.12.16), with one symlink test skipped because symlink creation was unavailable. The CLI preview/copy flow passed on both platforms; browser-based report rendering is untested.

## Roadmap
Optional configurable generic rules, portable safe-copy fallback for filesystems without links, and Windows symlink validation where supported. No network or AI service is required.

## Attribution
Adapted from Akshat Satsangi’s personal offline organizer, developed with AI assistance. The original personal tool was generated with ChatGPT for an explicit October 2026 user request. This adaptation preserves the generic classification, verification, local reporting and lock concepts, with rewritten privacy-safe routes and copy logic. It includes no third-party source, assets or original private configuration. This sanitized implementation is distributed under the MIT license; see LICENSE. Python runtime and standard-library modules retain their own licenses. No claim is made that the original private package was MIT-licensed.
