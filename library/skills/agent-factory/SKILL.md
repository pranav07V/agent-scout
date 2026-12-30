---
name: ci-agent-factory
description: agent-factory 仓库专属 CI 约束：预算摘要、推送前本地预检清单、分片上限红线、等 CI 与排障 SOP。
---

# agent-factory 的 CI Skill

> 由工厂的 `ci_kit.py init --root .` 根据 `.factory/ci-budget.json` 渲染，只属于当前项目；不要复制到全局目录。

## 一、当前仓 CI 预算

| 项 | 值 |
|---|---|
| 项目 | `agent-factory` |
| 可见性 | `unknown` |
| 单次 push 总量上限 | `20` 个 job |
| macOS 并发上限 | `5` 个 job |
| 生成时间 | `2026-12-20T15:50:24Z` |

### 已探测的 runner

| 标签 | 类型 | 系统 | 并发上限 | 当前 workflow 里的 job 数 |
|---|---|---|---|---|
| `macos-latest` | github-hosted | macos | 5 | 4 |
| `ubuntu-latest` | github-hosted | linux | 20 | 5 |

### 建议分片

- 单次 push 总 job 上限：20；当前探测到 9 个
- macOS 并发分片上限：5；当前探测到 4 个
- 建议保留的总 job 数：9；建议保留的 macOS job 数：4
- 提醒：可见性探测不到，按保守并发计算（总 20 / macOS 5）

## 二、推送前本地必跑（precheck）

按顺序跑，任一非 0 就停下修好再推：

- `python3 scripts/repo-check.py .`
- `python3 scripts/orphans.py .`
- `python3 scripts/portability.py .`
- `python3 scripts/boundary.py .`
- `python3 scripts/sanitize.py scan --root .`

`ci_kit.py` 由已安装的 agent-factory 工厂 skill 提供（不在业务项目仓里）。在项目根先定位它：优先用已安装工厂命令 `fac` 的真实路径（等价于 `readlink -f "$(command -v fac)" 2>/dev/null || command -v fac`）；找不到 `fac` 时依次查标准安装目录 `$HOME/.claude/skills/factory/scripts/ci_kit.py`、`$HOME/.agents/skills/factory/scripts/ci_kit.py`、`$HOME/.agent/skills/factory/scripts/ci_kit.py`；在 agent-factory 仓内则回退本仓 `scripts/ci_kit.py`。

```sh
fac_bin="$(command -v fac 2>/dev/null || true)"; n=0
while [ -n "$fac_bin" ] && [ -L "$fac_bin" ] && [ "$n" -lt 40 ]; do
  fac_dir="$(cd "$(dirname "$fac_bin")" && pwd -P)" || break
  fac_link="$(readlink "$fac_bin")" || break
  case "$fac_link" in /*) fac_bin="$fac_link";; *) fac_bin="$fac_dir/$fac_link";; esac
  n=$((n+1))
done
CI_KIT=""
if [ -n "$fac_bin" ]; then
  fac_dir="$(cd "$(dirname "$fac_bin")" && pwd -P)"
  if [ -f "$fac_dir/ci_kit.py" ]; then CI_KIT="$fac_dir/ci_kit.py"
  elif [ -f "$fac_dir/scripts/ci_kit.py" ]; then CI_KIT="$fac_dir/scripts/ci_kit.py"; fi
fi
if [ -z "$CI_KIT" ] && [ -n "${HOME:-}" ]; then
  for factory_dir in "$HOME/.claude/skills/factory" "$HOME/.agents/skills/factory" "$HOME/.agent/skills/factory"; do
    if [ -f "$factory_dir/scripts/ci_kit.py" ]; then CI_KIT="$factory_dir/scripts/ci_kit.py"; break; fi
  done
fi
[ -n "$CI_KIT" ] || CI_KIT="scripts/ci_kit.py"
```

一键执行：`python3 "$CI_KIT" precheck --root .`

> 已安装 `fac` 时直接用 `fac ci precheck/check/audit --root .`；没有 `fac` 时用上面定位出的 `python3 "$CI_KIT" ... --root .`。

## 三、分片上限红线

- 单次 push 展开后的总 job 不得超过 `20` 个（当前 workflow 配置 9 个）；超出就合并矩阵项或把慢检查改成手动触发。
- macOS job 同时不得超过 `5` 个（当前 workflow 配置 4 个）；超出就压 macOS 分片，或把能放 Linux 的任务移到 ubuntu。
- 推送前跑 `python3 "$CI_KIT" check --root .`，返回非 0 就先别推。
- 不要盲目加矩阵分片：先看分片失衡比，慢分片单独拆、快分片合并。

## 四、等 CI 与排障 SOP

1. 推送后先等这一趟跑完；红了先看失败作业的第一步报错，不要连着重推同一份改动。
2. 排队很久：先核对是否撞上总并发或 macOS 并发墙，临时减少分片或错峰再推。
3. 分片耗时不均：跑 `python3 "$CI_KIT" audit --root . --days 7`，看排队 / 准备 / 运行三段占比与矩阵分片失衡比，再按耗时匀分片。
4. 失败或取消后重跑会浪费时长；同一提交反复红，先在本地把 precheck 跑绿。
5. 这份 skill 只放在项目内 `.agents/skills/ci-agent-factory/SKILL.md`，`.claude/skills` 与 `.agent/skills` 用相对软链接指向它；不要写到全局目录。
