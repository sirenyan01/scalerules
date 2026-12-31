# ScaleRules 中文版

基于 [teddybaerd/scalerules](https://github.com/teddybaerd/scalerules)，保留原作者、Tailscale 及其依赖的版权与许可证。连接引擎和业务规则沿用上游。

**安装：[Releases 最新中文版 APK](https://github.com/sirenyan01/scalerules/releases/latest)**。在 Assets 中下载 `scalerules-版本号.apk`，直接覆盖已安装的中文版，不必卸载。

## 自动更新流程

`Auto Chinese Release` 每周一北京时间 10:23 检查一次上游最新正式版；GitHub 排队可能带来延迟。不跟踪开发分支和预发布版本。

1. 获取正式发布的源码提交，合并到中文版。保留本仓库的发布工作流和签名控制，不直接执行上游新增的发布流程。
2. 对照 `automation/translation-sources.json` 检查新增、修改和删除的界面资源。原文未变时保留人工译文；新增和变更文字使用 Argos Translate 1.11.0 / 英译中模型 1.9 在 GitHub 构建环境中翻译，无需付费翻译 API。
3. 检查译文覆盖、原文指纹、动态占位符、嵌入标签、数组和复数资源。机器翻译可能存在措辞不自然，不能代替人工语义审校；本次自动翻译数量会写入发布说明。
4. 使用上游固定工具链构建连接引擎，运行 Android 单元测试、发行构建和关键 lint。
5. 单独的签名任务使用原中文版签名证书，核对包名、版本、中文资源、非调试模式、签名和对齐。构建任务无法读取签名密钥。
6. 通过后才快进更新本仓库 `main`，上传 APK、校验文件和源码记录；核实上传摘要后才公开 Release。不会强制推送或覆盖已发布版本。

冲突、下载失败、翻译失败或测试失败会让工作流停止，保留之前可用版本；这类情况仍需维护者处理，不能承诺任何上游架构变更都能无人值守解决。失败详情在 Actions 中查看。

长期无新版本时，每 28 天最多产生一次不修改文件的维护提交，避免公开仓库因长期无活动而停用定时任务；不会因此构建新 APK。GitHub 服务、账号或权限异常仍可能中断自动化。

## 版本和更新兼容性

- 中文系统自动显示简体中文；Android 13 及以上可单独设置应用语言。保留英文和德文。
- 包名：`io.github.sirenyan01.scalerules`；应用名称：ScaleRules 中文版。与原版各自保存账号和规则，初次安装需重新登录。
- 同一 Android 用户空间只能启用一个 VPN，避免两个客户端同时尝试连接。
- 中文版版本号单调递增；必要时高于对应上游补丁版本，具体上游版本始终列于发布说明与 `build-info.json`。
- 同一签名可覆盖更新，保留账号、规则和设置。应用内更新仅访问本 fork 的正式 Releases，并继续检查包名、版本和签名。
- 原始诊断、用户填写的名称和外部登录网页不在汉化范围。

## 维护入口

- [自动发布工作流](https://github.com/sirenyan01/scalerules/actions/workflows/auto-chinese-release.yml)：Run workflow 可立即检查；只有需要对同一上游重新发布时才选 `force`。
- 本地快速验证：`python scripts/cn_translate.py check`、`python scripts/check_translations.py`、`python -m unittest discover -s scripts -p test_cn_automation.py -v`。
- 签名原件保存在用户本机 E 盘，GitHub 仅在加密 Secrets 中保存自动签名所需副本，不存在于源码、日志或产物中。不要删除或替换签名原件。
