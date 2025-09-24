from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class TranscriptionSegment:
    """表示转录的一个片段"""
    start_time: float  # 开始时间（秒）
    end_time: float    # 结束时间（秒）
    text: str         # 转录文本
    confidence: Optional[float] = None  # 置信度（0-1）


class ASRBackend(ABC):
    """ASR后端的抽象基类"""

    def __init__(self, config: Dict[str, Any]):
        """
        初始化ASR后端

        Args:
            config: 配置字典，包含API密钥等信息
        """
        self.config = config

    @abstractmethod
    def transcribe_audio(self, audio_file_path: str, language: Optional[str] = None) -> List[TranscriptionSegment]:
        """
        转录音频文件

        Args:
            audio_file_path: 音频文件路径
            language: 语言代码（可选）

        Returns:
            转录片段列表

        Raises:
            ASRException: 转录失败时抛出
        """
        pass

    @abstractmethod
    def get_supported_formats(self) -> List[str]:
        """
        获取支持的音频格式列表

        Returns:
            支持的音频格式列表，如['mp3', 'wav', 'flac']
        """
        pass

    @abstractmethod
    def get_supported_languages(self) -> List[str]:
        """
        获取支持的语言列表

        Returns:
            支持的语言代码列表，如['zh-CN', 'en-US']
        """
        pass


class ASRException(Exception):
    """ASR相关异常"""
    pass