from __future__ import annotations

import os
import textwrap
import uuid
from datetime import datetime

from dataclasses import dataclass
import shutil
import subprocess
import tempfile
import wave

from flask import Flask, redirect, render_template, request, send_from_directory, url_for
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


@dataclass
class ScriptLine:
    role: str
    text: str
    is_narration: bool


@dataclass
class Scene:
    index: int
    prompt: str
    subtitle: str
    est_duration: float
    motion: str
    role: str
    voice: str
    audio_path: str | None = None
    duration: float | None = None


STYLE_PRESETS = {
    "realistic": {"bg": (15, 23, 42), "fg": (235, 242, 255)},
    "anime": {"bg": (32, 16, 48), "fg": (255, 232, 248)},
    "mg": {"bg": (12, 42, 46), "fg": (214, 255, 246)},
    "ppt": {"bg": (245, 247, 250), "fg": (30, 41, 59)},
}

MOTION_PRESETS = ["推近", "拉远", "平移", "摇镜", "静止"]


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


def parse_script(script: str) -> list[ScriptLine]:
    lines = split_script(script)
    parsed: list[ScriptLine] = []
    for line in lines:
        role = "旁白"
        text = line
        if line.startswith("【") and "】" in line:
            role, text = line.split("】", 1)
            role = role.replace("【", "").strip() or "旁白"
            text = text.strip()
        is_narration = role in {"旁白", "叙述", "Narrator"}
        parsed.append(ScriptLine(role=role, text=text, is_narration=is_narration))
    return parsed


def render_scene_image(
    text: str,
    size: tuple[int, int] = (1280, 720),
    style: str = "ppt",
) -> Image.Image:
    style_config = STYLE_PRESETS.get(style, STYLE_PRESETS["ppt"])
    image = Image.new("RGB", size, color=style_config["bg"])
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

    draw.multiline_text((x, y), text_block, fill=style_config["fg"], font=font, spacing=8)
    return image


def estimate_duration(text: str, chars_per_second: float = 6.0) -> float:
    if not text:
        return 2.0
    duration = max(2.0, len(text) / chars_per_second)
    return round(duration, 2)


def choose_motion(index: int) -> str:
    return MOTION_PRESETS[index % len(MOTION_PRESETS)]


def map_voice(role: str) -> str:
    if role in {"旁白", "叙述", "Narrator"}:
        return "narrator_female"
    return f"{role}_neutral"


def generate_silent_wav(path: str, duration: float, sample_rate: int = 22050) -> None:
    frames = int(duration * sample_rate)
    with wave.open(path, "w") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b"\x00\x00" * frames)


def get_wav_duration(path: str) -> float:
    with wave.open(path, "rb") as wav_file:
        frames = wav_file.getnframes()
        rate = wav_file.getframerate()
        return frames / float(rate)


def format_srt_time(seconds: float) -> str:
    milliseconds = int(seconds * 1000)
    hours, remainder = divmod(milliseconds, 3600 * 1000)
    minutes, remainder = divmod(remainder, 60 * 1000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def build_srt(scenes: list[Scene], output_path: str) -> None:
    current = 0.0
    lines = []
    for idx, scene in enumerate(scenes, start=1):
        duration = scene.duration or scene.est_duration
        start = format_srt_time(current)
        end = format_srt_time(current + duration)
        lines.append(str(idx))
        lines.append(f"{start} --> {end}")
        lines.append(scene.subtitle)
        lines.append("")
        current += duration
    with open(output_path, "w", encoding="utf-8") as srt_file:
        srt_file.write("\n".join(lines))


def resolve_provider(name: str, fallback: str) -> BaseProvider:
    if name in PROVIDERS:
        return PROVIDERS[name]
    return PROVIDERS[fallback]


def auto_storyboard(lines: list[ScriptLine]) -> list[Scene]:
    scenes: list[Scene] = []
    for index, entry in enumerate(lines):
        prompt = entry.text if entry.text else "空镜头"
        subtitle = f"{entry.role}：{entry.text}" if not entry.is_narration else entry.text
        scenes.append(
            Scene(
                index=index + 1,
                prompt=prompt,
                subtitle=subtitle,
                est_duration=estimate_duration(entry.text),
                motion=choose_motion(index),
                role=entry.role,
                voice=map_voice(entry.role),
            )
        )
    return scenes


def render_scene_asset(
    scene: Scene,
    output_path: str,
    provider: BaseProvider,
    style: str,
    enable_generation: bool,
) -> None:
    if enable_generation:
        image = provider.generate_image(scene.prompt, size=(1280, 720))
    else:
        image = render_scene_image(scene.subtitle or scene.prompt, size=(1280, 720), style=style)
    image.save(output_path, format="PNG")


def render_voice_asset(
    scene: Scene,
    output_path: str,
    provider: BaseProvider,
) -> None:
    provider.generate_voice(scene.prompt)
    generate_silent_wav(output_path, scene.est_duration)


def build_video(
    script: str,
    image_provider_name: str,
    voice_provider_name: str,
    fallback_config: ProviderConfig,
    style: str,
    enable_generation: bool,
    bgm_path: str | None,
) -> str:
    ensure_output_dir()
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    filename = f"video_{timestamp}_{uuid.uuid4().hex[:8]}.mp4"
    output_path = os.path.join(OUTPUT_DIR, filename)
    temp_dir = tempfile.mkdtemp(prefix="script2video_", dir=OUTPUT_DIR)

    lines = parse_script(script)
    scenes = auto_storyboard(lines)
    image_provider = resolve_provider(image_provider_name, fallback_config.image_provider)
    voice_provider = resolve_provider(voice_provider_name, fallback_config.voice_provider)

    scene_video_paths: list[str] = []
    try:
        for scene in scenes:
            image_path = os.path.join(temp_dir, f"scene_{scene.index:03d}.png")
            audio_path = os.path.join(temp_dir, f"scene_{scene.index:03d}.wav")
            render_scene_asset(scene, image_path, image_provider, style, enable_generation)
            render_voice_asset(scene, audio_path, voice_provider)
            scene.audio_path = audio_path
            scene.duration = get_wav_duration(audio_path)

            video_path = os.path.join(temp_dir, f"scene_{scene.index:03d}.mp4")
            cmd = [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-i",
                image_path,
                "-i",
                audio_path,
                "-c:v",
                "libx264",
                "-t",
                f"{scene.duration:.2f}",
                "-pix_fmt",
                "yuv420p",
                "-shortest",
                video_path,
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            scene_video_paths.append(video_path)

        concat_list_path = os.path.join(temp_dir, "concat.txt")
        with open(concat_list_path, "w", encoding="utf-8") as concat_file:
            for path in scene_video_paths:
                concat_file.write(f"file '{path}'\n")

        merged_path = os.path.join(temp_dir, "merged.mp4")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                concat_list_path,
                "-c",
                "copy",
                merged_path,
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        srt_path = os.path.join(temp_dir, "subtitles.srt")
        build_srt(scenes, srt_path)

        ffmpeg_cmd = ["ffmpeg", "-y", "-i", merged_path]
        if bgm_path:
            ffmpeg_cmd += [
                "-i",
                bgm_path,
                "-filter_complex",
                "[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                "-map",
                "0:v",
                "-map",
                "[aout]",
            ]
        ffmpeg_cmd += [
            "-vf",
            f"subtitles={srt_path}",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-shortest",
            output_path,
        ]
        subprocess.run(ffmpeg_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    return filename


@app.route("/", methods=["GET"])
def index() -> str:
    config = load_provider_config()
    return render_template(
        "index.html",
        image_provider=config.image_provider,
        voice_provider=config.voice_provider,
        providers=sorted(PROVIDERS.keys()),
        styles=sorted(STYLE_PRESETS.keys()),
        style="ppt",
        enable_generation=False,
    )


@app.route("/generate", methods=["POST"])
def generate() -> str:
    script = request.form.get("script", "").strip()
    image_provider = request.form.get("image_provider", "").strip() or load_provider_config().image_provider
    voice_provider = request.form.get("voice_provider", "").strip() or load_provider_config().voice_provider
    style = request.form.get("style", "ppt").strip() or "ppt"
    enable_generation = request.form.get("enable_generation") == "on"
    bgm_file = request.files.get("bgm")
    bgm_path = None
    if bgm_file and bgm_file.filename:
        ensure_output_dir()
        bgm_path = os.path.join(OUTPUT_DIR, f"bgm_{uuid.uuid4().hex[:8]}_{bgm_file.filename}")
        bgm_file.save(bgm_path)

    if not split_script(script):
        return render_template(
            "index.html",
            error="请输入剧本内容后再生成。",
            script=script,
            image_provider=image_provider,
            voice_provider=voice_provider,
            providers=sorted(PROVIDERS.keys()),
            styles=sorted(STYLE_PRESETS.keys()),
            style=style,
            enable_generation=enable_generation,
        )

    filename = build_video(
        script,
        image_provider_name=image_provider,
        voice_provider_name=voice_provider,
        fallback_config=load_provider_config(),
        style=style,
        enable_generation=enable_generation,
        bgm_path=bgm_path,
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
