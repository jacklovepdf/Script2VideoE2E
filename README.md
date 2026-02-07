# Script2VideoE2E

一个简单的脚本转视频应用：输入剧本文本，自动拆分镜头并生成可下载的 MP4 视频。

## 功能

- 支持按行拆分镜头，或使用中文句号自动拆分。
- 每个镜头生成文本画面并合成为视频。
- 生成结果支持预览与下载。
- 画面生成与配音供应商可配置，默认使用火山引擎占位实现。

## 本地运行

```bash
uv venv
source .venv/bin/activate
uv sync
python app.py
```

浏览器访问 `http://localhost:8000`。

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
