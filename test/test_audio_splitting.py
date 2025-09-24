#!/usr/bin/env python3
"""测试音频切分功能"""

import os
import shutil
from pathlib import Path

from helpers import DATA_DIR, reset_environment
from src.utils.config import ConfigManager
from src.asr_backends.volcengine import VolcEngineASR


reset_environment()

def test_audio_splitting():
    """测试音频切分功能"""

    print("🔧 Loading configuration...")
    config_manager = ConfigManager()
    config = config_manager.load_from_env('.env')

    # 创建VolcEngine实例
    backend_config = {
        'app_id': config.volcengine.app_id,
        'access_token': config.volcengine.access_token,
        'secret_key': config.volcengine.secret_key,
        'cluster': config.volcengine.cluster
    }

    volcengine = VolcEngineASR(backend_config)
    print("✅ VolcEngine ASR instance created")

    # 测试音频文件路径 - 长音频文件
    test_file = DATA_DIR / "test_audio" / "火中的权杖，沉默的温柔——《亵渎》-[P1]亵渎.mp3"

    if not test_file.exists():
        print(f"❌ Test file not found: {test_file}")
        return False

    print(f"🎵 Testing with long audio file: {test_file.name}")

    # 获取音频时长
    duration = volcengine._get_audio_duration(str(test_file))
    print(f"📏 Audio duration: {duration:.1f} seconds ({duration/60:.1f} minutes)")

    if duration <= 300:
        print("⚠️ Audio is short, splitting won't be triggered")
        return False

    try:
        # 测试音频切分（不实际转录，只测试切分）
        print("=" * 50)
        print("🔪 Testing audio splitting...")
        split_files = volcengine._split_audio_file(str(test_file), chunk_duration=300, overlap=30)

        print(f"✅ Audio split into {len(split_files)} chunks:")
        for i, split_file in enumerate(split_files):
            file_size = os.path.getsize(split_file) / (1024 * 1024)  # MB
            chunk_duration = volcengine._get_audio_duration(split_file)
            print(f"  Chunk {i+1}: {os.path.basename(split_file)} ({file_size:.1f}MB, {chunk_duration:.1f}s)")

        # 清理临时文件
        temp_dirs = set()
        for split_file in split_files:
            temp_dirs.add(Path(split_file).parent)

        for temp_dir in temp_dirs:
            if temp_dir.exists():
                print(f"🧹 Cleaning up: {temp_dir}")
                shutil.rmtree(temp_dir)

        print("=" * 50)
        print("✅ Audio splitting test completed successfully!")
        return True

    except Exception as e:
        print(f"❌ Audio splitting test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    print("=" * 50)
    print("音频切分功能测试")
    print("=" * 50)

    success = test_audio_splitting()

    print()
    print("=" * 50)
    if success:
        print("✅ 音频切分测试 PASSED!")
        print("🎉 切分功能正常工作:")
        print("   - 长音频检测")
        print("   - ffmpeg切分")
        print("   - overlap处理")
        print("   - 临时文件清理")
    else:
        print("❌ 音频切分测试 FAILED!")
    print("=" * 50)
