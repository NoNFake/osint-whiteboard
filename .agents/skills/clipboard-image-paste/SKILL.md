---
name: clipboard-image-paste
description: Paste screenshots from clipboard (Ctrl+V) onto the whiteboard, saving to snapshots/<sha256>.<ext> via POST /api/cases/{id}/image/paste without adding python-multipart.
---

# clipboard-image-paste

- **Goal**: Let analysts press `Ctrl+V` anywhere on the board to drop a clipboard screenshot as a local `image` node (zero external requests, works with existing `exiftool`/`tesseract` actions).
- **Implementation**:
  - `api.py`: `POST /api/cases/{case_id}/image/paste` accepts base64 data URL (no `python-multipart`), validates MIME (`png|jpg|jpeg|webp|gif`) and 15 MB cap, writes `snapshots/<sha256>.<ext>`, upserts `image` node with `origin_source="clipboard"`, optional `(x, y, pinned=True)`.
  - `index.html`: global `paste` listener skips inputs/textareas/contenteditable, reads first `image/*` clipboard item via `FileReader.readAsDataURL`, places it at viewport center.
- **Gotchas**: Duplicate screenshots dedupe by `sha256` file and `image` node `normalized_value`.
