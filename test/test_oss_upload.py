#!/usr/bin/env python3
"""测试阿里云OSS上传功能"""

import os
from helpers import DATA_DIR, reset_environment
from src.asr_backends.volcengine import VolcEngineASR
from src.utils.config import ConfigManager


reset_environment()

def test_oss_upload():
    """测试OSS文件上传功能"""

    # 加载环境变量配置
    config_manager = ConfigManager()
    try:
        config = config_manager.load_from_env('.env')
        print(f"✅ Configuration loaded successfully")
        print(f"📋 Backend: {config.backend}")
        print(f"🔑 OSS Access Key ID: {os.getenv('OSS_ACCESS_KEY_ID', 'Not set')}")
        print(f"🪣 OSS Bucket: {os.getenv('OSS_BUCKET', 'Not set')}")
        print(f"🌍 OSS Region: {os.getenv('OSS_REGION', 'Not set')}")
        print()
    except Exception as e:
        print(f"❌ Configuration loading failed: {e}")
        return False

    # 创建VolcEngineASR实例
    backend_config = {
        'app_id': config.volcengine.app_id,
        'access_token': config.volcengine.access_token,
        'secret_key': config.volcengine.secret_key,
        'cluster': config.volcengine.cluster
    }

    volcengine = VolcEngineASR(backend_config)

    # 测试文件路径 - 使用小文件测试
    test_file = DATA_DIR / "test_small.txt"

    print("Testing OSS upload functionality...")
    print(f"Test file: {test_file}")
    print()

    if not test_file.exists():
        print(f"❌ Test file not found: {test_file}")
        return False

    try:
        # 测试上传
        print("🚀 Starting upload...")
        url = volcengine._upload_audio_file(str(test_file))
        print(f"✅ Upload successful!")
        print(f"📁 OSS URL: {url}")
        return True

    except Exception as e:
        print(f"❌ Upload failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    print("=" * 50)
    print("OSS Upload Test")
    print("=" * 50)

    success = test_oss_upload()

    print()
    print("=" * 50)
    if success:
        print("✅ OSS upload test PASSED!")
    else:
        print("❌ OSS upload test FAILED!")
    print("=" * 50)
