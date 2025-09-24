import json
import time
import uuid
import os
import csv
import hashlib
import subprocess
import tempfile
import shutil
import re
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
import requests
from .base import ASRBackend, TranscriptionSegment, ASRException

try:
    import oss2
    OSS_AVAILABLE = True
except ImportError:
    OSS_AVAILABLE = False


class VolcEngineASR(ASRBackend):
    """火山引擎ASR后端实现"""

    def __init__(self, config: Dict[str, Any]):
        """
        初始化VolcEngine ASR

        Args:
            config: 配置字典，需要包含:
                - app_id: 应用ID
                - access_token: 访问令牌
                - secret_key: 密钥（已弃用，但保留兼容性）
                - cluster: 集群名称（已弃用，但保留兼容性）
        """
        super().__init__(config)
        self.app_id = config.get('app_id')
        self.access_token = config.get('access_token')

        # 保留兼容性，但新API不再需要secret_key和cluster
        self.secret_key = config.get('secret_key')
        self.cluster = config.get('cluster', 'volcano_asr')

        if not all([self.app_id, self.access_token]):
            raise ASRException("VolcEngine ASR requires app_id and access_token")

        # 使用新的API端点
        self.submit_url = "https://openspeech-direct.zijieapi.com/api/v3/auc/bigmodel/submit"
        self.query_url = "https://openspeech-direct.zijieapi.com/api/v3/auc/bigmodel/query"

        # CSV日志文件路径
        self.upload_log_file = os.path.join(os.getcwd(), 'oss_upload_log.csv')
        self._init_upload_log()

    def _init_upload_log(self):
        """初始化CSV上传日志文件"""
        if not os.path.exists(self.upload_log_file):
            with open(self.upload_log_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'file_path', 'file_hash', 'file_size', 'oss_url', 'upload_time',
                    'srt_path', 'srt_completed', 'srt_completion_time', 'audio_duration',
                    'is_split', 'chunk_count', 'status'
                ])

    def _get_file_hash(self, file_path: str) -> str:
        """计算文件的MD5哈希值"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    def _check_upload_log(self, file_path: str) -> Optional[str]:
        """
        检查文件是否已经上传过

        Args:
            file_path: 本地文件路径

        Returns:
            如果已上传则返回OSS URL，否则返回None
        """
        if not os.path.exists(self.upload_log_file):
            return None

        file_hash = self._get_file_hash(file_path)
        file_size = os.path.getsize(file_path)

        with open(self.upload_log_file, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if (row['file_hash'] == file_hash and
                    row['file_size'] == str(file_size) and
                    row['status'] == 'uploaded'):
                    print(f"📋 Found existing upload record: {row['oss_url']}")
                    return row['oss_url']
        return None

    def _is_file_logged(self, file_path: str, file_hash: str) -> bool:
        """
        检查文件是否已经记录在日志中

        Args:
            file_path: 文件路径
            file_hash: 文件哈希

        Returns:
            是否已记录
        """
        if not os.path.exists(self.upload_log_file):
            return False

        with open(self.upload_log_file, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # 检查文件路径或哈希是否已存在
                if row['file_path'] == file_path or row['file_hash'] == file_hash:
                    return True
        return False

    def _log_upload_success(self, file_path: str, oss_url: str, audio_duration: float = 0, is_split: bool = False, chunk_count: int = 1):
        """记录上传成功（增量式，避免重复记录）"""
        file_hash = self._get_file_hash(file_path)
        file_size = os.path.getsize(file_path)
        upload_time = datetime.now().isoformat()

        # 检查是否已经记录过这个文件
        if self._is_file_logged(file_path, file_hash):
            print(f"📋 File already logged, skipping duplicate entry")
            return

        # 获取音频时长（如果没有提供）
        if audio_duration == 0:
            audio_duration = self._get_audio_duration(file_path)

        # 增量添加新记录
        with open(self.upload_log_file, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                file_path, file_hash, file_size, oss_url, upload_time,
                '', 'False', '', f"{audio_duration:.1f}", str(is_split).lower(), str(chunk_count), 'uploaded'
            ])
        print(f"📝 Added new upload record to log (duration: {audio_duration:.1f}s, split: {is_split}, chunks: {chunk_count})")

    def _log_srt_completion(self, file_path: str, srt_path: str):
        """记录SRT完成状态（安全的增量更新）"""
        if not os.path.exists(self.upload_log_file):
            print("⚠️ Upload log file not found, cannot update SRT completion")
            return

        if not os.path.exists(srt_path):
            print(f"⚠️ Output file missing, skip completion log: {srt_path}")
            return

        try:
            if os.path.getsize(srt_path) == 0:
                print(f"⚠️ Output file empty, skip completion log: {srt_path}")
                return
        except OSError as exc:
            print(f"⚠️ Cannot access output file for completion log ({srt_path}): {exc}")
            return

        file_hash = self._get_file_hash(file_path)
        completion_time = datetime.now().isoformat()

        # 读取现有数据
        rows = []
        with open(self.upload_log_file, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        # 检查是否需要更新
        updated = False
        for row in rows:
            if row['file_hash'] == file_hash and row['srt_completed'] != 'True':
                row['srt_path'] = srt_path
                row['srt_completed'] = 'True'
                row['srt_completion_time'] = completion_time
                updated = True
                print(f"📝 Updated SRT completion status for {os.path.basename(file_path)}")
                break

        if updated:
            # 创建临时文件，然后原子性替换
            temp_file = self.upload_log_file + '.tmp'
            try:
                with open(temp_file, 'w', newline='', encoding='utf-8') as f:
                    if rows:
                        fieldnames = rows[0].keys()
                        writer = csv.DictWriter(f, fieldnames=fieldnames)
                        writer.writeheader()
                        writer.writerows(rows)

                # 原子性替换
                import shutil
                shutil.move(temp_file, self.upload_log_file)

            except Exception as e:
                # 清理临时文件
                if os.path.exists(temp_file):
                    os.remove(temp_file)
                print(f"⚠️ Failed to update SRT completion log: {e}")
        else:
            print(f"ℹ️ No matching upload record found for SRT completion update")

    def _upload_audio_file(self, audio_file_path: str) -> str:
        """
        上传音频文件到阿里云OSS并返回可访问的URL
        支持去重上传功能
        """
        # 检查是否已经是URL
        if audio_file_path.startswith(('http://', 'https://')):
            return audio_file_path

        # 检查文件是否存在
        if not os.path.exists(audio_file_path):
            raise ASRException(f"Audio file not found: {audio_file_path}")

        # 检查是否已经上传过（去重功能）
        existing_url = self._check_upload_log(audio_file_path)
        if existing_url:
            print(f"🚀 File already uploaded, reusing existing URL")
            return existing_url

        # 检查OSS是否可用
        if not OSS_AVAILABLE:
            raise ASRException("OSS SDK not available. Please install: pip install oss2")

        try:
            # 从环境变量获取OSS配置
            access_key_id = os.getenv('OSS_ACCESS_KEY_ID')
            access_key_secret = os.getenv('OSS_ACCESS_KEY_SECRET')
            bucket_name = os.getenv('OSS_BUCKET')
            region = os.getenv('OSS_REGION', 'oss-cn-hangzhou')
            oss_path = os.getenv('OSS_PATH', 'whisper')

            if not all([access_key_id, access_key_secret, bucket_name]):
                raise ASRException("OSS configuration incomplete. Required: OSS_ACCESS_KEY_ID, OSS_ACCESS_KEY_SECRET, OSS_BUCKET")

            print(f"Uploading audio file to Alibaba Cloud OSS...")

            # 创建OSS认证和Bucket对象
            auth = oss2.Auth(access_key_id, access_key_secret)
            endpoint = f"https://{region}.aliyuncs.com"
            bucket = oss2.Bucket(auth, endpoint, bucket_name)

            # 生成唯一的文件名
            timestamp = int(time.time())
            file_extension = os.path.splitext(audio_file_path)[1]
            unique_filename = f"{timestamp}_{uuid.uuid4().hex[:8]}{file_extension}"
            object_key = f"{oss_path}/{unique_filename}"

            # 获取本地文件大小
            local_file_size = os.path.getsize(audio_file_path)
            print(f"Local file size: {local_file_size} bytes")

            # 上传文件
            with open(audio_file_path, 'rb') as f:
                result = bucket.put_object(object_key, f)

            if result.status == 200:
                # 验证上传完成
                if self._verify_oss_upload(bucket, object_key, local_file_size):
                    # 生成公开访问的URL
                    url = f"https://{bucket_name}.{region}.aliyuncs.com/{object_key}"
                    print(f"✅ File uploaded and verified successfully: {url}")

                    # 记录上传成功到CSV日志
                    self._log_upload_success(audio_file_path, url)

                    return url
                else:
                    raise ASRException("OSS upload verification failed: file size mismatch")
            else:
                raise ASRException(f"OSS upload failed: status {result.status}")

        except oss2.exceptions.OssError as e:
            raise ASRException(f"OSS upload error: {e}")
        except Exception as e:
            raise ASRException(f"File upload failed: {str(e)}")

    def _verify_oss_upload(self, bucket, object_key: str, expected_size: int, max_retries: int = 3) -> bool:
        """
        验证OSS文件上传是否完成且完整

        Args:
            bucket: OSS bucket对象
            object_key: 对象键
            expected_size: 期望的文件大小
            max_retries: 最大重试次数

        Returns:
            是否验证成功
        """
        import time

        for attempt in range(max_retries):
            try:
                print(f"🔍 Verifying upload (attempt {attempt + 1}/{max_retries})...")

                # 检查对象是否存在
                if not bucket.object_exists(object_key):
                    print(f"❌ Object does not exist: {object_key}")
                    if attempt < max_retries - 1:
                        time.sleep(2)  # 等待2秒后重试
                        continue
                    return False

                # 获取对象信息
                obj_info = bucket.head_object(object_key)
                remote_size = obj_info.content_length

                print(f"📏 Expected size: {expected_size} bytes")
                print(f"📏 Remote size: {remote_size} bytes")

                if remote_size == expected_size:
                    print("✅ File size verification passed")

                    # 额外检查：验证文件内容的ETag（如果可用）
                    if hasattr(obj_info, 'etag') and obj_info.etag:
                        print(f"🔖 Remote ETag: {obj_info.etag}")

                    return True
                else:
                    print(f"❌ File size mismatch: expected {expected_size}, got {remote_size}")
                    if attempt < max_retries - 1:
                        time.sleep(2)  # 等待2秒后重试
                        continue
                    return False

            except oss2.exceptions.OssError as e:
                print(f"❌ OSS verification error: {e}")
                if attempt < max_retries - 1:
                    time.sleep(2)
                    continue
                return False
            except Exception as e:
                print(f"❌ Verification error: {e}")
                if attempt < max_retries - 1:
                    time.sleep(2)
                    continue
                return False

        return False

    def _verify_url_accessibility(self, url: str, expected_size: int, timeout: int = 30) -> bool:
        """
        验证URL是否可访问且文件完整

        Args:
            url: 文件URL
            expected_size: 期望的文件大小
            timeout: 超时时间

        Returns:
            是否验证成功
        """
        try:
            print(f"🌐 Verifying URL accessibility: {url}")

            # 发送HEAD请求检查文件
            response = requests.head(url, timeout=timeout)

            if response.status_code == 200:
                content_length = response.headers.get('content-length')
                if content_length:
                    remote_size = int(content_length)
                    print(f"📏 URL content length: {remote_size} bytes")

                    if remote_size == expected_size:
                        print("✅ URL accessibility verification passed")
                        return True
                    else:
                        print(f"❌ URL size mismatch: expected {expected_size}, got {remote_size}")
                        return False
                else:
                    print("⚠️ No content-length header, assuming accessible")
                    return True
            else:
                print(f"❌ URL not accessible: HTTP {response.status_code}")
                return False

        except Exception as e:
            print(f"❌ URL verification error: {e}")
            return False

    def _get_audio_duration(self, audio_file_path: str) -> float:
        """获取音频文件时长（秒）"""
        try:
            result = subprocess.run([
                'ffprobe', '-v', 'quiet', '-print_format', 'json',
                '-show_format', audio_file_path
            ], capture_output=True, text=True, check=True)

            data = json.loads(result.stdout)
            duration = float(data['format']['duration'])
            return duration
        except Exception as e:
            print(f"⚠️ Cannot get audio duration: {e}")
            return 0.0

    def _split_audio_file(self, audio_file_path: str, chunk_duration: int = 300, overlap: int = 30) -> List[str]:
        """
        切分音频文件为多个片段

        Args:
            audio_file_path: 原音频文件路径
            chunk_duration: 每个片段时长（秒），默认5分钟
            overlap: 重叠时长（秒），默认30秒

        Returns:
            切分后的音频文件路径列表
        """
        print(f"🔪 Splitting audio file: {audio_file_path}")

        # 获取音频总时长
        total_duration = self._get_audio_duration(audio_file_path)
        if total_duration <= chunk_duration:
            print(f"📏 Audio duration ({total_duration:.1f}s) <= chunk size ({chunk_duration}s), no splitting needed")
            return [audio_file_path]

        print(f"📏 Audio duration: {total_duration:.1f}s, splitting into {chunk_duration}s chunks with {overlap}s overlap")

        # 创建临时目录存储切分后的文件
        temp_dir = tempfile.mkdtemp(prefix='audio_split_')
        split_files = []

        try:
            file_stem = Path(audio_file_path).stem
            file_ext = Path(audio_file_path).suffix

            chunk_index = 0
            start_time = 0

            while start_time < total_duration:
                # 计算当前片段的结束时间
                end_time = min(start_time + chunk_duration, total_duration)

                # 输出文件路径
                output_file = os.path.join(temp_dir, f"{file_stem}_part{chunk_index:03d}{file_ext}")

                # 使用ffmpeg切分音频
                cmd = [
                    'ffmpeg', '-i', audio_file_path,
                    '-ss', str(start_time),
                    '-t', str(end_time - start_time),
                    '-c', 'copy',  # 避免重新编码
                    '-y',  # 覆盖输出文件
                    output_file
                ]

                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode != 0:
                    print(f"❌ ffmpeg failed for chunk {chunk_index}: {result.stderr}")
                    continue

                split_files.append(output_file)
                print(f"✂️ Created chunk {chunk_index}: {start_time:.1f}s - {end_time:.1f}s")

                # 下一个片段的开始时间（减去重叠时间）
                start_time = end_time - overlap
                chunk_index += 1

                # 如果剩余时间太短，直接结束
                if total_duration - start_time < overlap:
                    break

            print(f"✅ Audio split into {len(split_files)} chunks")
            return split_files

        except Exception as e:
            print(f"❌ Audio splitting failed: {e}")
            # 清理临时文件
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
            return [audio_file_path]  # 回退到原文件

    def _merge_split_transcriptions(self, transcriptions: List[List[TranscriptionSegment]], overlap: int = 30) -> List[TranscriptionSegment]:
        """
        合并多个切分音频的转录结果

        Args:
            transcriptions: 每个切分音频的转录结果列表
            overlap: 重叠时长（秒）

        Returns:
            合并后的转录片段
        """
        if not transcriptions:
            return []

        if len(transcriptions) == 1:
            return transcriptions[0]

        print(f"🔗 Merging {len(transcriptions)} transcription results with {overlap}s overlap handling")

        merged_segments = []
        time_offset = 0

        for i, segments in enumerate(transcriptions):
            if not segments:
                continue

            for segment in segments:
                # 调整时间戳
                adjusted_start = segment.start_time + time_offset
                adjusted_end = segment.end_time + time_offset

                # 对于非第一个片段，跳过重叠区域开始部分的内容
                if i > 0 and segment.start_time < overlap:
                    continue

                # 对于非最后一个片段，截断重叠区域结束部分的内容
                if i < len(transcriptions) - 1:
                    chunk_duration = 300  # 假设每个片段是5分钟
                    if segment.end_time > chunk_duration - overlap:
                        continue

                merged_segment = TranscriptionSegment(
                    start_time=adjusted_start,
                    end_time=adjusted_end,
                    text=segment.text,
                    confidence=segment.confidence
                )
                merged_segments.append(merged_segment)

            # 更新时间偏移（减去重叠时间）
            if i < len(transcriptions) - 1:
                time_offset += 300 - overlap  # 300是默认chunk_duration

        print(f"🔗 Merged into {len(merged_segments)} segments")
        return merged_segments

    def transcribe_audio(self, audio_file_path: str, language: Optional[str] = None) -> List[TranscriptionSegment]:
        """
        使用VolcEngine转录音频文件（支持长音频自动切分）

        Args:
            audio_file_path: 音频文件路径
            language: 语言代码（可选）

        Returns:
            转录片段列表
        """
        try:
            # 临时禁用音频切分功能（存在bug）
            # TODO: 修复音频切分无限循环问题
            # duration = self._get_audio_duration(audio_file_path)
            # max_duration = 300  # 5分钟限制
            # overlap = 30  # 30秒重叠

            if False:  # 禁用切分功能
                print(f"🔪 Long audio detected ({duration:.1f}s > {max_duration}s), splitting into chunks...")

                # 切分音频文件
                split_files = self._split_audio_file(audio_file_path, max_duration, overlap)

                if len(split_files) == 1:
                    # 切分失败，回退到普通处理
                    return self._transcribe_single_audio(audio_file_path, language)

                # 更新日志记录音频分割信息
                audio_url = self._upload_audio_file(audio_file_path)
                # 需要重新记录这是分割文件
                file_hash = self._get_file_hash(audio_file_path)
                if not self._is_file_logged(audio_file_path, file_hash):
                    self._log_upload_success(audio_file_path, audio_url, duration, True, len(split_files))

                # 分别转录每个片段
                transcriptions = []
                temp_dirs_to_cleanup = set()

                try:
                    for i, split_file in enumerate(split_files):
                        print(f"🎵 Transcribing chunk {i+1}/{len(split_files)}: {Path(split_file).name}")

                        # 记录临时目录用于清理
                        temp_dirs_to_cleanup.add(Path(split_file).parent)

                        segments = self._transcribe_single_audio(split_file, language)
                        transcriptions.append(segments)

                        # 在片段之间添加短暂延迟以避免QPS限制
                        if i < len(split_files) - 1:
                            print("⏱️ Waiting 3 seconds between chunks to avoid QPS limits...")
                            time.sleep(3)

                    # 合并转录结果
                    print(f"🔗 Merging {len(transcriptions)} transcription results...")
                    merged_segments = self._merge_split_transcriptions(transcriptions, overlap)

                    return merged_segments

                finally:
                    # 清理临时文件
                    for temp_dir in temp_dirs_to_cleanup:
                        if temp_dir.exists():
                            print(f"🧹 Cleaning up temporary files in {temp_dir}")
                            shutil.rmtree(temp_dir)
            else:
                # 音频较短，直接处理
                return self._transcribe_single_audio(audio_file_path, language)

        except Exception as e:
            raise ASRException(f"Error during VolcEngine ASR transcription: {str(e)}")

    def _transcribe_single_audio(self, audio_file_path: str, language: Optional[str] = None) -> List[TranscriptionSegment]:
        """
        转录单个音频文件

        Args:
            audio_file_path: 音频文件路径
            language: 语言代码（可选）

        Returns:
            转录片段列表
        """
        # 上传音频文件到OSS
        audio_url = self._upload_audio_file(audio_file_path)

        # 如果是本地文件上传的，进行额外的URL可访问性验证
        if not audio_file_path.startswith(('http://', 'https://')):
            local_file_size = os.path.getsize(audio_file_path)
            print(f"🔄 Performing additional URL verification...")

            # 等待一小段时间让OSS完全处理文件
            time.sleep(2)

            if not self._verify_url_accessibility(audio_url, local_file_size):
                raise ASRException("Upload verification failed: URL not accessible or incomplete")

        # 提交任务
        print(f"🚀 Submitting transcription task...")
        task_id, x_tt_logid = self._submit_task(audio_url, language)

        # 轮询结果
        print(f"⏳ Waiting for transcription results...")
        return self._poll_task_result(task_id, x_tt_logid)

    def _submit_task(self, audio_url: str, language: Optional[str] = None) -> tuple[str, str]:
        """
        提交转录任务

        Args:
            audio_url: 音频文件的在线URL
            language: 语言代码

        Returns:
            (task_id, x_tt_logid)
        """
        task_id = str(uuid.uuid4())

        headers = {
            "X-Api-App-Key": self.app_id,
            "X-Api-Access-Key": self.access_token,
            "X-Api-Resource-Id": "volc.bigasr.auc",
            "X-Api-Request-Id": task_id,
            "X-Api-Sequence": "-1"
        }

        request_data = {
            "user": {
                "uid": "srt_extractor_user"
            },
            "audio": {
                "url": audio_url,
            },
            "request": {
                "channel": 1,
                "model_name": "bigmodel",
                "enable_channel_split": False,
                "enable_speaker_info": True,
                "enable_punc": True,
                "enable_itn": True,
                "corpus": {
                    "correct_table_name": "",
                    "context": ""
                }
            }
        }

        print(f'Submit task id: {task_id}')
        response = requests.post(
            self.submit_url,
            data=json.dumps(request_data),
            headers=headers,
            timeout=30
        )

        if response.headers.get('X-Api-Status-Code') == "20000000":
            print(f'Submit task success: {response.headers.get("X-Api-Message")}')
            x_tt_logid = response.headers.get("X-Tt-Logid", "")
            return task_id, x_tt_logid
        else:
            error_msg = f"Submit task failed. Status: {response.headers.get('X-Api-Status-Code')}, Message: {response.headers.get('X-Api-Message')}"
            raise ASRException(error_msg)

    def _poll_task_result(self, task_id: str, x_tt_logid: str) -> List[TranscriptionSegment]:
        """
        等待任务完成并获取结果（耐心等待模式）

        Args:
            task_id: 任务ID
            x_tt_logid: 日志ID

        Returns:
            转录片段列表
        """
        headers = {
            "X-Api-App-Key": self.app_id,
            "X-Api-Access-Key": self.access_token,
            "X-Api-Resource-Id": "volc.bigasr.auc",
            "X-Api-Request-Id": task_id,
            "X-Tt-Logid": x_tt_logid
        }

        start_time = time.time()
        print(f"⏳ Waiting patiently for transcription to complete...")

        # 初始等待，给转录服务充分的处理时间
        initial_wait = 30  # 先等待30秒
        print(f"💤 Initial wait: {initial_wait}s (letting the service process)...")
        time.sleep(initial_wait)

        # 最多检查几次，但间隔很长
        max_checks = 10
        check_interval = 60  # 每60秒检查一次

        for check in range(max_checks):
            try:
                elapsed_time = time.time() - start_time
                print(f"📡 Checking transcription status... (check {check + 1}/{max_checks}, {elapsed_time:.1f}s elapsed)")

                response = requests.post(
                    self.query_url,
                    data=json.dumps({}),
                    headers=headers,
                    timeout=60  # 给足够长的响应时间
                )

                code = response.headers.get('X-Api-Status-Code', "")
                message = response.headers.get('X-Api-Message', "")

                # 成功状态
                if code == '20000000':
                    print(f"✅ Transcription completed successfully after {elapsed_time:.1f}s!")
                    return self._parse_transcription_result(response.json())

                # 处理中状态 - 继续等待
                elif code in ['20000001', '20000002']:
                    status_msg = "processing audio" if code == '20000001' else "queued"
                    print(f"⏳ Still {status_msg}... (will check again in {check_interval}s)")

                # 错误状态 - 立即失败
                elif code == '20000003':
                    raise ASRException(f"Silent audio detected. Message: {message}")
                elif code == '45000001':
                    raise ASRException(f"Invalid request parameters. Message: {message}")
                elif code == '45000002':
                    raise ASRException(f"Empty audio file. Message: {message}")
                elif code == '45000151':
                    raise ASRException(f"Invalid audio format. Message: {message}")
                elif code == '55000031':
                    print(f"🔄 Server busy, extending wait time...")
                    check_interval = 120  # 服务器忙时延长检查间隔
                elif code.startswith('550'):
                    print(f"⚠️ Internal server error: {code} - {message}")
                elif code == '':
                    print(f"⚠️ No status code in response")
                    if check == 0:  # 只在第一次显示详细信息
                        print(f"Response headers: {dict(response.headers)}")
                else:
                    print(f"⚠️ Unknown status code: {code} - {message}")

                # 如果不是最后一次检查，等待后继续
                if check < max_checks - 1:
                    print(f"💤 Waiting {check_interval}s before next check...")
                    time.sleep(check_interval)
                else:
                    # 最后一次检查仍未完成
                    if code in ['20000001', '20000002']:
                        elapsed_time = time.time() - start_time
                        raise ASRException(f"Transcription timeout: Task still processing after {elapsed_time:.1f}s")
                    elif code.startswith('550') or code == '':
                        raise ASRException(f"Server error: {code}, Message: {message}")
                    else:
                        raise ASRException(f"Unexpected status: {code}, Message: {message}")

            except requests.exceptions.Timeout:
                print(f"⏰ Request timeout on check {check + 1}")
                if check < max_checks - 1:
                    print(f"🔄 Will retry after next interval...")
                    time.sleep(check_interval)
                    continue
                else:
                    raise ASRException(f"Request timeout after {max_checks} checks")

            except requests.exceptions.RequestException as e:
                print(f"⚠️ Request error: {e}")
                if check < max_checks - 1:
                    print(f"🔄 Will retry after next interval...")
                    time.sleep(check_interval)
                    continue
                else:
                    raise ASRException(f"Request failed after {max_checks} attempts: {e}")

        elapsed_time = time.time() - start_time
        raise ASRException(f"Transcription timeout: Did not complete within {elapsed_time:.1f}s")

    def _get_audio_format(self, file_path: str) -> str:
        """根据文件扩展名获取音频格式"""
        if file_path.lower().endswith('.wav'):
            return 'wav'
        elif file_path.lower().endswith('.mp3'):
            return 'mp3'
        elif file_path.lower().endswith('.flac'):
            return 'flac'
        else:
            return 'wav'  # 默认格式

    def _parse_transcription_result(self, result: Dict[str, Any]) -> List[TranscriptionSegment]:
        """解析VolcEngine bigmodel的转录结果"""
        segments: List[TranscriptionSegment] = []

        # 根据新API的响应格式解析
        utterances = None
        if 'utterances' in result:
            utterances = result['utterances']
        elif 'result' in result and 'utterances' in result['result']:
            utterances = result['result']['utterances']

        if utterances:
            for utterance in utterances:
                # 获取时间戳（毫秒转秒）
                start_time = utterance.get('start_time', 0) / 1000.0
                end_time = utterance.get('end_time', 0) / 1000.0
                text = utterance.get('text', '')
                confidence = utterance.get('confidence', 0.0)

                if text.strip():  # 只添加非空文本
                    segment = TranscriptionSegment(
                        start_time=start_time,
                        end_time=end_time,
                        text=text.strip(),
                        confidence=confidence
                    )
                    segments.append(segment)

        if not segments:
            return []

        # 对转录结果做去重处理，避免多声道导致的同句重复
        deduped_segments: List[TranscriptionSegment] = []
        seen_keys: Dict[tuple, int] = {}

        for segment in segments:
            # 使用归一化文本减少标点差异导致的重复，例如中文逗号的差异
            normalized_text = re.sub(r'\W+', '', segment.text, flags=re.UNICODE)
            key = (round(segment.start_time, 2), round(segment.end_time, 2), normalized_text)

            if key in seen_keys:
                existing_index = seen_keys[key]
                existing_segment = deduped_segments[existing_index]

                # 如果新片段置信度更高，则替换
                if (segment.confidence or 0) > (existing_segment.confidence or 0):
                    deduped_segments[existing_index] = segment
                continue

            seen_keys[key] = len(deduped_segments)
            deduped_segments.append(segment)

        # 保持时间顺序（防止去重后顺序被打乱）
        deduped_segments.sort(key=lambda seg: (seg.start_time, seg.end_time))

        return deduped_segments

    def get_supported_formats(self) -> List[str]:
        """获取支持的音频格式"""
        return ['wav', 'mp3', 'flac']

    def get_supported_languages(self) -> List[str]:
        """获取支持的语言"""
        return ['zh-CN', 'en-US', 'zh-TW', 'ja-JP', 'ko-KR']
