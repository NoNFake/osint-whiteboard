---
name: p2-tools-media-dumps
description: Local docs/media/dumps and manual face-link tools (exif_docs, media_local, face_links, local_dumps) for osint-whiteboard P2.
---

# p2-tools-media-dumps

- `tools/exif_docs/`: runs `exiftool -j` on PDF/DOCX/XLSX, extracts Author/Creator/LastModifiedBy/Producer.
- `tools/media_local/`: computes SHA-256/size/MIME locally; extracts GPS/date/camera if `exiftool` is installed (zero network upload).
- `tools/face_links/`: emits manual links for Yandex Images, PimEyes, FaceCheck.id, Search4faces (strictly opt-in click).
- `tools/local_dumps/`: offline `rg -F` search across `OSINT_DUMPS_DIR` (defaults to `dumps/`).
