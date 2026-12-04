---
name: "@axis/platform/opencode-worktrees"
description: Create, list, and remove OpenCode/git worktrees and move a session between them without blocking the branch.
version: 0.1.0
category: platform
platforms: [opencode]
---

# Worktrees — OpenCode platform skill

## 🎯 Purpose
แยกงานขนานโดยไม่ชนกัน: 1 worktree = 1 branch ที่ checkout อยู่

## เครื่องมือ
| งาน | วิธี |
|:--|:--|
| สร้าง | `tools.opencode.worktree_create({name})` → คืน directory |
| ดูรายการ | `tools.opencode.worktree_list()` |
| ลบ | `tools.opencode.worktree_remove({directory, force?})` |
| ย้าย session | `tools.opencode.session.move({directory})` |
| ทาง git | `git worktree add <path> -b <branch> <base>` |

## กฎที่ต้องจำ
- **branch เดียวกัน checkout สอง worktree ไม่ได้** — ถ้า `main` ถูกจองอยู่ ต้องสร้าง branch ใหม่หรือย้ายเจ้าของ
- worktree มี index ของตัวเอง → ลด `index.lock` ชนกัน
- ลบ worktree ที่ merge แล้วเท่านั้น; ถ้ามีไฟล์แก้ให้ `force: true` **หลังยืนยันกับ Owner**
- session move มีผลที่ safe boundary → งานที่ต้องใช้ path ใหม่ให้ทำในรอบถัดไป

## Pattern ของเรา (brain loop)
```
~/.opencode/worktrees/brain-auto   branch brain/auto
cron: SOLOCORP_REPO=<worktree> SOLOCORP_BRAIN_BRANCH=brain/auto
```
แยก git ops ของ automation ออกจาก branch ที่คนใช้ทำงาน

## ตรวจ
```bash
git worktree list
git -C <worktree> status --short
```
