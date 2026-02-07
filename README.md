# Script2VideoE2E

一个简单的脚本转视频应用：输入剧本文本，自动拆分镜头并生成可下载的 MP4 视频。

## 功能

- 支持按行拆分镜头，或使用中文句号自动拆分。
- 识别【角色】与旁白，并映射配音音色。
- 自动分镜（镜头提示词、字幕、预估时长、镜头运动）。
- 画面生成可选，关闭时使用 PPT 文字卡片兜底。
- 基于音频时长对齐镜头，并自动生成 SRT 字幕。
- 使用 FFmpeg 合成镜头、配音、字幕与 BGM。
- 画面生成与配音供应商可配置，默认使用火山引擎占位实现。

## 本地运行

```bash
uv venv
source .venv/bin/activate
uv sync
python app.py
```

浏览器访问 `http://localhost:8000`。

> 需要本机安装 `ffmpeg` 命令行工具才能完成最终视频合成。

## 供应商配置

默认会选择 `volcengine` 作为画面与配音供应商（可通过环境变量覆盖）。

```bash
export IMAGE_PROVIDER=volcengine
export VOICE_PROVIDER=volcengine
```

目前提供 `local` 与 `volcengine` 两种占位实现，后续可在 `app.py` 中补充供应商 SDK 的真实调用逻辑。

## 使用方式

1. 在输入框粘贴或输入剧本文本。
2. 点击「生成视频」。
3. 在预览页播放或下载生成的 MP4 文件。
