# Gobang Studio

Gobang Studio 是一款离线五子棋工作台。支持本地双人、人机对战、落子提示、悔棋、逐手与自动复盘，以及棋谱导入和导出。浏览器会自动保存当前对局。

## 快速开始

需要 Python 3.10 或更高版本，以及支持 JavaScript 的现代浏览器。运行时只使用 Python 标准库。

```sh
python3 -m gobang_studio
```

在浏览器打开 <http://127.0.0.1:8765>。Windows 可将 `python3` 替换为 `py -3`。端口被占用时，可通过 `--port 8766` 指定端口。棋盘支持方向键移动焦点，按 Enter 或空格落子。

- **规则**　自由五子棋允许五连或长连获胜。恰好五连模式要求任一方向正好五子，长连仍可落子。
- **电脑难度**　三个档位均优先处理立即获胜和紧急封堵。入门偏向直接进攻，标准按攻防棋形评分，进阶在候选位置中限时搜索对手应手。
- **悔棋和复盘**　双人模式撤回一手。人机模式通常撤回一轮，若人类最后一手直接获胜则只撤回该手。复盘浏览历史位置，回到最新局面即可继续落子。
- **棋谱迁移**　支持新版 JSON 和旧版 WinForms TXT。导入旧档时迁移对战模式和落子顺序，按自由五子棋重新判定结果。旧版禁手判罚和背景图属于 WinForms 版本。

原 C# WinForms 解决方案保存在 [Gobang/Gobang.sln](Gobang/Gobang.sln)，可在支持 .NET Framework 4.6.1 的 Visual Studio 中打开。

## 开发和验证

`gobang_studio/game.py` 负责规则和棋谱校验，`ai.py` 负责电脑择子，`server.py` 提供静态页面和无状态 JSON API。前端位于 `gobang_studio/web/`。对局记录保存在客户端，服务端通过重放记录校验请求和生成下一局面。

```sh
python3 -m unittest discover -s tests -v
python3 -m scripts.build_release
```

## 分发

构建生成 `dist/gobang-studio-2.0.0.pyz` 和对应的 `.sha256` 校验文件。两者可作为版本发布附件。用户下载后可直接运行：

```sh
python3 gobang-studio-2.0.0.pyz
```

在下载目录用 `sha256sum -c gobang-studio-2.0.0.pyz.sha256` 验证文件。软件默认只监听本机接口，适用于个人本地使用。浏览器自动保存受当前浏览器配置和站点地址约束，跨设备使用时请导出棋谱。
