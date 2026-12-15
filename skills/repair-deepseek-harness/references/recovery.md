# 结果解释与恢复步骤

## 从报告选择下一项检查

数据目录通常是 `~/.dsh`。检查当前实例实际使用的位置。若三项同时提示 missing，先排除路径错误或尚未初始化。

| findings 中的值 | 证据与动作 |
|---|---|
| STOP_INDEX_CHANGED | 相比基线，有工作区 ID 与会话 ID 的组合不再出现。比较的是索引，移动、归档和删除都需另行核对。保留当前与旧版索引，禁止用旧索引直接覆盖。 |
| CHECK_BASELINE | 当前或旧索引无法比较。检查 `--before` 是否是可读的 workspace.json 文件。 |
| REVIEW_INDEX / REVIEW_PLUGINS / REVIEW_PATCH | 依次对应 `storages/workspace.json`、`profiles/desktop/package.json` 和 `profiles/desktop/cordis.patch.yml`。检查缺失、权限、格式和版本。脚本对单个配置文件设有 16 MiB 读取上限。 |
| CHECK_WORKSPACE_PATH | 在 `tables.workspaces` 查看对应行，用 `global.defaultWorkspaceId` 找默认项。missing 先查移动、盘符和挂载，inaccessible 先查访问权限，wrong_type 检查是否被同名文件占据。只有确认是应用自己的空默认目录时才按原路径重建。 |
| CHECK_PLUGIN_LINK | 仅检查已注册的 `link:` 依赖。源清单存在、安装清单缺失时，优先通过管理入口重新链接该包。两者都缺失先找源项目。两个清单都在但 same_file 为 false 时，核实是否加载了另一份副本，不要自动替换。 |
| CHECK_CORE_OVERRIDE | 已识别核心条目的顶层禁用覆盖。核对是否有意禁用、是否与故障时间一致。覆盖不代表运行时一定失效。 |
| CHECK_DUPLICATES | 同一工作区出现重复会话 ID，或同一插件被重复注册。核对原始数据和版本语义，保留副本，不自动去重。 |

## 如何安全地撤销一次变更

1. 记录受影响的文件与版本。先保存正在编辑的插件源码，再正常退出客户端。若客户端卡住，先确认仍在运行的任务和未保存数据，避免通过模糊进程名终止其他应用。
2. 以下示例用于默认目录。确认实际位置后再执行。备份放在项目仓库之外，复制失败时停止。需要改动其他文件时也先复制并验证，单独记录原本不存在的文件。

```sh
dsh_home="$HOME/.dsh"
backup="$(mktemp -d "$dsh_home/repair-XXXXXXXX")" && (
  set -eu
  umask 077
  cd "$dsh_home"
  for file in profiles/desktop/cordis.patch.yml profiles/desktop/package.json \
              profiles/desktop/pnpm-lock.yaml storages/workspace.json
  do
    if [ -L "$file" ]; then echo "Review symlink $file"; exit 1; fi
    [ -f "$file" ] || continue
    cp -p "$file" "$backup/"
    cmp "$file" "$backup/${file##*/}"
  done
  printf 'Backup %s\n' "$backup"
)
```

3. 假如唯一可疑项是误禁用 `commands`，检查补丁中是否存在一个无歧义的顶层条目。仅含 `id: commands` 与 `disabled: true` 时可移除此条。若这是唯一条目，应保留有效的空数组 `[]`。若条目还有其他配置，只移除误加的禁用字段。保留注释、已有权限、用户设置及自定义标签。不要改生成的 `cordis.yml`，不要执行 `!!js` 表达式。遇到重复、合并、动态配置先人工确认。
4. 插件故障优先使用客户端管理入口，仅停用已确认的目标。入口不可用时，备份后可单独撤回对应的 `dsh.profile.bundles` 注册项进行验证。避免无依据地删依赖或改锁文件。修改链接前保存原链接及实际源目录，备份符号链接不会复制源码。
5. 重启复测并比较索引。如果恶化，退出后核对自备份以来是否有人改动文件，按差异只恢复本轮修改。备份可能本来就带有故障。回退配置和恢复聊天数据应分别处理。

## 输入正常但请求失败

先保留界面可见的错误类别，去除请求体、账号和密钥。若显示登录过期或 401，检查当前账号状态。403 需区分权限和服务限制。429 按提示检查额度或等待时间。超时、连接失败或 5xx 时核对网络可达性和服务状态。未出现明确错误时先收集复现步骤，不推定某一原因。避免反复提交可能计费或执行工具的请求。

## 可分享的故障摘要

记录客户端版本、系统、出现时间与时区、一个或所有工作区、最早失败步骤、最近一次变更、发现代码、每轮复测结果与未验证事项。分享前复核内容，避免附上原始会话、个人路径、截图中的账号、插件源码、完整配置或凭据。
