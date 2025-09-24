import os
from typing import List
from ..asr_backends.base import TranscriptionSegment


def format_time(seconds: float) -> str:
    """
    将秒数转换为SRT时间格式 (HH:MM:SS,mmm)

    Args:
        seconds: 时间（秒）

    Returns:
        SRT格式的时间字符串
    """
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    milliseconds = int((secs % 1) * 1000)
    secs = int(secs)

    return f"{hours:02d}:{minutes:02d}:{secs:02d},{milliseconds:03d}"


def merge_segments(segments: List[TranscriptionSegment], max_duration: float = 5.0, max_chars: int = 80) -> List[TranscriptionSegment]:
    """
    合并转录片段以创建更适合SRT的字幕段落

    Args:
        segments: 原始转录片段列表
        max_duration: 单个字幕的最大持续时间（秒）
        max_chars: 单个字幕的最大字符数

    Returns:
        合并后的转录片段列表
    """
    if not segments:
        return []

    merged_segments = []
    current_segment = None

    for segment in segments:
        if not segment.text.strip():
            continue

        if current_segment is None:
            # 开始新的段落
            current_segment = TranscriptionSegment(
                start_time=segment.start_time,
                end_time=segment.end_time,
                text=segment.text.strip(),
                confidence=segment.confidence
            )
        else:
            # 检查是否应该合并到当前段落
            new_text = current_segment.text + " " + segment.text.strip()
            duration = segment.end_time - current_segment.start_time

            if (len(new_text) <= max_chars and
                duration <= max_duration and
                segment.start_time - current_segment.end_time <= 1.0):  # 间隔不超过1秒
                # 合并到当前段落
                current_segment.text = new_text
                current_segment.end_time = segment.end_time
                if current_segment.confidence and segment.confidence:
                    current_segment.confidence = (current_segment.confidence + segment.confidence) / 2
            else:
                # 保存当前段落，开始新段落
                merged_segments.append(current_segment)
                current_segment = TranscriptionSegment(
                    start_time=segment.start_time,
                    end_time=segment.end_time,
                    text=segment.text.strip(),
                    confidence=segment.confidence
                )

    # 添加最后一个段落
    if current_segment:
        merged_segments.append(current_segment)

    return merged_segments


def generate_srt(segments: List[TranscriptionSegment], output_path: str, merge_segments_flag: bool = True) -> None:
    """
    生成SRT字幕文件

    Args:
        segments: 转录片段列表
        output_path: 输出文件路径
        merge_segments_flag: 是否合并片段以创建更好的字幕

    Raises:
        IOError: 文件写入失败时抛出
    """
    try:
        # 如果需要，合并片段
        if merge_segments_flag:
            segments = merge_segments(segments)

        # 过滤空文本片段
        segments = [seg for seg in segments if seg.text.strip()]

        if not segments:
            raise ValueError("No valid segments to generate SRT file")

        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        with open(output_path, 'w', encoding='utf-8') as f:
            for i, segment in enumerate(segments, 1):
                # SRT格式：
                # 序号
                # 时间范围
                # 文本内容
                # 空行
                f.write(f"{i}\n")
                f.write(f"{format_time(segment.start_time)} --> {format_time(segment.end_time)}\n")
                f.write(f"{segment.text.strip()}\n")
                f.write("\n")

        print(f"SRT file generated successfully: {output_path}")
        print(f"Total segments: {len(segments)}")

    except Exception as e:
        raise IOError(f"Failed to generate SRT file: {str(e)}")


def validate_srt_segments(segments: List[TranscriptionSegment]) -> List[str]:
    """
    验证SRT片段的有效性

    Args:
        segments: 转录片段列表

    Returns:
        警告信息列表
    """
    warnings = []

    if not segments:
        warnings.append("No segments provided")
        return warnings

    for i, segment in enumerate(segments):
        # 检查时间有效性
        if segment.start_time < 0:
            warnings.append(f"Segment {i+1}: Start time is negative ({segment.start_time})")

        if segment.end_time <= segment.start_time:
            warnings.append(f"Segment {i+1}: End time ({segment.end_time}) should be after start time ({segment.start_time})")

        # 检查文本内容
        if not segment.text.strip():
            warnings.append(f"Segment {i+1}: Empty text content")

        # 检查文本长度
        if len(segment.text) > 100:
            warnings.append(f"Segment {i+1}: Text is very long ({len(segment.text)} chars), may not display well")

        # 检查持续时间
        duration = segment.end_time - segment.start_time
        if duration > 10:
            warnings.append(f"Segment {i+1}: Very long duration ({duration:.1f}s), may be hard to read")
        elif duration < 0.5:
            warnings.append(f"Segment {i+1}: Very short duration ({duration:.1f}s), may flash too quickly")

    # 检查重叠
    for i in range(len(segments) - 1):
        if segments[i].end_time > segments[i+1].start_time:
            warnings.append(f"Segments {i+1} and {i+2}: Time overlap detected")

    return warnings