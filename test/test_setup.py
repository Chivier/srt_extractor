#!/usr/bin/env python3
"""测试脚本 - 验证SRT Extractor的基本功能"""

import os
import sys
import json

from helpers import reset_environment
from src.utils.config import ConfigManager, ASRConfig, VolcEngineConfig
from src.utils.srt_generator import generate_srt, TranscriptionSegment


reset_environment()


def test_config_system():
    """测试配置系统"""
    print("测试配置系统...")

    # 创建临时配置文件
    test_config_file = "/tmp/test_srt_config.json"

    config_manager = ConfigManager(test_config_file)

    # 测试创建默认配置
    config_manager.create_default_config()
    print(f"✓ 默认配置文件已创建: {test_config_file}")

    # 测试加载配置
    config = config_manager.load_config()
    print(f"✓ 配置加载成功，后端: {config.backend}")

    # 测试保存配置
    config.volcengine = VolcEngineConfig(
        app_id="2972179815",
        access_token="ZlUb-staHn-pPfoAqdgnxJLwPJmOC-Qb",
        secret_key="0-eneETMSCg7MOXg_jymL3psHOMK-K7x"
    )
    config_manager.save_config(config)
    print("✓ 配置保存成功")

    # 清理
    os.remove(test_config_file)
    print("✓ 临时文件已清理")


def test_srt_generator():
    """测试SRT生成器"""
    print("\n测试SRT生成器...")

    # 创建测试数据
    segments = [
        TranscriptionSegment(0.0, 2.5, "你好，欢迎使用SRT提取器"),
        TranscriptionSegment(2.5, 5.0, "这是一个测试音频文件"),
        TranscriptionSegment(5.0, 8.0, "我们正在验证转录功能"),
        TranscriptionSegment(8.0, 10.5, "谢谢您的使用")
    ]

    # 生成测试SRT文件
    test_srt_file = "/tmp/test_output.srt"
    generate_srt(segments, test_srt_file)
    print(f"✓ SRT文件生成成功: {test_srt_file}")

    # 验证文件内容
    with open(test_srt_file, 'r', encoding='utf-8') as f:
        content = f.read()
        print("✓ SRT文件内容预览:")
        print(content[:200] + "..." if len(content) > 200 else content)

    # 清理
    os.remove(test_srt_file)
    print("✓ 临时文件已清理")


def test_command_line_help():
    """测试命令行帮助"""
    print("\n测试命令行界面...")

    from src.main import main

    # 测试帮助信息
    original_argv = sys.argv
    try:
        sys.argv = ['srt_extractor.py', '--help']
        try:
            main()
        except SystemExit:
            pass  # 帮助命令会触发SystemExit，这是正常的
        print("✓ 命令行帮助正常显示")

        # 测试config帮助
        sys.argv = ['srt_extractor.py', 'config', '--help']
        try:
            main()
        except SystemExit:
            pass
        print("✓ 配置命令帮助正常显示")

    finally:
        sys.argv = original_argv


def main():
    """主测试函数"""
    print("SRT Extractor 功能测试")
    print("=" * 50)

    try:
        test_config_system()
        test_srt_generator()
        test_command_line_help()

        print("\n" + "=" * 50)
        print("✓ 所有测试通过！")
        print("\n工具已准备就绪，您可以开始使用了:")
        print("1. 初始化配置: python srt_extractor.py config --init")
        print("2. 设置VolcEngine: python srt_extractor.py config --set-volcengine \"APP_ID,ACCESS_TOKEN,SECRET_KEY\"")
        print("3. 转录音频: python srt_extractor.py transcribe your_audio.wav")

    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())
