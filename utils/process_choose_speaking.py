import torch
import numpy as np
from pathlib import Path
import torchaudio

def load_silero_vad_model(device=None):
    """
    Load Silero VAD model with GPU support
    """
    if device is None:
        device = 'cuda' if torch.cuda.is_available() else 'cpu'

    model, utils = torch.hub.load(
        repo_or_dir='snakers4/silero-vad',
        model='silero_vad',
        force_reload=False
    )
    (get_speech_timestamps, save_audio, read_audio, VADIterator, collect_chunks) = utils
    model.to(device)
    model.eval()
    return model, get_speech_timestamps, device

def choose_speaking(audio_array: np.ndarray, origin_sr: int):
    """
    Detect speaking segments using Silero VAD
    Args:
        audio_array: np.ndarray, (samples), or (samples, 2) float32
        origin_sr: int, 原始采样率
    Returns:
        List of dict: [{'start': 秒, 'end': 秒}, ...] 对应原始音频时间
    """

    model, get_speech_timestamps, device = load_silero_vad_model()

    if len(audio_array.shape) == 2 and audio_array.shape[1] == 2:
        audio_array = audio_array.mean(axis=1)

    target_sr = 16000
    if origin_sr != target_sr:
        # 使用 torchaudio 重采样
        audio_tensor = torch.from_numpy(audio_array).float().unsqueeze(0)  # (1, N)
        resampler = torchaudio.transforms.Resample(orig_freq=origin_sr, new_freq=target_sr)
        audio_resampled = resampler(audio_tensor).squeeze(0).to(device)
    else:
        audio_resampled = torch.from_numpy(audio_array).float().to(device)

    speech_timestamps = get_speech_timestamps(audio_resampled, model, sampling_rate=target_sr)
    scale = origin_sr / target_sr
    timestamp = [
        {'start': ts['start'] * scale / origin_sr,
         'end': ts['end']   * scale / origin_sr}
        for ts in speech_timestamps
    ]

    return timestamp

# 测试部分
if __name__ == '__main__':
    from load_media import load_audio
    from load_metadata import meta_audio

    path = Path(__file__).resolve().parent.parent / "demo" / "蔡琴演讲.mp4"

    audio = load_audio(path)
    audio_meta = meta_audio(path)
    origin_sr = audio_meta['sample_rate']
    print(f"Audio shape: {audio.shape}, origin_sr: {origin_sr}")

    time_codes = choose_speaking(audio, origin_sr)
    print("Detected speaking segments:")
    for seg in time_codes:
        print(f"  start: {seg['start']:.3f}s, end: {seg['end']:.3f}s")