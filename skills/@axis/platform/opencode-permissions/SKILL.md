---
name: "@axis/platform/opencode-permissions"
description: OpenCode permissions and policies: allow/ask/deny rules, external directories, saved approvals, and hard-deny policies.
version: 0.1.0
category: platform
platforms: [opencode]
---

# Permissions — OpenCode platform skill

## 🎯 Purpose
ตัดสินใจ/แก้ว่า agent ทำอะไรได้บ้าง — และเข้าใจว่า **permissions ≠ policies**

| | Permissions | Policies |
|:--|:--|:--|
| effect | allow / ask / deny | deny เท่านั้น (hard stop) |
| ถามผู้ใช้ | ได้ | ไม่ถาม |
| ใช้เมื่อ | งานปกติของ agent | กฎองค์กรที่ห้ามเด็ดขาด |

## รูปแบบกฎ (V2)
```jsonc
{ "action": "shell", "resource": "git push --force*", "effect": "deny" }
```
- `action`: `shell` (ไม่ใช่ `bash`), `edit`, `read`, `glob`, `grep`, `skill`, `subagent`, `webfetch`, `websearch`, `external_directory`, `execute`, `<server>_<tool>`
- **last match wins** → วางกฎกว้างก่อน กฎเฉพาะทีหลัง
- ไม่มีกฎตรง = `ask`
- `deny` ชนะเสมอเมื่อ operation แตะหลาย resource

## จุดที่พลาดบ่อย
1. ใช้ชื่อ action V1 (`bash`, `task`, `permission`) → **กฎไม่มีผลเงียบ ๆ**
2. ลืมว่า agent rules ต่อท้าย global → agent `deny` ชนะ global `allow`
3. `external_directory` แยกจาก `read`/`edit` — ต้องให้ทั้งคู่
4. saved approvals (Allow always) เป็น allow ถาวร แต่ **ไม่ทับ deny**

## ตรวจว่ากฎจริง
```bash
python3 scripts/validate-opencode-config.py        # permission-actions + lint
# probe แบบ non-interactive: ถ้า deny/ask จะถูก reject ไม่ใช่รัน
opencode run --agent axis-ceo "run: git branch -D nope"   # ต้องถูกบล็อก
```
> permission ถูก snapshot ต่อ session — แก้ config แล้วต้องเปิด session ใหม่

## Related
- `rules/04-safety.md` · `scripts/validate-opencode-config.py`
