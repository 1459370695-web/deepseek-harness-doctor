# DeepSeek Harness Doctor

一个供 Codex 使用的 **DeepSeek Harness 桌面端故障诊断 Skill**。当 Harness 已经无法开启新对话时，可以从应用外检查本地配置，定位最近一次插件变更，并在修复后核对会话索引。

适用于 macOS。已核对 **DeepSeek Harness 0.3.0-rc.2** 的配置格式和服务依赖。其他版本需要先确认数据布局。本项目独立维护，与 DeepSeek 官方无隶属关系。

[技能入口](skills/repair-deepseek-harness/SKILL.md) · [故障处理手册](skills/repair-deepseek-harness/references/recovery.md) · [插件日志追查](skills/repair-deepseek-harness/references/plugin-trace.md) · [故障复盘](docs/incident.md)

## 遇到问题，先从这里开始

| 现象 | 先检查什么 |
|---|---|
| 一直停在 Loading plugins | 最近一次插件变更、损坏的补丁和失效的本地链接 |
| 只有一个工作区打不开 | 该目录是否移动、未挂载或不可访问 |
| 多个工作区同时缺少历史和模型选择器 | 工作区索引、会话控制器和内置服务的禁用覆盖 |
| 让 Harness 自己写插件后卡住 | 最后一次插件开关是否已写入当前桌面配置 |
| 能输入但发送后报错 | 错误码、账号和网络状态，先保留本地配置 |

两个脚本都只做本地读取。基础检查不需要启动 Harness，不会向模型发消息。仅在明确要求修复时，技能才会指导执行备份、单项修改和回退。

## 在 Codex 中使用

打开仓库根目录，直接引用技能文件即可试用。

> 请按 skills/repair-deepseek-harness/SKILL.md 只读检查 DeepSeek Harness。新建会话时看不到模型和历史记录。请说明证据和下一步，先不要修改配置。

如需长期安装，在仓库根目录运行下列命令。已有同名技能时会停止，避免覆盖本地修改。

```sh
(
  set -eu
  dest="${CODEX_HOME:-$HOME/.codex}/skills/repair-deepseek-harness"
  if [ -e "$dest" ] || [ -L "$dest" ]; then echo "Already installed"; exit 1; fi
  mkdir -p "$(dirname "$dest")"
  cp -R skills/repair-deepseek-harness "$dest"
)
```

在新会话中使用 `$repair-deepseek-harness`。以下是一条可直接使用的请求。

> 使用 $repair-deepseek-harness 排查插件调试中断后无法新建对话的问题。先备份，只修复有证据支持的故障项，保留我的插件源码和聊天记录。不要发送测试消息。

## 不安装技能也能检查

以下示例从仓库根目录运行。需要 Python 3.9+。完整解析 YAML 补丁需要 PyYAML，建议使用虚拟环境。

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r skills/repair-deepseek-harness/requirements.txt
python3 -B skills/repair-deepseek-harness/scripts/audit.py
```

离线且没有 PyYAML 时可以直接运行最后一行。其余检查仍会执行，补丁结果显示 `needs_pyyaml`。请在装有依赖的 Python 环境中复查。

| 参数 | 用途 |
|---|---|
| `--home DIR` | 指定包含 profiles 和 storages 的实际数据目录，默认为 `~/.dsh` |
| `--before FILE` | 指向修复前的 workspace.json 副本，比对工作区与会话 ID 组合，能发现总数不变时的替换 |
| `--show-names` | 显示链接插件名，默认仅显示位置 |
| `--strict` | 有异常或检查不完整时退出码为 1，便于脚本调用 |

**如何读报告**　优先查看 `findings`。例如下面的节选表示检测到命令服务的禁用覆盖，且有一条工作区与会话 ID 的组合不再出现。此时应先保护索引并核实变更，不能直接覆盖现有数据。

```json
{
  "patch": {"status": "parsed", "overrides": {"commands": "disabled"}},
  "comparison": {"retained": 3, "missing": 1, "added": 1},
  "findings": ["STOP_INDEX_CHANGED", "CHECK_CORE_OVERRIDE"]
}
```

检查范围包括工作区目录、会话索引、注册的 `link:` 插件，以及六个内置服务的顶层禁用覆盖。空的 `findings` 表示这些静态检查没有发现异常。运行时服务和实际收发消息需要单独验证。

## 可选的插件日志追查

需要支持 Zstd 的 Node.js 24。只选择相关的单个 v4 日志。把路径和可选的额外插件 ID 换成实际值。

```sh
node skills/repair-deepseek-harness/scripts/trace-plugin.cjs "/path/to/session.v4.jsonl.zstd" include:my-plugin
```

脚本仅输出筛选后的开关时间、目标、序号、返回状态及其他开关数量。日志缺少工具返回并不意味着操作没有生效。请与本地补丁和文件修改时间交叉核对，详见[真实案例](docs/incident.md)。

**隐私**　不用上传完整日志、配置、账号凭据或聊天内容。分享诊断结果前先核对插件名、时间和项目细节。仓库中的测试均使用临时模拟数据。

## 本地验证

在已安装上述依赖的环境中运行。测试覆盖配置歧义、同名插件、非默认目录失效、会话索引变化、插件链接指向错误、日志截断和输出脱敏。

```sh
python3 -m unittest discover -s tests -v
node --test tests/trace.test.cjs
```
