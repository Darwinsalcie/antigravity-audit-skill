# Antigravity Skill Auditor (`/audit-skill`)

A minimal, global security setup for **Google Antigravity** that audits third-party AI agent skills using an isolated read-only subagent, signs approved skills locally with **SHA-256**, and prompts for confirmation before reading any unsigned or modified skill.

- **Visual documentation (English / Español, light & dark mode):** open [`documentacion/index.html`](./documentacion/index.html) in your browser.
- **Zero external dependencies:** Python 3 standard library only.
- **Prompt-injection isolation:** auditing runs inside the built-in read-only `research` subagent.

## Quick Install (paste this prompt in Antigravity)

```text
Set up the global skill security auditor in ~/.gemini/config/ from https://github.com/Darwinsalcie/antigravity-audit-skill:

1. Copy skills/audit-skill/SKILL.md to ~/.gemini/config/skills/audit-skill/SKILL.md.
2. Copy skills/audit-skill/scripts/skill_sign.py to ~/.gemini/config/skills/audit-skill/scripts/skill_sign.py.
3. Add (without overwriting any existing hooks) the "skill-signature-gate" entry from hooks.json to ~/.gemini/config/hooks.json, listening to PreToolUse on "read_file" and running:
   python3 ~/.gemini/config/skills/audit-skill/scripts/skill_sign.py hook
   (timeout: 10).
4. Verify Python 3 is available by running:
   python3 ~/.gemini/config/skills/audit-skill/scripts/skill_sign.py list
5. Reply with a short summary of what was created and how to use /audit-skill.
```

## Commands

| Command | Description |
| :--- | :--- |
| `/audit-skill <path>` | Audits a skill folder or standalone `.md` file in read-only mode and signs it if `SAFE`. Skips unchanged signed skills. |
| `/audit-skill verify <path>` | Checks whether the current SHA-256 matches the saved signature. |
| `/audit-skill list` | Lists all signed skills in `~/.gemini/config/approved_skills.json` and their status (`VALID`, `MODIFIED`, `MISSING`). |

## Layout

```text
~/.gemini/config/
├── hooks.json                           # Verifies signatures before reading /skills/
├── approved_skills.json                 # Local registry of approved SHA-256 hashes
└── skills/
    └── audit-skill/
        ├── SKILL.md                     # /audit-skill workflow and checklist
        └── scripts/
            └── skill_sign.py            # CLI: hash, sign, verify, list, hook
```

## How It Works

1. The `PreToolUse` hook intercepts `read_file` **only** when the path contains `/skills/`.
2. It exempts built-in Antigravity skills (`/builtin/skills/`) and `audit-skill` itself.
3. If the skill is signed and its SHA-256 hash matches, it passes silently.
4. If the skill is **unsigned** or **modified**, the hook returns `force_ask` and suggests running `/audit-skill <path>`.
5. The audit checklist follows **Cisco `skill-scanner`** risk categories: description vs. behavior mismatch, prompt injection & concealment, credential access, data exfiltration, unsafe execution/persistence, and supply-chain risks.

## Limitations

Antigravity does not currently provide a dedicated `OnSkillLoad` hook event, so the hook filters `read_file` by path (`/skills/`). Signatures in `approved_skills.json` are local integrity stamps confirming you audited a skill and it has not changed since — not external publisher signatures.

## License

MIT
