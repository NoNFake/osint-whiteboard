---
name: p2-ui-timeline-dorks
description: Timeline histogram, Unknown review queue, and Google Dorks link generator modals added to index.html in P2.
---

# p2-ui-timeline-dorks

- Added 3 topbar buttons in `index.html`:
  - `Timeline`: 24-hour UTC activity bar histogram + chronological list from `valid_from || created_at`.
  - `Unknown`: manual review queue showing jobs with `result_status === "unknown"` or `status === "error"`.
  - `Dorks`: clickable Google Dorks link generator (exact mention, `site:`, docs, pastes, GitHub) prefilled from the last clicked node.
