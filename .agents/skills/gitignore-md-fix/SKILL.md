---
name: gitignore-md-fix
description: Fix .gitignore when *.md hides agent skills or plan docs from git in osint-whiteboard.
---

# gitignore-md-fix

Problem: `.gitignore` contained `*.md`, hiding `.agents/skills/*/SKILL.md` and `OSINT_PLAN.md` from git.

Fix:
1. Remove `*.md` from `.gitignore`.
2. Keep repo `README` without `.md` extension (do not create `README.md`).
3. Verify with `git status` that `OSINT_PLAN.md` and `.agents/skills/` are trackable.
