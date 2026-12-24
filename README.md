# 文析 · 本地知识助理

把原来的“本地智能文档问答系统”重做成了一款可以直接在桌面使用的 PySide6 应用。它保留了本地文档问答与联网搜索的能力，并加入了一套更完整的多格式资料导入流程。

## 界面预览

> 以下截图使用演示数据，展示当前版本界面。

<p align="center">
  <img src="docs/preview-home.png" width="48%" alt="欢迎页与本地知识库">
  <img src="docs/preview-chat.png" width="48%" alt="智能问答与来源引用">
</p>
<p align="center">
  <img src="docs/preview-import.png" width="58%" alt="多文件同时提问">
  <img src="docs/preview-settings.png" width="30%" alt="模型与联网设置">
</p>

## 最近更新

- 修复侧栏长文件名在知识库滚动区域中反复触发布局，最终导致 `0xC00000FD` 栈溢出的问题。
- 多文件提问改为按文档均衡选取片段，确保每份关联资料都进入模型上下文。
- 支持将多份文件直接拖入主窗口，自动加入本次提问范围，并支持逐个累积。

## 已完成的功能

- **重新设计的桌面界面**
  - 左侧知识库侧栏：可搜索文档列表、片段数量、回收站、聊天记录入口与模型服务状态。
  - 中间问答区：欢迎页快捷提问、用户/助理气泡、Markdown 回答、复制回答、流式输出、停止生成。
  - 右侧顶部：模型状态胶囊与设置入口；窗口尺寸会适配屏幕。
- **本地知识库问答**
  - 回答优先使用本地资料；给出可点击的参考来源，引用编号与回答中的 `[资料 1]` 对应。
  - 保留多轮对话上下文，支持追问；结束时可停止生成。
  - 本地模型使用 Ollama，默认 `qwen2.5:3b`；模型与地址可在设置中修改。
  - 设置中可切换到 DeepSeek 或其他 OpenAI 兼容接口；云端服务需要用户自己的 API Key。
  - 聊天记录自动按日期保存到本地，可从侧栏“聊天记录”恢复。
- **联网增强**
  - 遇到实时问题或本地检索置信度不足时，自动调用 Tavily 联网搜索。
  - 可用底部工具条的“联网增强”开关关闭联网；关闭后只使用本地知识库。
  - 联网失败不会影响本地回答，界面会明确提示本次未能联网。
- **底部多方式导入**
  - “导入数据”菜单支持：
    1. **导入文件**：一次选择多个文件。
    2. **导入文件夹**：递归扫描并批量导入其中的支持文件（单次最多 300 个）。
    3. **粘贴文本**：直接导入会议纪要、笔记、文章文字。
    4. **从网页链接导入**：提取公开网页正文。
  - 支持格式：PDF、Word/WPS（.doc/.docx/.wps）、PowerPoint（.pptx）、Excel（.xlsx）、CSV/TSV、TXT、Markdown、HTML、JSON。
  - 把文件拖到提问框：自动加入知识库并作为本次及后续提问的资料范围。把文件拖到主窗口其他区域：直接拖入的文件同样自动作为资料范围（单次最多关联 4 份，可逐个累积）；拖入文件夹只导入知识库。把文件拖到左侧资料列表：只导入知识库。
  - 单击知识库资料用系统默认程序打开；右键可复制文件名；拖动资料条目到提问框可限定问题引用该资料。
  - 在资料上右键选择“选择多份资料”，可勾选多项后一并移入回收站；也可拖动任一已选条目，将已选资料作为一组附件加入提问框。
  - 从资料条目移除时先放入知识库旁的回收站；可恢复资料，或确认后永久删除/清空。
  - 重复内容的资料会自动跳过；导入完成有汇总提示，失败文件会列明原因。
- **检索与引用**
  - 纯 Python 混合检索：BM25 关键词检索 + 中文 bigram TF-IDF 余弦相似度。
  - 关联多份资料提问时，检索会按文档均衡选取片段，确保每份被拖入/勾选的资料都进入上下文，避免只依据其中一份回答。
  - 不需要 Chroma、PyTorch、LangChain 等重型依赖；PDF 解析只依赖 `pypdf`。
  - 针对表格自动保留“表头：值”的结构，Excel 日期也会转换为可读日期。
- **数据与设置**
  - 所有文档副本、索引与设置都保存在本机用户数据目录。
  - 首次启动自动收录随应用附带的 `data/data.pdf` 示例资料。
  - 设置窗口可以测试 Ollama 连接、刷新模型列表、配置云端服务和 Tavily Key、打开数据目录或导出完整备份。
  - 数据默认保存位置：`%LOCALAPPDATA%\WenXiAssistant`
    - `library.db`：SQLite 文档与切块
    - `files/`：原始文件副本
    - 回收站项目保留在 `library.db` 与 `files/` 中，恢复前不会参与检索
    - `settings.json`：模型与搜索设置
    - `logs/app.log`：运行日志
    - `chats/YYYY-MM-DD/*.json`：本地聊天归档，可直接备份或迁移
  - 高级用法：启动前设置环境变量 `WENXI_DATA_DIR` 可改用其他数据目录（便携模式/测试）。

## 直接使用

安装完成后，桌面上有快捷方式：

```text
文析知识助理
```

双击即可运行。程序本体默认安装在：

```text
%LOCALAPPDATA%\Programs\WenXiAssistant
```

如果该位置不可写，安装脚本会自动改用 `%USERPROFILE%\WenXiAssistant`。桌面快捷方式总是指向实际安装位置。如果快捷方式被误删，可直接运行安装目录下的 `WenXiAssistant.exe`，或运行项目中的 `dist\WenXiAssistant\WenXiAssistant.exe`。

第一次启动前请确认：

1. 本地模式：安装并启动 **Ollama**，下载模型 `ollama pull qwen2.5:3b`。
2. 云端模式：在“设置”选择 DeepSeek / 兼容接口，并填写服务商 API Key。

卸载时删除桌面快捷方式和实际安装目录（`%LOCALAPPDATA%\Programs\WenXiAssistant`，或回退路径 `%USERPROFILE%\WenXiAssistant`）即可。如果想保留已导入的资料，请不要删除数据目录 `%LOCALAPPDATA%\WenXiAssistant`。

## 从源码运行

推荐 Python 3.10 及以上版本（当前环境为 Python 3.10）。

```powershell
cd C:\Users\tongzhihang\Desktop\agent1.0
python -m pip install -r requirements.txt
python main_gui.py
```

当前机器可以直接使用已安装依赖的环境：

```powershell
D:\Anaconda3\envs\rag_agent\python.exe main_gui.py
```

## 重新打包

```powershell
cd C:\Users\tongzhihang\Desktop\agent1.0
python build_desktop.py
```

默认会构建“文件夹模式”的桌面应用（启动更快，也不依赖解压到系统临时目录），并自动完成：

- 构建产物：`dist\WenXiAssistant\`
- 安装到：`%LOCALAPPDATA%\Programs\WenXiAssistant`（不可写时回退到 `%USERPROFILE%\WenXiAssistant`）
- 在桌面创建/更新快捷方式：`文析知识助理.lnk`

也可以使用包装脚本（兼容 Windows PowerShell）：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_desktop.ps1
```

为其他 Windows 电脑构建免 Python 安装的便携目录 ZIP：

```powershell
python build_desktop.py --portable
# 或 powershell -ExecutionPolicy Bypass -File .\build_desktop.ps1 -Portable
```

ZIP 解压后运行 `WenXiAssistant.exe` 即可，不需要在目标电脑安装 Python、PySide6 或 pypdf。若选择 Ollama，目标电脑仍需有 Ollama 和模型；若不希望安装 Ollama，可选择 DeepSeek 等云端接口，但需要网络和个人 API Key。当前便携包不包含数 GB 的本地模型权重。

只构建、不安装到桌面：

```powershell
python build_desktop.py --skip-desktop-copy
```

如果确实需要单文件版本：

```powershell
python build_desktop.py --onefile
```

单文件版会生成 `dist\WenXiAssistant.exe` 并复制为桌面上的 `文析知识助理.exe`。个别安全策略会限制单文件程序向临时目录解压，所以默认推荐文件夹模式。

构建依赖：

```powershell
python -m pip install -r requirements-build.txt
```

## 导入说明与限制

| 类型 | 支持 | 说明 |
| --- | --- | --- |
| PDF | `.pdf` | 可提取文字的 PDF；扫描件/图片型 PDF 需先 OCR |
| Word / WPS Writer | `.docx`, `.doc`, `.wps` | `.docx` 原生解析；旧版 `.doc` / `.wps` 需安装并注册 WPS Office（`.doc` 也可用 Microsoft Word） |
| PowerPoint | `.pptx` | 提取各页幻灯片中的文字；旧版 `.ppt` 不支持 |
| Excel | `.xlsx` | 读取各工作表内容与日期；旧版 `.xls` 不支持 |
| CSV/TSV | `.csv` `.tsv` | 自动识别常见分隔符与中文编码 |
| 文本 | `.txt` `.md` `.markdown` `.json` | 中文编码自动探测 |
| 网页文件 | `.html` `.htm` | 去除脚本、样式后提取正文 |
| 网页链接 | `http(s)://` | 只支持可直接访问的 HTML/文本页面，不支持需要登录、PDF 直链或图片页面 |
| 粘贴文本 | - | 单次不超过约 60 万字 |

单个本地文件上限 120 MB，单个文档提取文字上限约 200 万字。超大资料建议拆分后导入。重复上传相同内容会跳过，不会重复建立索引。

## 隐私说明

- 本地 Ollama 模式下，文档副本、检索索引、聊天记录和对话上下文保存在本机。
- 启用 Tavily 联网搜索时，只向 Tavily 发送问题文本；选择云端大模型时，问题及检索到的相关资料片段会发送给对应服务商。
- 可在设置中关闭联网，或移除 Tavily Key。
- Tavily API Key 不再内置，需在“设置”填写，或通过环境变量 `TAVILY_API_KEY` 提供。

## 架构与目录

```text
main_gui.py                 桌面应用入口
wenxi/
  application.py            启动、日志、主题、翻译与测试钩子
  main_window.py            主窗口、导入任务、拖放与对话框调度
  widgets.py                侧边栏、对话气泡、来源标签、自定义布局
  dialogs.py                设置 / 粘贴文本 / 网页链接对话框
  engine.py                 检索、联网判断、提示词与流式问答
  retriever.py              BM25 + 字符 n-gram TF-IDF 混合检索
  library.py                SQLite 知识库与导入事务
  extractors.py             多格式资料提取
  llm.py                    Ollama 与 Tavily HTTP 客户端
  workers.py                QThread 后台任务
  theme.py                  全局 QSS 主题
  paths.py / config.py / textutils.py / __init__.py
assets/                     Logo、图标与 Qt 中文翻译
data/data.pdf               随应用附带的示例资料
rag_core.py                 兼容旧 RAGSystem 接口的封装
legacy/                     旧版 LangChain 参考实现
stage1_naive_rag.py 等      原项目的学习型示例脚本，保留不改
scripts/make_icons.py       图标生成脚本（开发用）
scripts/version_info.txt    打包版本资源
build_desktop.ps1           打包脚本
```

### 相比原项目的关键改动

- 原来的界面只有一个聊天气泡区域和输入框；现在重构为完整的侧栏 + 问答区 + 底部工具栏布局。
- 原来只能加载固定的 `data/data.pdf`；现在可以导入多类型文件和批量文件夹，并持久化到 SQLite 知识库。
- 原来依赖 HuggingFace 向量模型与 Chroma；新版改为不依赖 GPU 的 BM25 + 字符向量混合检索，安装体积更小，CPU 上启动更快。
- 原来的 ReAct 工具调用来回较慢且小模型容易不稳定；新版把“本地检索 → 判断是否联网 → 带来源生成”做成确定性流程，同时保留联网增强能力和来源标注。
- 旧版 LangChain 代码保存在 `legacy/rag_core_langchain.py`，旧示例脚本仍可使用 `requirements-legacy.txt` 中的环境参考。

## 测试与截图钩子（开发用）

应用支持两个环境变量，便于自动化验证，正常使用不受影响：

```powershell
$env:WENXI_SCREENSHOT = "C:\temp\shot.png"    # 启动后截图并退出
$env:WENXI_TEST_QUERY = "小米是哪一年成立的？" # 启动后自动提问
```

正常使用不需要设置上述变量。
