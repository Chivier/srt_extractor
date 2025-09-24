import os
from typing import List, Dict, Any, Optional
import requests
from .base import ASRBackend, TranscriptionSegment, ASRException


class OpenAIWhisperASR(ASRBackend):
    """OpenAI Whisper API后端实现"""

    def __init__(self, config: Dict[str, Any]):
        """
        初始化OpenAI Whisper ASR

        Args:
            config: 配置字典，需要包含:
                - api_key: OpenAI API密钥
                - model: 模型名称（可选，默认为'whisper-1'）
                - base_url: API基础URL（可选，默认为OpenAI官方）
        """
        super().__init__(config)
        self.api_key = config.get('api_key')
        self.model = config.get('model', 'whisper-1')
        self.base_url = config.get('base_url', 'https://api.openai.com/v1')

        if not self.api_key:
            raise ASRException("OpenAI Whisper ASR requires api_key")

    def transcribe_audio(self, audio_file_path: str, language: Optional[str] = None) -> List[TranscriptionSegment]:
        """
        使用OpenAI Whisper转录音频文件

        Args:
            audio_file_path: 音频文件路径
            language: 语言代码（可选）

        Returns:
            转录片段列表
        """
        try:
            # 检查文件大小（OpenAI限制25MB）
            file_size = os.path.getsize(audio_file_path)
            if file_size > 25 * 1024 * 1024:  # 25MB
                raise ASRException("Audio file size exceeds OpenAI's 25MB limit")

            # 准备请求头
            headers = {
                'Authorization': f'Bearer {self.api_key}'
            }

            # 准备请求数据
            with open(audio_file_path, 'rb') as audio_file:
                files = {
                    'file': (os.path.basename(audio_file_path), audio_file, self._get_mime_type(audio_file_path))
                }

                data = {
                    'model': self.model,
                    'response_format': 'verbose_json',  # 获取详细信息包括时间戳
                    'timestamp_granularities[]': 'word'  # 获取词级别时间戳
                }

                # 如果指定了语言，添加到请求中
                if language:
                    data['language'] = self._convert_language_code(language)

                # 发送请求
                response = requests.post(
                    f"{self.base_url}/audio/transcriptions",
                    headers=headers,
                    files=files,
                    data=data,
                    timeout=300  # 5分钟超时
                )

            if response.status_code != 200:
                error_detail = ""
                try:
                    error_json = response.json()
                    error_detail = error_json.get('error', {}).get('message', '')
                except:
                    error_detail = response.text

                raise ASRException(f"OpenAI Whisper API request failed: {response.status_code} - {error_detail}")

            result = response.json()

            # 解析转录结果
            return self._parse_transcription_result(result)

        except requests.RequestException as e:
            raise ASRException(f"Network error during OpenAI Whisper request: {str(e)}")
        except Exception as e:
            raise ASRException(f"Error during OpenAI Whisper transcription: {str(e)}")

    def _get_mime_type(self, file_path: str) -> str:
        """根据文件扩展名获取MIME类型"""
        ext = file_path.lower().split('.')[-1]
        mime_types = {
            'mp3': 'audio/mpeg',
            'wav': 'audio/wav',
            'flac': 'audio/flac',
            'm4a': 'audio/m4a',
            'ogg': 'audio/ogg',
            'webm': 'audio/webm'
        }
        return mime_types.get(ext, 'audio/wav')

    def _convert_language_code(self, language: str) -> str:
        """转换语言代码为OpenAI支持的格式"""
        # OpenAI使用ISO 639-1代码
        language_map = {
            'zh-CN': 'zh',
            'zh-TW': 'zh',
            'en-US': 'en',
            'ja-JP': 'ja',
            'ko-KR': 'ko',
            'es-ES': 'es',
            'fr-FR': 'fr',
            'de-DE': 'de',
            'it-IT': 'it',
            'pt-BR': 'pt',
            'ru-RU': 'ru'
        }
        return language_map.get(language, language.split('-')[0] if '-' in language else language)

    def _parse_transcription_result(self, result: Dict[str, Any]) -> List[TranscriptionSegment]:
        """解析OpenAI Whisper的转录结果"""
        segments = []

        # 检查是否有词级别的时间戳
        if 'words' in result:
            for word in result['words']:
                segment = TranscriptionSegment(
                    start_time=word.get('start', 0),
                    end_time=word.get('end', 0),
                    text=word.get('word', '').strip(),
                    confidence=None  # OpenAI Whisper暂不提供置信度
                )
                segments.append(segment)

        # 如果没有词级别时间戳，使用段落级别
        elif 'segments' in result:
            for segment_data in result['segments']:
                segment = TranscriptionSegment(
                    start_time=segment_data.get('start', 0),
                    end_time=segment_data.get('end', 0),
                    text=segment_data.get('text', '').strip(),
                    confidence=None
                )
                segments.append(segment)

        # 如果都没有，创建一个单一段落
        else:
            text = result.get('text', '')
            if text:
                segment = TranscriptionSegment(
                    start_time=0,
                    end_time=0,  # 无时间戳信息
                    text=text.strip(),
                    confidence=None
                )
                segments.append(segment)

        return segments

    def get_supported_formats(self) -> List[str]:
        """获取支持的音频格式"""
        return ['mp3', 'mp4', 'mpeg', 'mpga', 'm4a', 'wav', 'webm', 'flac', 'ogg']

    def get_supported_languages(self) -> List[str]:
        """获取支持的语言"""
        return [
            'zh-CN', 'zh-TW', 'en-US', 'ja-JP', 'ko-KR', 'es-ES', 'fr-FR',
            'de-DE', 'it-IT', 'pt-BR', 'ru-RU', 'ar-SA', 'hi-IN', 'th-TH',
            'vi-VN', 'nl-NL', 'sv-SE', 'no-NO', 'da-DK', 'fi-FI', 'pl-PL',
            'cs-CZ', 'sk-SK', 'hu-HU', 'ro-RO', 'bg-BG', 'hr-HR', 'sl-SI',
            'et-EE', 'lv-LV', 'lt-LT', 'mt-MT', 'ga-IE', 'cy-GB'
        ]