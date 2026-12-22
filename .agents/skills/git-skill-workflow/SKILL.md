---
name: git-skill-workflow
description: Repo workflow for osint-whiteboard: terse execution, branch+commit+merge per feature or fix, write a skill per creation or problem into .agents/skills/. Use on every code change, bug fix, or feature in this repo.
---

# git-skill-workflow

Rules for every task in `osint-whiteboard`:

1. **Terse**: minimal code, minimal diff, short answers. No fluff, no over-building.
2. **Branch per unit of work**:
   - Feature/creation: `git checkout -b feat/<short-name>`
   - Fix: `git checkout -b fix/<short-name>`
   - Never commit feature/fix work directly to `main`.
3. **Skill per creation or problem**:
   - Save in `.agents/skills/<short-name>/SKILL.md` (YAML frontmatter `name`, `description` + short notes: problem/goal, decision/fix, gotchas).
   - Commit the skill in the same branch as the feature/fix.
4. **Short commit & merge**:
   - Commit: `feat: ...` or `fix: ...` (one short line).
   - Merge back into `main`: `git checkout main && git merge --no-ff <branch> -m "merge: <branch>"`.
5. **Repo rules**:
   - Keep `README` without `.md` extension (do not create `README.md`).
   - `.md` files are allowed in git (for `OSINT_PLAN.md` and `.agents/skills/`).
6. **Ambiguity**: ask before guessing.
