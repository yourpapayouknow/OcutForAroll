import subprocess
import numpy as np
from pathlib import Path
import json

FFMPEG_BIN = Path(__file__).parent / "ffmpeg" / "bin" / "ffmpeg.exe"
FFPROBE_BIN = Path(__file__).parent / "ffmpeg" / "bin" / "ffprobe.exe"


def load_video(path_media):
    """
       使用ffmpeg读取视频帧数据，返回一个numpy数组。
       Returns shape: (num_frames, height, width, 3)
    """
    path_media = str(path_media)
    # 1. 使用 ffprobe 获取视频宽高，用于numpy开辟内存
    cmd_probe = [
        str(FFPROBE_BIN),
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        path_media
    ]
    proc = subprocess.run(cmd_probe, capture_output=True, text=True)
    info = json.loads(proc.stdout)
    # 提取视频流的宽高信息
    for s in info['streams']:
        if s['codec_type'] == 'video':
            width = int(s['width'])
            height = int(s['height'])
            break
    else:
        raise RuntimeError("No video stream found.")

    # 2. 使用 ffmpeg 以 rawvideo 格式读取帧数据
    cmd_ffmpeg = [
        str(FFMPEG_BIN),
        "-i", path_media,
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-"
    ]
    pipe = subprocess.Popen(cmd_ffmpeg, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_size = width * height * 3
    frames = []
    while True:
        raw_frame = pipe.stdout.read(frame_size)
        if len(raw_frame) < frame_size:
            break
        frame = np.frombuffer(raw_frame, dtype=np.uint8).reshape((height, width, 3))
        frames.append(frame)
    pipe.stdout.close()
    pipe.wait()

    if len(frames) == 0:
        return np.empty((0, height, width, 3), dtype=np.uint8)
    return np.stack(frames)

def load_audio(path_media):
    """
    使用ffmpeg读取音频数据，返回一个numpy数组。
    Returns shape: (num_samples, 2) if stereo.
    """
    path_media = str(path_media)

    cmd_ffmpeg = [
        str(FFMPEG_BIN),
        "-i", path_media,
        "-f", "f32le",  # 32-bit float PCM
        "-ac", "2",  # 双声道
        "-acodec", "pcm_f32le",
        "-"
    ]
    pipe = subprocess.Popen(cmd_ffmpeg, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    raw_audio = pipe.stdout.read()
    pipe.stdout.close()
    pipe.wait()
    audio_array = np.frombuffer(raw_audio, dtype=np.float32).reshape(-1, 2)  # 双声道
    return audio_array

# test
if __name__ == '__main__':

    path = Path(__file__).resolve().parent.parent / "demo" / "蔡琴演讲.mp4"

    # 测试视频读取
    video = load_video(path)
    print("Video loaded!")
    print("Video shape:", video.shape)  # (frames, height, width, 3)

    # 测试音频读取（双声道）
    audio = load_audio(path)
    print("Audio loaded!")
    print("Audio shape:", audio.shape)  # (samples, 2)
