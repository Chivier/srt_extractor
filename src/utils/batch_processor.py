import os
import time
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

from ..asr_backends.base import ASRBackend, TranscriptionSegment, ASRException
from .srt_generator import generate_srt

try:
    import mutagen
    MUTAGEN_AVAILABLE = True
except ImportError:
    MUTAGEN_AVAILABLE = False


class BatchProcessor:
    """批量处理器 - 处理文件夹中的多个音频文件"""

    def __init__(self, asr_backend: ASRBackend, max_workers: int = 1):
        """
        初始化批量处理器

        Args:
            asr_backend: ASR后端实例
            max_workers: 最大并发处理数
        """
        self.asr_backend = asr_backend
        self.max_workers = max_workers
        self.progress_lock = threading.Lock()
        self.current_progress = {
            'total': 0,
            'completed': 0,
            'failed': 0,
            'current_file': '',
            'errors': []
        }

    def find_audio_files(self, input_folder: str, extensions: Optional[List[str]] = None) -> List[str]:
        """
        查找文件夹中的音频文件

        Args:
            input_folder: 输入文件夹路径
            extensions: 支持的文件扩展名列表

        Returns:
            音频文件路径列表
        """
        if extensions is None:
            # 使用ASR后端支持的格式
            extensions = self.asr_backend.get_supported_formats()

        audio_files = []
        input_path = Path(input_folder)

        if not input_path.exists():
            raise FileNotFoundError(f"Input folder not found: {input_folder}")

        if not input_path.is_dir():
            raise ValueError(f"Input path is not a directory: {input_folder}")

        for ext in extensions:
            pattern = f"*.{ext}"
            files = list(input_path.glob(pattern))
            files.extend(list(input_path.glob(pattern.upper())))  # 支持大写扩展名
            audio_files.extend([str(f) for f in files])

        # 去重并排序
        audio_files = sorted(list(set(audio_files)))
        return audio_files

    def _get_audio_duration(self, audio_file: str) -> Optional[float]:
        """
        获取音频文件时长（秒）

        Args:
            audio_file: 音频文件路径

        Returns:
            音频时长（秒），如果无法获取则返回None
        """
        if not MUTAGEN_AVAILABLE:
            return None

        try:
            audio = mutagen.File(audio_file)
            if audio is not None:
                return float(audio.info.length)
        except Exception:
            pass
        return None

    def _get_srt_last_timestamp(self, srt_file: str) -> Optional[float]:
        """
        获取SRT文件的最后时间戳（秒）

        Args:
            srt_file: SRT文件路径

        Returns:
            最后时间戳（秒），如果无法解析则返回None
        """
        try:
            with open(srt_file, 'r', encoding='utf-8') as f:
                content = f.read()

            # 匹配SRT时间戳格式 HH:MM:SS,mmm
            timestamp_pattern = r'(\d{2}):(\d{2}):(\d{2}),(\d{3})'
            matches = re.findall(timestamp_pattern, content)

            if matches:
                # 获取最后一个时间戳
                last_match = matches[-1]
                hours, minutes, seconds, milliseconds = map(int, last_match)
                total_seconds = hours * 3600 + minutes * 60 + seconds + milliseconds / 1000
                return total_seconds

        except Exception:
            pass
        return None

    def _should_skip_transcription(self, audio_file: str, output_file: str, output_format: str = 'srt') -> Tuple[bool, str]:
        """
        检查是否应该跳过转写（如果已有完整的输出文件）

        Args:
            audio_file: 音频文件路径
            output_file: 输出文件路径
            output_format: 输出格式 ('srt' 或 'txt')

        Returns:
            (是否跳过, 跳过原因)
        """
        if not os.path.exists(output_file):
            return False, f"{output_format.upper()} file not found"

        # 对于txt格式，只需要检查文件存在且不为空
        if output_format == 'txt':
            try:
                file_size = os.path.getsize(output_file)
                if file_size > 0:
                    return True, f"Complete TXT file exists ({file_size} bytes)"
                else:
                    return False, "TXT file is empty"
            except Exception:
                return False, "Cannot read TXT file"

        # 对于srt格式，检查时间戳完整性
        elif output_format == 'srt':
            # 获取音频时长和SRT最后时间戳
            audio_duration = self._get_audio_duration(audio_file)
            srt_last_timestamp = self._get_srt_last_timestamp(output_file)

            if audio_duration is None:
                return False, "Cannot determine audio duration"

            if srt_last_timestamp is None:
                return False, "Cannot parse SRT timestamps"

            # 如果SRT时间戳接近音频总长度（允许5%的误差或最少10秒的差异）
            tolerance = max(audio_duration * 0.05, 10.0)
            time_diff = abs(audio_duration - srt_last_timestamp)

            if time_diff <= tolerance:
                return True, f"Complete SRT exists (audio: {audio_duration:.1f}s, srt: {srt_last_timestamp:.1f}s)"
            else:
                return False, f"Incomplete SRT (audio: {audio_duration:.1f}s, srt: {srt_last_timestamp:.1f}s, diff: {time_diff:.1f}s)"

        else:
            return False, f"Unsupported output format: {output_format}"

    def process_single_file(self,
                          audio_file: str,
                          output_folder: str,
                          language: Optional[str] = None,
                          overwrite: bool = False,
                          smart_skip: bool = True,
                          output_format: str = 'srt') -> Tuple[bool, str, Optional[str]]:
        """
        处理单个音频文件

        Args:
            audio_file: 音频文件路径
            output_folder: 输出文件夹路径
            language: 语言代码
            overwrite: 是否覆盖已存在的文件
            smart_skip: 是否启用智能跳过（检查SRT完整性）
            output_format: 输出格式 ('srt' 或 'txt')

        Returns:
            (成功标志, 文件名, 错误信息)
        """
        file_name = Path(audio_file).stem
        output_file = Path(output_folder) / f"{file_name}.{output_format}"

        try:
            # 检查是否需要跳过已存在的文件
            if output_file.exists() and not overwrite:
                if smart_skip:
                    # 智能检查输出文件是否完整
                    should_skip, reason = self._should_skip_transcription(audio_file, str(output_file), output_format)
                    if should_skip:
                        return True, file_name, reason
                    else:
                        # 输出文件不完整，重新转写
                        pass
                else:
                    # 简单跳过
                    return True, file_name, "File exists (skipped)"

            # 更新当前处理文件
            with self.progress_lock:
                self.current_progress['current_file'] = file_name

            # 执行转录
            segments = self.asr_backend.transcribe_audio(audio_file, language)

            if not segments:
                return False, file_name, "No transcription results"

            # 生成输出文件
            os.makedirs(output_folder, exist_ok=True)

            if output_format == 'srt':
                generate_srt(segments, str(output_file), merge_segments_flag=True)
            elif output_format == 'txt':
                # 生成纯文本文件
                with open(output_file, 'w', encoding='utf-8') as f:
                    last_line = None
                    for segment in segments:
                        line = segment.text.strip()
                        if not line:
                            continue

                        if last_line is not None and line == last_line:
                            continue

                        f.write(line + '\n')
                        last_line = line

            # 如果使用VolcEngine后端，记录SRT完成状态
            from ..asr_backends.volcengine import VolcEngineASR
            if isinstance(self.asr_backend, VolcEngineASR):
                self.asr_backend._log_srt_completion(audio_file, str(output_file))

            return True, file_name, None

        except ASRException as e:
            return False, file_name, f"ASR Error: {str(e)}"
        except Exception as e:
            return False, file_name, f"Error: {str(e)}"

    def process_folder(self,
                      input_folder: str,
                      output_folder: str,
                      language: Optional[str] = None,
                      overwrite: bool = False,
                      max_files: Optional[int] = None,
                      smart_skip: bool = True,
                      output_format: str = 'srt',
                      progress_callback: Optional[callable] = None) -> Dict[str, Any]:
        """
        批量处理文件夹中的音频文件

        Args:
            input_folder: 输入文件夹路径
            output_folder: 输出文件夹路径
            language: 语言代码
            overwrite: 是否覆盖已存在的文件
            max_files: 最大处理文件数量
            smart_skip: 是否启用智能跳过（检查SRT完整性）
            output_format: 输出格式 ('srt' 或 'txt')
            progress_callback: 进度回调函数

        Returns:
            处理结果统计
        """
        # 查找音频文件
        audio_files = self.find_audio_files(input_folder)

        # 限制文件数量
        if max_files and max_files > 0:
            audio_files = audio_files[:max_files]
            if len(audio_files) < len(self.find_audio_files(input_folder)):
                print(f"Limited to first {max_files} files out of {len(self.find_audio_files(input_folder))} found")

        if not audio_files:
            return {
                'total': 0,
                'completed': 0,
                'failed': 0,
                'errors': [],
                'duration': 0
            }

        # 初始化进度
        with self.progress_lock:
            self.current_progress = {
                'total': len(audio_files),
                'completed': 0,
                'failed': 0,
                'current_file': '',
                'errors': []
            }

        start_time = time.time()
        completed_files = []
        failed_files = []

        print(f"Found {len(audio_files)} audio files to process")
        print(f"Using {min(self.max_workers, len(audio_files))} concurrent workers")

        # 使用线程池处理文件
        with ThreadPoolExecutor(max_workers=min(self.max_workers, len(audio_files))) as executor:
            # 提交所有任务
            future_to_file = {
                executor.submit(self.process_single_file, audio_file, output_folder, language, overwrite, smart_skip, output_format): audio_file
                for audio_file in audio_files
            }

            # 处理完成的任务
            for future in as_completed(future_to_file):
                audio_file = future_to_file[future]
                try:
                    success, file_name, error_msg = future.result()

                    with self.progress_lock:
                        if success:
                            self.current_progress['completed'] += 1
                            completed_files.append(file_name)
                            if error_msg:  # 跳过的文件
                                print(f"✓ {file_name} - {error_msg}")
                            else:
                                print(f"✓ {file_name}")
                        else:
                            self.current_progress['failed'] += 1
                            failed_files.append(file_name)
                            error_info = f"{file_name}: {error_msg}"
                            self.current_progress['errors'].append(error_info)
                            print(f"✗ {error_info}")

                        # 调用进度回调
                        if progress_callback:
                            progress_callback(self.current_progress.copy())

                except Exception as e:
                    with self.progress_lock:
                        self.current_progress['failed'] += 1
                        error_info = f"{Path(audio_file).name}: Unexpected error: {str(e)}"
                        self.current_progress['errors'].append(error_info)
                        print(f"✗ {error_info}")

        duration = time.time() - start_time

        # 返回处理结果
        result = {
            'total': len(audio_files),
            'completed': self.current_progress['completed'],
            'failed': self.current_progress['failed'],
            'errors': self.current_progress['errors'],
            'duration': duration,
            'completed_files': completed_files,
            'failed_files': failed_files
        }

        return result

    def get_progress(self) -> Dict[str, Any]:
        """获取当前进度"""
        with self.progress_lock:
            return self.current_progress.copy()


class ChineseEnglishOptimizer:
    """中英文混合内容优化器"""

    @staticmethod
    def detect_primary_language(text: str) -> str:
        """
        检测文本的主要语言

        Args:
            text: 文本内容

        Returns:
            主要语言代码
        """
        chinese_chars = sum(1 for char in text if '\u4e00' <= char <= '\u9fff')
        english_chars = sum(1 for char in text if char.isascii() and char.isalpha())
        total_chars = len(text)

        if total_chars == 0:
            return 'zh-CN'

        chinese_ratio = chinese_chars / total_chars
        english_ratio = english_chars / total_chars

        # 如果中文字符占比超过30%，使用中文
        if chinese_ratio > 0.3:
            return 'zh-CN'
        # 如果英文字符占比超过70%，使用英文
        elif english_ratio > 0.7:
            return 'en-US'
        else:
            # 混合内容，默认使用中文模式（通常对中英混合有更好的支持）
            return 'zh-CN'

    @staticmethod
    def optimize_segments_for_mixed_language(segments: List[TranscriptionSegment]) -> List[TranscriptionSegment]:
        """
        优化中英文混合的转录片段

        Args:
            segments: 原始转录片段

        Returns:
            优化后的转录片段
        """
        optimized_segments = []

        for segment in segments:
            if not segment.text.strip():
                continue

            # 清理文本
            text = segment.text.strip()

            # 移除多余的空格
            import re
            text = re.sub(r'\s+', ' ', text)

            # 优化中英文之间的空格
            # 在中文和英文之间添加适当的空格
            text = re.sub(r'([\u4e00-\u9fff])([a-zA-Z])', r'\1 \2', text)
            text = re.sub(r'([a-zA-Z])([\u4e00-\u9fff])', r'\1 \2', text)

            # 移除标点符号前后多余的空格
            text = re.sub(r'\s+([,.!?;:])', r'\1', text)
            text = re.sub(r'([,.!?;:])\s+', r'\1 ', text)

            optimized_segment = TranscriptionSegment(
                start_time=segment.start_time,
                end_time=segment.end_time,
                text=text,
                confidence=segment.confidence
            )
            optimized_segments.append(optimized_segment)

        return optimized_segments


def create_progress_display():
    """创建进度显示回调函数"""
    def progress_callback(progress: Dict[str, Any]):
        total = progress['total']
        completed = progress['completed']
        failed = progress['failed']
        current_file = progress['current_file']

        progress_percent = (completed + failed) / total * 100 if total > 0 else 0

        print(f"\r进度: {progress_percent:.1f}% ({completed + failed}/{total}) "
              f"成功: {completed} 失败: {failed} "
              f"当前: {current_file}", end='', flush=True)

        if completed + failed == total:
            print()  # 换行

    return progress_callback
