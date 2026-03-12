import subprocess
from pathlib import Path
import json

FFMPEG_BIN = Path(__file__).parent / "ffmpeg" / "bin" / "ffmpeg.exe"
FFPROBE_BIN = Path(__file__).parent / "ffmpeg" / "bin" / "ffprobe.exe"

def meta_video(path_media):
    """
        从视频文件中提取元数据，
        Returns a dictionary with:
            width, height, codec_name, avg_frame_rate, time_base, nb_frames, duration
    """
    path_media = str(path_media)

    cmd = [
        str(FFPROBE_BIN),
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        path_media
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    info = json.loads(proc.stdout)
    for stream in info['streams']:
        if stream['codec_type'] == 'video':
            # 把常用关键信息提取出来
            meta = {
                "width": int(stream.get("width", 0)),
                "height": int(stream.get("height", 0)),
                "codec_name": stream.get("codec_name", ""),
                "avg_frame_rate": stream.get("avg_frame_rate", "0/1"),
                "time_base": stream.get("time_base", "1/1"),
                "nb_frames": int(stream.get("nb_frames", 0)) if stream.get("nb_frames") else 0,
                "duration": float(stream.get("duration", 0.0)) if stream.get("duration") else 0.0
            }
            return meta

    return {}

def meta_audio(path_media):
    """
    从音频文件中提取音频流的元数据，
    Returns a dictionary with:
        codec_name, sample_rate, channels, duration, bit_rate
    """
    path_media = str(path_media)

    cmd = [
        str(FFPROBE_BIN),
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        path_media
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    info = json.loads(proc.stdout)
    for stream in info['streams']:
        if stream['codec_type'] == 'audio':
            meta = {
                "codec_name": stream.get("codec_name", ""),
                "sample_rate": int(stream.get("sample_rate", 0)),
                "channels": int(stream.get("channels", 0)),
                "duration": float(stream.get("duration", 0.0)) if stream.get("duration") else 0.0,
                "bit_rate": int(stream.get("bit_rate", 0)) if stream.get("bit_rate") else 0
            }
            return meta

    return {}

# test
if __name__ == "__main__":
    path = Path(__file__).resolve().parent.parent / "demo" / "蔡琴演讲.mp4"

    video_meta = meta_video(path)
    audio_meta = meta_audio(path)

    print("Video metadata:", video_meta)
    print("Audio metadata:", audio_meta)

