# The user's 50 test requests

Written by the project owner, not by Claude: 25 in Turkish and 25 in English. They go into the locked final
test set and are never used for tuning.

- Pick target skills from `SKILL_LIST.md` (SkillRet eval pool). A request can name more than one acceptable skill.
- If you also want requests that need no skill, leave `expected` empty. That is your call.
- One JSON object per line in `user_queries.jsonl`:

```json
{"id": "u01", "lang": "tr", "text": "<your request>", "expected": ["<skill-name>"], "note": ""}
```
