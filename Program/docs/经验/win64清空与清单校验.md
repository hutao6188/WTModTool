# win64 被清空 / vromfs 被挪走 —— `client-build.json` 清单自检事故

> 来源：2026-12-07 装 40 台新载具包时**真实发生**。不是我手删的，是我把校验清单改乱，
> 触发了游戏启动器的「full files check」，它自己把 `client\win64\` 清空、把 vromfs 挪进
> `warthunder_yupcache`。
> **2026-12-08 第二次真实发生**（详见《2.62移植载具模型描述符与贴图.md》§7）：截断的
> `zzz-tq_pack.dxp.bin` → `seek out of range` 崩溃 → 启动器 full files check 全盘回滚。
> **两次共同教训：`verify_pins.py` 只验 `client-build.json` 6 项 pin，启动器另有官方清单——「6 项全绿」不等于启动器不会修。**
> 关联文档：《完整性与恢复.md》《40台安装包打包排障.md》。

---

## 0. 一句话结论

**直接触发点是 `data/client-build.json`（客户端校验清单）。**
它是「磁盘文件的哈希 pin 表」。一旦 pin 和实际文件对不上，游戏启动器就会做 full files check，
把 `client/win64/` 整个清空、把 `*.vromfs.bin` 挪进 `warthunder_yupcache` 准备重下。

**所以：任何会重写 `client-build.json` 的脚本，跑之前先验证清单和文件一致；不一致宁可先恢复，也别跑。**

---

## 1. 完整事故链条（按发生顺序）

1. 装 40 台包 → `aces.grpcache.bin` 写错（长度 218762，正确应为 222092）。
2. 反复改 grpcache：先改成 222076（错），后改成 222092（对）。
3. 为让资源重建，跑了 **`tools\rebuild_mod_resources.py`**。
4. 该脚本**重写了 `client-build.json` 里的哈希 pin**（`acesSHA256`、`guiSHA256` 等），
   但磁盘上的实际文件并没有随之全部同步。
5. 玩家启动游戏 → 客户端自检发现「清单 pin ≠ 实际文件」。
6. 触发启动器 **full files check** → **清空 `client\win64\`**、把 `client\*.vromfs.bin` 挪进
   `warthunder_yupcache\`。

## 2. 因果划分（别搞混）

| 角色 | 做了什么 |
|---|---|
| **我（人工操作）** | 改 `data\client-build.json`，并运行 `rebuild_mod_resources.py` 让它重写 pin |
| **游戏启动器** | 发现 pin/文件不一致 → full files check → 清 `client/win64/`、挪 vromfs |
| **不是** | 不是我直接 `Remove-Item client\win64`；是自检修复行为 |

## 3. 教训（硬规则）

1. **`rebuild_mod_resources.py` 会重写 `client-build.json` 的 pin**，没验证一致性前别跑。
2. 改完资源（vromfs / grpcache）后，必须确认 `client-build.json` 的每一项 pin
   （`acesSHA256` / `guiSHA256` / `gameSHA256` / `langSHA256` / `patchedSHA256` / `sourceSHA256` /
   `resourceBuild.baseAcesSHA256`）都与磁盘实际文件的 SHA-256 一致。
3. **不要手工改 `client-build.json`**（键名大小写也要一致，否则校验脚本会崩——见《完整性与恢复.md》§）。
4. 启动前先跑一遍完整性自检；**不一致就恢复备份**，别赌启动器会「自动修好」——它的「修」就是清空重下。
5. 备份里**不含** `gui.vromfs.bin` / `game.vromfs.bin` / `aces.exe` / `cefprocess.exe`
   （`_backup()` 只拷 `pkg.container` + `aces.base.vromfs.bin` + `client-build.json`）。
   整份回写旧 `client-build.json` 会让这几项 pin 退回旧值 → 启动器拒绝启动。

## 4. 40 台包场景的正确顺序

```
1. 先确认游戏是「未装 40 台包」的干净状态，并完整备份（含 client/win64 之外的 vromfs + client-build.json）
2. 用 install_worker.py 装包（它的 _grp_cache_len 已修，会写对 grpcache 长度）
3. 装完立即校验：5 个 grpcache 的 want == cur、client-build.json 各 pin == 实际文件
4. 校验通过才启动游戏
5. 一旦发现 pin 不符 → 立刻用备份恢复，不要跑 rebuild_mod_resources.py
```

## 5. 恢复手段

- 用工具的「备份/回滚」恢复 `client-base\…\aces.vromfs.bin` 与 `client-build.json`（成对恢复，别只恢复一个）。
- 被挪进 `warthunder_yupcache\` 的 vromfs 可以挪回来；被清空的 `client/win64/` 需要从备份或官方安装恢复。
- 恢复后确认 `client-build.json` 的 `resourceBuild.baseAcesSHA256` 等于
  `client-base\…\aces.vromfs.bin` 实际 SHA-256。

## 6. 已修：`install_worker.py::verify()` 补上 pin 校验（2026-12-07）

**BUG**：`verify()` 原来只查 `aces` 单位 blk / `char` wpcost / `modsFingerprint`，**不查 `client-build.json`
的文件 pin**。所以即使「清单和磁盘对不上」，校验照样 PASS → 装完启动游戏 → 触发 full files check → 清 win64。

**修复**：`verify()` 增加 6 项 pin 校验，任一项与磁盘实际文件 SHA-256 不符即 FAIL：

| pin 字段 | 对应文件 |
|---|---|
| `patchedSHA256` | `client/win64/aces.exe` |
| `guiSHA256` | `client/gui.vromfs.bin` |
| `gameSHA256` | `client/game.vromfs.bin` |
| `acesSHA256` | `client/aces.vromfs.bin` |
| `charSHA256` | `client/char.vromfs.bin` |
| `langSHA256` | `client/lang.vromfs.bin` |

校验 FAIL 时 `install()` 的 except 会走 `uninstall()` 自动回滚，**不会再带着错清单去启动游戏**。

> 40 台包已按此修复重新打包（692.6 MB / 474 文件，自检通过）。
