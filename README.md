# Gobang Studio

Gobang Studio 是一个离线五子棋工作台。支持本地双人、三档电脑对手、黑白执子选择、悔棋、逐手和自动复盘，以及跨对局的棋谱库。

## Windows x64 便携版

解压 Windows ZIP，双击 **GobangStudio.exe**。程序启动本机服务并打开默认浏览器。对弈期间保留程序窗口，关闭窗口可以退出。它使用系统浏览器，运行时自带 Python，无需连外网。可执行文件未签名，Windows 可能显示 SmartScreen 信任提示。

棋谱默认保存在 `%LOCALAPPDATA%\GobangStudio\games.sqlite3`，更新程序或换浏览器不会清空这个文件。备份前退出所有 Gobang Studio 实例，或者在游戏中导出单局 JSON。

## 从源码运行 Web 版

使用 Python 3.10 或更新版本。运行时只使用标准库。

```sh
python3 -m gobang_studio --browser
```

启动后访问 `http://127.0.0.1:8765`。用 `--data PATH` 指定棋谱库，用 `--port PORT` 指定本地端口。Chrome、Edge 等现代浏览器可使用本地引擎离线对弈。本地服务面向单机使用，默认监听回环地址。棋谱库由启动程序的系统用户持有。

## 玩法与迁移

- **自由规则**　双方五连或长连均胜。
- **恰好五连**　双方需要恰好五连，长连仍是有效落子。
- **黑方禁手**　白方五连或长连获胜。黑方按长连判负、恰好五连获胜、四四或三三判负的顺序判断。同一副四的两个胜点只算一副四；三以能扩充为双端可成五的四来识别，扩充点排除长连、已赢和四四。此候选采用明确的本项目规则，未实现完整正式连珠开局协议及递归假活三。
- **复盘**　逐手或自动播放；返回实战可以继续当前局面。从复盘派生会建立独立记录。
- **旧档**　WinForms TXT 的原结果和步序按只读档案保存，原规则标为未知。若要继续，请派生副本并选定规则。2.0 JSON 可直接导入；同源浏览器旧存档可在棋谱库点击找回。文件读取或校验失败会保留当前局面。
- **并发恢复**　两个窗口可开不同棋局。编辑同一局时，后到的过期写入会提示载入最新或另存当前缓存。短时断连时可查看、复盘和导出当前标签页缓存，连接恢复后继续落子。
- **落子反馈**　玩家落子后，电脑先显示思考状态，再单独落子。棋盘工具栏可开关音效。系统启用减少动态效果时仍会标出最后一手与胜方连珠。

## 可选百炼对手

打开「百炼设置」，填入自己的 API Key，选择密钥所属地域。使用工作空间专属网关时填控制台中的工作空间 ID。模型名可直接输入，建议从 `qwen-flash` 开始，重视短响应的场景可以先用它验证连通性；`qwen-plus` 是可选的均衡模型。「测试连接」发送一次真实的试走请求。保存后，在开局的「电脑对手」中选择「阿里云百炼」。 [阿里云 DashScope SDK 配置](https://github.com/dashscope/dashscope-sdk-python/blob/main/docs/zh/guides/configuration.md) · [qwen-flash 模型定义](https://github.com/aliyun/alibabacloud-adbpg-dify-plugin/blob/2a7f5132b9d8430121f034dfb77b4c1a9563e6b7/adbpg_model/models/llm/qwen-flash.yaml)

本地引擎处理直接取胜和紧急封堵，其余回合由百炼从本地筛出的合法候选中选点。密钥留在当前页面内存，模型、地域和工作空间设置可记住。缺少 Key、服务超时或候选之外的回复会由本地引擎接续，棋盘下方会提示原因。百炼调用需要程序所在的机器能访问密钥对应的百炼网关。

## 开发与打包

```sh
python3 -m unittest discover -s tests -v
python3 -m scripts.benchmark_ai --output ai-report.json
python3 -m scripts.build_release
```

`scripts/browser_test.py` 用 Playwright 验证实际包。依赖和 Windows 打包步骤见 [CI](.github/workflows/studio.yml)。Windows 上运行 `python -m scripts.build_windows` 生成便携 ZIP 和独立 SHA-256 校验文件；解压后从 `GobangStudio` 目录启动。

规则与对局状态位于 `gobang_studio/game.py`，电脑择子位于 `ai.py`，SQLite 修订控制位于 `library.py`。前端只负责显示和发起操作。旧 WinForms 项目仍位于 [Gobang/Gobang.sln](Gobang/Gobang.sln)。

[功能对照与回归样例](docs/compatibility.md)
