from __future__ import annotations

import os
import textwrap
import uuid
from datetime import datetime

from dataclasses import dataclass

from flask import Flask, redirect, render_template, request, send_from_directory, url_for
from moviepy.editor import ImageClip, concatenate_videoclips
from PIL import Image, ImageDraw, ImageFont

APP_ROOT = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(APP_ROOT, "static", "outputs")

app = Flask(__name__)


@dataclass(frozen=True)
class ProviderConfig:
    image_provider: str
    voice_provider: str


def load_provider_config() -> ProviderConfig:
    image_provider = os.environ.get("IMAGE_PROVIDER", "volcengine")
    voice_provider = os.environ.get("VOICE_PROVIDER", "volcengine")
    return ProviderConfig(image_provider=image_provider, voice_provider=voice_provider)


class BaseProvider:
    name = "base"

    def generate_image(self, text: str, size: tuple[int, int]) -> Image.Image:
        raise NotImplementedError

    def generate_voice(self, text: str) -> None:
        return None


class LocalProvider(BaseProvider):
    name = "local"

    def generate_image(self, text: str, size: tuple[int, int]) -> Image.Image:
        return render_scene_image(text, size=size)


class VolcengineProvider(BaseProvider):
    name = "volcengine"

    def generate_image(self, text: str, size: tuple[int, int]) -> Image.Image:
        # Placeholder: integrate Volcengine image generation here.
        return render_scene_image(text, size=size)

    def generate_voice(self, text: str) -> None:
        # Placeholder: integrate Volcengine TTS here.
        return None


PROVIDERS: dict[str, BaseProvider] = {
    "local": LocalProvider(),
    "volcengine": VolcengineProvider(),
}


def ensure_output_dir() -> None:
    os.makedirs(OUTPUT_DIR, exist_ok=True)


def split_script(script: str) -> list[str]:
    lines = [line.strip() for line in script.splitlines() if line.strip()]
    if len(lines) > 1:
        return lines
    if not script.strip():
        return []
    sentences = [part.strip() for part in script.replace("\n", " ").split("。") if part.strip()]
    if sentences:
        return [sentence + "。" for sentence in sentences]
    return [script.strip()]


def render_scene_image(text: str, size: tuple[int, int] = (1280, 720)) -> Image.Image:
    image = Image.new("RGB", size, color=(16, 24, 32))
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    margin = 80

    wrapped_lines: list[str] = []
    for line in text.splitlines() or [text]:
        wrapped_lines.extend(textwrap.wrap(line, width=32))
    text_block = "\n".join(wrapped_lines)

    text_bbox = draw.multiline_textbbox((0, 0), text_block, font=font, spacing=8)
    text_width = text_bbox[2] - text_bbox[0]
    text_height = text_bbox[3] - text_bbox[1]

    x = max(margin, (size[0] - text_width) // 2)
    y = max(margin, (size[1] - text_height) // 2)

    draw.multiline_text((x, y), text_block, fill=(235, 242, 255), font=font, spacing=8)
    return image


def resolve_provider(name: str, fallback: str) -> BaseProvider:
    if name in PROVIDERS:
        return PROVIDERS[name]
    return PROVIDERS[fallback]


def build_video(
    scenes: list[str],
    image_provider_name: str,
    voice_provider_name: str,
    fallback_config: ProviderConfig,
) -> str:
    ensure_output_dir()
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    filename = f"video_{timestamp}_{uuid.uuid4().hex[:8]}.mp4"
    output_path = os.path.join(OUTPUT_DIR, filename)

    clips = []
    image_provider = resolve_provider(image_provider_name, fallback_config.image_provider)
    voice_provider = resolve_provider(voice_provider_name, fallback_config.voice_provider)
    for scene in scenes:
        image = image_provider.generate_image(scene, size=(1280, 720))
        voice_provider.generate_voice(scene)
        clip = ImageClip(image).set_duration(3)
        clips.append(clip)

    final_clip = concatenate_videoclips(clips, method="compose")
    final_clip.write_videofile(output_path, fps=24, codec="libx264", audio=False, verbose=False)
    final_clip.close()
    return filename


@app.route("/", methods=["GET"])
def index() -> str:
    config = load_provider_config()
    return render_template(
        "index.html",
        image_provider=config.image_provider,
        voice_provider=config.voice_provider,
        providers=sorted(PROVIDERS.keys()),
    )


@app.route("/generate", methods=["POST"])
def generate() -> str:
    script = request.form.get("script", "").strip()
    image_provider = request.form.get("image_provider", "").strip() or load_provider_config().image_provider
    voice_provider = request.form.get("voice_provider", "").strip() or load_provider_config().voice_provider
    scenes = split_script(script)
    if not scenes:
        return render_template(
            "index.html",
            error="请输入剧本内容后再生成。",
            script=script,
            image_provider=image_provider,
            voice_provider=voice_provider,
            providers=sorted(PROVIDERS.keys()),
        )

    filename = build_video(
        scenes,
        image_provider_name=image_provider,
        voice_provider_name=voice_provider,
        fallback_config=load_provider_config(),
    )
    return redirect(url_for("preview", filename=filename))


@app.route("/preview/<filename>", methods=["GET"])
def preview(filename: str) -> str:
    return render_template("preview.html", filename=filename)


@app.route("/outputs/<filename>", methods=["GET"])
def outputs(filename: str):
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    ensure_output_dir()
    app.run(host="0.0.0.0", port=8000, debug=True)
