#!/usr/bin/env python3
"""
SRT Extractor - 音频转字幕工具
支持多个ASR后端：VolcEngine、OpenAI Whisper
"""

import argparse
import os
import sys
from typing import Optional

from .utils.config import ConfigManager, ASRConfig, VolcEngineConfig, OpenAIConfig
from .utils.srt_generator import generate_srt, validate_srt_segments
from .utils.batch_processor import BatchProcessor, ChineseEnglishOptimizer, create_progress_display
from .asr_backends.base import ASRException
from .asr_backends.volcengine import VolcEngineASR
from .asr_backends.openai_whisper import OpenAIWhisperASR


def create_asr_backend(config: ASRConfig):
    """
    根据配置创建ASR后端实例

    Args:
        config: ASR配置

    Returns:
        ASR后端实例
    """
    if config.backend == 'volcengine':
        if not config.volcengine:
            raise ValueError("VolcEngine configuration not found")

        backend_config = {
            'app_id': config.volcengine.app_id,
            'access_token': config.volcengine.access_token,
            'secret_key': config.volcengine.secret_key,
            'cluster': config.volcengine.cluster
        }
        return VolcEngineASR(backend_config)

    elif config.backend == 'openai':
        if not config.openai:
            raise ValueError("OpenAI configuration not found")

        backend_config = {
            'api_key': config.openai.api_key,
            'model': config.openai.model,
            'base_url': config.openai.base_url
        }
        return OpenAIWhisperASR(backend_config)

    else:
        raise ValueError(f"Unsupported backend: {config.backend}")


def transcribe_command(args):
    """执行转录命令"""
    try:
        # 加载配置
        config_manager = ConfigManager(args.config)

        if not args.no_use_env:
            print("Loading configuration from environment variables...")
            config = config_manager.load_from_env()
        else:
            try:
                config = config_manager.load_config()
            except FileNotFoundError:
                print(f"Configuration file not found: {config_manager.config_file}")
                print("Creating default configuration file...")
                config_manager.create_default_config()
                print("Please edit the configuration file and run again.")
                return 1

        # 覆盖配置中的参数
        if args.backend:
            config.backend = args.backend
        if args.language:
            config.language = args.language

        # 验证音频文件（支持本地文件和URL）
        if not (args.audio_file.startswith(('http://', 'https://')) or os.path.exists(args.audio_file)):
            print(f"Error: Audio file not found: {args.audio_file}")
            return 1

        # 创建ASR后端
        print(f"Using {config.backend} backend...")
        asr_backend = create_asr_backend(config)

        # 检查音频格式支持（仅对本地文件进行检查）
        if not args.audio_file.startswith(('http://', 'https://')):
            audio_ext = os.path.splitext(args.audio_file)[1].lower().lstrip('.')
            supported_formats = asr_backend.get_supported_formats()
            if audio_ext not in supported_formats:
                print(f"Warning: Audio format '{audio_ext}' may not be supported by {config.backend}")
                print(f"Supported formats: {', '.join(supported_formats)}")

        # 执行转录
        print(f"Transcribing audio file: {args.audio_file}")
        if config.language:
            print(f"Language: {config.language}")

        segments = asr_backend.transcribe_audio(args.audio_file, config.language)

        if not segments:
            print("No transcription results obtained.")
            return 1

        print(f"Transcription completed. Found {len(segments)} segments.")

        # 验证转录结果
        if args.validate:
            warnings = validate_srt_segments(segments)
            if warnings:
                print("Validation warnings:")
                for warning in warnings:
                    print(f"  - {warning}")

        # 生成输出文件
        if args.output:
            output_file = args.output
        else:
            # 根据输出格式确定文件扩展名
            base_name = os.path.splitext(args.audio_file)[0]
            output_file = f"{base_name}.{args.output_format}"

        print(f"Generating {args.output_format.upper()} file: {output_file}")

        if args.output_format == 'srt':
            generate_srt(segments, output_file, merge_segments_flag=not args.no_merge)
        elif args.output_format == 'txt':
            # 生成纯文本文件
            with open(output_file, 'w', encoding='utf-8') as f:
                last_line = None
                for segment in segments:
                    line = segment.text.strip()
                    if not line:
                        continue

                    if last_line is not None:
                        if line == last_line:
                            continue
                    f.write(line + '\n')
                    last_line = line
            print(f"Text file saved: {output_file}")

        return 0

    except ASRException as e:
        print(f"ASR Error: {e}")
        return 1
    except Exception as e:
        print(f"Error: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


def config_command(args):
    """执行配置命令"""
    try:
        config_manager = ConfigManager(args.config)

        if args.init:
            # 初始化配置文件
            config_manager.create_default_config()
            return 0

        elif args.show:
            # 显示当前配置
            try:
                config = config_manager.load_config()
                print(f"Configuration file: {config_manager.config_file}")
                print(f"Backend: {config.backend}")
                print(f"Language: {config.language or 'Auto-detect'}")

                if config.volcengine:
                    print(f"VolcEngine App ID: {config.volcengine.app_id}")
                    print(f"VolcEngine Cluster: {config.volcengine.cluster}")

                if config.openai:
                    print(f"OpenAI Model: {config.openai.model}")
                    print(f"OpenAI Base URL: {config.openai.base_url}")

            except FileNotFoundError:
                print(f"Configuration file not found: {config_manager.config_file}")
                print("Use 'config --init' to create a default configuration.")

        elif args.set_backend:
            # 设置后端
            try:
                config = config_manager.load_config()
            except FileNotFoundError:
                config = ASRConfig(backend=args.set_backend)

            config.backend = args.set_backend
            config_manager.save_config(config)
            print(f"Backend set to: {args.set_backend}")

        elif args.set_volcengine:
            # 设置VolcEngine配置
            try:
                config = config_manager.load_config()
            except FileNotFoundError:
                config = ASRConfig(backend='volcengine')

            # 解析VolcEngine配置参数
            parts = args.set_volcengine.split(',')
            if len(parts) < 3:
                print("Error: VolcEngine config format: app_id,access_token,secret_key[,cluster]")
                return 1

            app_id, access_token, secret_key = parts[:3]
            cluster = parts[3] if len(parts) > 3 else 'volcano_asr'

            config.volcengine = VolcEngineConfig(
                app_id=app_id.strip(),
                access_token=access_token.strip(),
                secret_key=secret_key.strip(),
                cluster=cluster.strip()
            )
            config.backend = 'volcengine'

            config_manager.save_config(config)
            print("VolcEngine configuration updated.")

        elif args.set_openai:
            # 设置OpenAI配置
            try:
                config = config_manager.load_config()
            except FileNotFoundError:
                config = ASRConfig(backend='openai')

            config.openai = OpenAIConfig(api_key=args.set_openai)
            config.backend = 'openai'

            config_manager.save_config(config)
            print("OpenAI configuration updated.")

        return 0

    except Exception as e:
        print(f"Configuration error: {e}")
        return 1


def batch_command(args):
    """执行批量处理命令"""
    try:
        # 加载配置
        config_manager = ConfigManager(args.config)

        if not args.no_use_env:
            print("Loading configuration from environment variables...")
            config = config_manager.load_from_env()
        else:
            try:
                config = config_manager.load_config()
            except FileNotFoundError:
                print(f"Configuration file not found: {config_manager.config_file}")
                print("Creating default configuration file...")
                config_manager.create_default_config()
                print("Please edit the configuration file and run again.")
                return 1

        # 覆盖配置中的参数
        if args.backend:
            config.backend = args.backend
        if args.language:
            config.language = args.language

        # 验证输入文件夹
        if not os.path.exists(args.input_folder):
            print(f"Error: Input folder not found: {args.input_folder}")
            return 1

        if not os.path.isdir(args.input_folder):
            print(f"Error: Input path is not a directory: {args.input_folder}")
            return 1

        # 创建ASR后端
        print(f"Using {config.backend} backend...")
        asr_backend = create_asr_backend(config)

        # 创建批量处理器
        max_workers = args.workers if args.workers else 1
        processor = BatchProcessor(asr_backend, max_workers=max_workers)

        # 优化中英文混合内容的语言设置
        if args.auto_language:
            print("Auto language detection enabled for Chinese-English mixed content")
            config.language = 'zh-CN'  # 默认使用中文模式，对中英混合支持较好

        # 查找音频文件
        try:
            audio_files = processor.find_audio_files(args.input_folder)
            if not audio_files:
                print(f"No supported audio files found in: {args.input_folder}")
                print(f"Supported formats: {', '.join(asr_backend.get_supported_formats())}")
                return 1

            print(f"Found {len(audio_files)} audio files")
            if args.verbose:
                for i, file in enumerate(audio_files[:10], 1):
                    print(f"  {i}. {os.path.basename(file)}")
                if len(audio_files) > 10:
                    print(f"  ... and {len(audio_files) - 10} more files")

        except Exception as e:
            print(f"Error scanning input folder: {e}")
            return 1

        # 创建输出文件夹
        output_folder = args.output_folder
        os.makedirs(output_folder, exist_ok=True)
        print(f"Output folder: {output_folder}")

        # 设置进度显示
        progress_callback = create_progress_display() if not args.quiet else None

        # 执行批量处理
        print(f"\nStarting batch processing with {max_workers} workers...")
        if config.language:
            print(f"Language: {config.language}")

        result = processor.process_folder(
            input_folder=args.input_folder,
            output_folder=output_folder,
            language=config.language,
            overwrite=args.overwrite,
            max_files=args.max_files,
            smart_skip=True,  # 默认启用智能跳过
            output_format=args.output_format,
            progress_callback=progress_callback
        )

        # 显示处理结果
        print(f"\n{'='*50}")
        print(f"Batch processing completed!")
        print(f"Total files: {result['total']}")
        print(f"Successfully processed: {result['completed']}")
        print(f"Failed: {result['failed']}")
        print(f"Duration: {result['duration']:.1f} seconds")

        if result['failed'] > 0:
            print(f"\nFailed files:")
            for error in result['errors']:
                print(f"  ✗ {error}")

        if args.verbose and result['completed'] > 0:
            print(f"\nSuccessfully processed files:")
            for file in result['completed_files'][:10]:
                print(f"  ✓ {file}")
            if len(result['completed_files']) > 10:
                print(f"  ... and {len(result['completed_files']) - 10} more files")

        return 0 if result['failed'] == 0 else 1

    except Exception as e:
        print(f"Batch processing error: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="SRT Extractor - 音频转字幕工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  %(prog)s transcribe audio.wav                     # 使用默认配置转录
  %(prog)s transcribe audio.mp3 -o subtitles.srt   # 指定输出文件
  %(prog)s transcribe audio.wav -b openai          # 使用OpenAI后端
  %(prog)s transcribe audio.wav -l en-US           # 指定语言
  %(prog)s transcribe audio.wav --use-env          # 使用环境变量配置

  %(prog)s batch ./audio_folder ./output           # 批量处理文件夹
  %(prog)s batch ./mp3_files ./srt_files -w 5     # 使用5个并发处理
  %(prog)s batch ./audio ./output --auto-language # 自动检测中英文混合
  %(prog)s batch ./audio ./output --overwrite     # 覆盖已存在的文件

  %(prog)s config --init                           # 创建默认配置文件
  %(prog)s config --show                           # 显示当前配置
  %(prog)s config --set-backend openai             # 设置默认后端
        """
    )

    # 全局参数
    parser.add_argument('-c', '--config', help='配置文件路径')
    parser.add_argument('-v', '--verbose', action='store_true', help='详细输出')

    subparsers = parser.add_subparsers(dest='command', help='可用命令')

    # transcribe 命令
    transcribe_parser = subparsers.add_parser('transcribe', help='转录音频文件')
    transcribe_parser.add_argument('audio_file', help='音频文件路径')
    transcribe_parser.add_argument('-o', '--output', help='输出文件路径')
    transcribe_parser.add_argument('-b', '--backend', choices=['volcengine', 'openai'], help='ASR后端')
    transcribe_parser.add_argument('-l', '--language', help='语言代码 (如: zh-CN, en-US)')
    transcribe_parser.add_argument('--output-format', choices=['srt', 'txt'], default='srt', help='输出格式 (默认: srt)')
    transcribe_parser.add_argument('--no-use-env', action='store_true', help='不使用环境变量配置（默认使用环境变量）')
    transcribe_parser.add_argument('--no-merge', action='store_true', help='不合并转录片段')
    transcribe_parser.add_argument('--validate', action='store_true', help='验证SRT片段')

    # config 命令
    config_parser = subparsers.add_parser('config', help='配置管理')
    config_group = config_parser.add_mutually_exclusive_group(required=True)
    config_group.add_argument('--init', action='store_true', help='创建默认配置文件')
    config_group.add_argument('--show', action='store_true', help='显示当前配置')
    config_group.add_argument('--set-backend', choices=['volcengine', 'openai'], help='设置默认后端')
    config_group.add_argument('--set-volcengine', help='设置VolcEngine配置: app_id,access_token,secret_key[,cluster]')
    config_group.add_argument('--set-openai', help='设置OpenAI API密钥')

    # batch 命令
    batch_parser = subparsers.add_parser('batch', help='批量处理文件夹中的音频文件')
    batch_parser.add_argument('input_folder', help='输入文件夹路径')
    batch_parser.add_argument('output_folder', help='输出文件夹路径')
    batch_parser.add_argument('-b', '--backend', choices=['volcengine', 'openai'], help='ASR后端')
    batch_parser.add_argument('-l', '--language', help='语言代码 (如: zh-CN, en-US)')
    batch_parser.add_argument('-w', '--workers', type=int, help='并发处理数 (默认: 1)')
    batch_parser.add_argument('--max-files', type=int, help='最大处理文件数量 (用于测试或限制处理)')
    batch_parser.add_argument('--output-format', choices=['srt', 'txt'], default='srt', help='输出格式 (默认: srt)')
    batch_parser.add_argument('--no-use-env', action='store_true', help='不使用环境变量配置（默认使用环境变量）')
    batch_parser.add_argument('--overwrite', action='store_true', help='覆盖已存在的文件')
    batch_parser.add_argument('--auto-language', action='store_true', help='自动优化中英文混合内容')
    batch_parser.add_argument('--quiet', action='store_true', help='静默模式，不显示进度')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    # 执行对应命令
    if args.command == 'transcribe':
        return transcribe_command(args)
    elif args.command == 'config':
        return config_command(args)
    elif args.command == 'batch':
        return batch_command(args)
    else:
        parser.print_help()
        return 1


if __name__ == '__main__':
    sys.exit(main())
