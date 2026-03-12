#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
根据 demo 导出的 XML 模板生成用于 Premiere/Pr 的时间线输出文件。
- 读取 demo/demo.xml 作为格式模板，严格保持其标签和结构
- 使用项目的 load_metadata 与 process_choose_speaking 模块获取元数据与时间片段
- 在模板中替换第二组视音频轨道的 clipitem 为检测到的片段
- 输出文件保存为 ./output/output.xml

不使用类封装，保持简洁高效
"""
from pathlib import Path
import xml.etree.ElementTree as ET
from xml.dom import minidom
import copy

# 项目内部模块
import load_media
import load_metadata
import process_choose_speaking

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEMO_TEMPLATE = PROJECT_ROOT / 'demo' / 'demo.xml'
OUTPUT_PATH = PROJECT_ROOT / 'output' / 'output.xml'


def seconds_to_frames(seconds: float, timebase: int) -> int:
    return int(seconds * timebase)


def _pretty_write(root: ET.Element, out_path: Path):
    xml_str = ET.tostring(root, encoding='utf-8')
    dom = minidom.parseString(xml_str)
    pretty = dom.toprettyxml(indent='\t', encoding='utf-8')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, 'wb') as f:
        f.write(pretty)


def _deep_copy_element(elem: ET.Element) -> ET.Element:
    return copy.deepcopy(elem)


def generate_fcpxml_from_template(video_path: Path, time_segments: list, output_path: Path = OUTPUT_PATH, demo_template: Path = DEMO_TEMPLATE):
    """
    使用 demo.xml 模板，替换其中第二组视频/音频轨道的片段为 time_segments，写入 output_path。
    time_segments: list of {'start': seconds, 'end': seconds}
    """
    tree = ET.parse(str(demo_template))
    root = tree.getroot()

    # 更新文件路径（保持 demo 的 pathurl 格式）
    file_elem = root.find('.//file')
    if file_elem is not None:
        pathurl = file_elem.find('pathurl')
        if pathurl is not None:
            normalized = str(video_path).replace('\\', '/').replace(':', '%3A')
            pathurl.text = f'file://localhost/{normalized}'
        name = file_elem.find('name')
        if name is not None:
            name.text = video_path.name

    # 获取视频元数据，计算 timebase 与总帧数
    video_meta = load_metadata.meta_video(video_path)
    audio_meta = load_metadata.meta_audio(video_path)

    # 解析 timebase（模板用 25）
    tb = 25
    if 'time_base' in video_meta:
        tb_str = str(video_meta.get('time_base'))
        if '/' in tb_str:
            parts = tb_str.split('/')
            try:
                tb = int(parts[1])
            except Exception:
                tb = 25
    duration_seconds = float(video_meta.get('duration', 0.0))
    duration_frames = int(duration_seconds * tb) if duration_seconds else int(video_meta.get('nb_frames', 0))

    # 更新 sequence duration 与 name
    seq = root.find('sequence')
    if seq is not None:
        duration_tag = seq.find('duration')
        if duration_tag is not None:
            duration_tag.text = str(duration_frames)
        name_tag = seq.find('name')
        if name_tag is not None:
            name_tag.text = video_path.stem
        # 更新 rate/timebase
        rate = seq.find('rate')
        if rate is not None:
            timebase_tag = rate.find('timebase')
            if timebase_tag is not None:
                timebase_tag.text = str(tb)

    # 计算模板中的 tick_per_frame（pproTicks）比例，尝试从第一个 clipitem 找到 pproTicksOut
    tick_per_frame = None
    first_ppro = root.find('.//clipitem/pproTicksOut')
    if first_ppro is not None and duration_frames:
        try:
            tick_per_frame = int(first_ppro.text) // duration_frames
        except Exception:
            tick_per_frame = 10000000
    else:
        tick_per_frame = 10000000

    # 找到视频 media 下的第二个用于片段的 track（按 demo.xml 结构，此 track 含多个 clipitem）
    media = seq.find('media')
    video = media.find('video')

    # 识别第一个 track 为完整视频（保留原样），第二个 track 替换为片段列表
    video_tracks = video.findall('track')
    if len(video_tracks) < 2:
        raise RuntimeError('模板视频轨道结构不符合预期')
    full_track = video_tracks[0]
    seg_track = video_tracks[1]

    # 在 seg_track 中找到示例 clipitem（用作模板），然后清空已有 clipitem
    sample_clip = None
    for ci in list(seg_track.findall('clipitem')):
        if sample_clip is None:
            sample_clip = _deep_copy_element(ci)
        seg_track.remove(ci)

    # 生成新的 clipitem 列表
    current_pos = 0
    for i, seg in enumerate(time_segments, start=1):
        start_frame = seconds_to_frames(seg['start'], tb)
        end_frame = seconds_to_frames(seg['end'], tb)
        duration_f = end_frame - start_frame

        new_clip = _deep_copy_element(sample_clip) if sample_clip is not None else ET.Element('clipitem')
        # 保持原有 id 命名风格：如果样例存在则复制 id 并修改为递增，否则设定新的 id
        base_id = new_clip.get('id') or f'clipitem-video-{i}'
        new_clip.set('id', f'clipitem-{2 + i - 1}')

        # 更新常见标签
        for tag, text in [
            ('masterclipid', 'masterclip-1'),
            ('name', f"{video_path.stem}_seg{i}"),
            ('duration', str(duration_f)),
            ('start', str(current_pos)),
            ('end', str(current_pos + duration_f)),
            ('in', str(start_frame)),
            ('out', str(end_frame))
        ]:
            el = new_clip.find(tag)
            if el is None:
                el = ET.SubElement(new_clip, tag)
            el.text = text

        # 更新 file 引用
        file_el = new_clip.find('file')
        if file_el is None:
            file_el = ET.SubElement(new_clip, 'file')
            file_el.set('id', 'file-1')
        else:
            file_el.set('id', 'file-1')

        # 更新 pproTicksIn/Out
        ppro_in = new_clip.find('pproTicksIn')
        if ppro_in is None:
            ppro_in = ET.SubElement(new_clip, 'pproTicksIn')
        ppro_out = new_clip.find('pproTicksOut')
        if ppro_out is None:
            ppro_out = ET.SubElement(new_clip, 'pproTicksOut')
        ppro_in.text = str(int(start_frame * tick_per_frame))
        ppro_out.text = str(int(end_frame * tick_per_frame))

        # 保持其它字段（logginginfo/colorinfo/labels）若无则添加最小占位
        if new_clip.find('logginginfo') is None:
            ET.SubElement(new_clip, 'logginginfo')
        if new_clip.find('colorinfo') is None:
            ET.SubElement(new_clip, 'colorinfo')
        if new_clip.find('labels') is None:
            ET.SubElement(new_clip, 'labels')

        seg_track.append(new_clip)
        current_pos += duration_f

    # 处理音频轨道：找到 media/audio 下，替换用于片段的那些 clipitem（保持与视频片段数一致）
    audio = media.find('audio')
    audio_tracks = audio.findall('track')
    # 有些模板中会用多个 exploded tracks，我们选中包含 clipitem 的两个 track 用于替换片段
    # 找到第一个含 clipitem 的音频 track 组作为参考样例
    sample_audio_clip = None
    for t in audio_tracks:
        for ci in list(t.findall('clipitem')):
            sample_audio_clip = _deep_copy_element(ci)
            break
        if sample_audio_clip is not None:
            break

    # 清空所有 audio tracks 中的 clipitem（只会在后面添加到首几个 track 中）
    for t in audio_tracks:
        for ci in list(t.findall('clipitem')):
            t.remove(ci)

    # 将片段 clipitem 添加到前两个可用音轨（以与模板输出匹配的方式添加）
    # 如果模板中存在多个音频输出 track，我们将把每个片段复制到每个输出 track 中以匹配 demo.xml 的多副本结构
    target_audio_tracks = audio_tracks[:4] if len(audio_tracks) >= 4 else audio_tracks

    for idx, seg in enumerate(time_segments, start=1):
        start_frame = seconds_to_frames(seg['start'], tb)
        end_frame = seconds_to_frames(seg['end'], tb)
        duration_f = end_frame - start_frame

        for track_index, track in enumerate(target_audio_tracks, start=1):
            new_a_clip = _deep_copy_element(sample_audio_clip) if sample_audio_clip is not None else ET.Element('clipitem')
            # id 命名尽量与 demo 中类似：clipitem-8 ... 保持唯一
            new_a_clip.set('id', f'clipitem-{8 + (idx - 1)}')

            # 更新字段
            for tag, text in [
                ('masterclipid', 'masterclip-1'),
                ('name', f"{video_path.stem}.mp4"),
                ('duration', str(duration_f)),
                ('start', str(0 if track_index != 1 else sum(seconds_to_frames(s['end'] - s['start'], tb) for s in time_segments[:idx-1]))),
                ('end', str(duration_f if track_index != 1 else sum(seconds_to_frames(s['end'] - s['start'], tb) for s in time_segments[:idx]))),
                ('in', str(start_frame)),
                ('out', str(end_frame))
            ]:
                el = new_a_clip.find(tag)
                if el is None:
                    el = ET.SubElement(new_a_clip, tag)
                el.text = text

            file_el = new_a_clip.find('file')
            if file_el is None:
                file_el = ET.SubElement(new_a_clip, 'file')
                file_el.set('id', 'file-1')
            else:
                file_el.set('id', 'file-1')

            # pproTicks
            ppro_in = new_a_clip.find('pproTicksIn')
            if ppro_in is None:
                ppro_in = ET.SubElement(new_a_clip, 'pproTicksIn')
            ppro_out = new_a_clip.find('pproTicksOut')
            if ppro_out is None:
                ppro_out = ET.SubElement(new_a_clip, 'pproTicksOut')
            ppro_in.text = str(int(start_frame * tick_per_frame))
            ppro_out.text = str(int(end_frame * tick_per_frame))

            track.append(new_a_clip)

    # 写回文件
    _pretty_write(root, output_path)
    return output_path


if __name__ == '__main__':
    # 使用示例视频，读取音频并运行 VAD 得到段落，然后生成 output.xml
    demo_video = PROJECT_ROOT / 'demo' / '20260304_C0367.MP4'

    # 读取音频并获取采样率
    audio = load_media.load_audio(demo_video)
    meta = load_metadata.meta_audio(demo_video)
    sr = meta.get('sample_rate', 44100)

    # 使用项目的 VAD 模块检测语音片段
    segments = process_choose_speaking.choose_speaking(audio, sr)

    out = generate_fcpxml_from_template(demo_video, segments, OUTPUT_PATH, DEMO_TEMPLATE)
    print(f"生成文件: {out}")
