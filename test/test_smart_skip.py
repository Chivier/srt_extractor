#!/usr/bin/env python3
"""测试SRT重复检查功能"""

from pathlib import Path

from helpers import PROJECT_ROOT, reset_environment
from src.utils.batch_processor import BatchProcessor


reset_environment()

def test_smart_skip():
    """测试智能跳过功能"""

    # 创建一个虚拟的ASR后端
    class DummyASR:
        def get_supported_formats(self):
            return ['mp3', 'wav', 'flac']

    # 创建批量处理器
    processor = BatchProcessor(DummyASR(), max_workers=1)

    # 测试音频文件和SRT文件路径
    audio_file = Path.home() / "Downloads" / "ZRR" / "mp3" / "火中的权杖，沉默的温柔——《亵渎》-[P1]亵渎.mp3"
    srt_file = PROJECT_ROOT / "srt_files" / "火中的权杖，沉默的温柔——《亵渎》-[P1]亵渎.srt"

    print("Testing SRT duplicate detection...")
    print(f"Audio file: {audio_file}")
    print(f"SRT file: {srt_file}")
    print()

    # 获取音频时长
    duration = processor._get_audio_duration(str(audio_file))
    print(f"Audio duration: {duration} seconds")

    # 获取SRT最后时间戳
    last_timestamp = processor._get_srt_last_timestamp(str(srt_file))
    print(f"SRT last timestamp: {last_timestamp} seconds")

    # 检查是否应该跳过
    should_skip, reason = processor._should_skip_transcription(str(audio_file), str(srt_file))
    print(f"Should skip: {should_skip}")
    print(f"Reason: {reason}")

if __name__ == '__main__':
    test_smart_skip()
