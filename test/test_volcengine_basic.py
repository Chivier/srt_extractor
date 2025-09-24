#!/usr/bin/env python3
"""快速测试VolcEngine基本功能"""

import os
from helpers import reset_environment
from src.utils.config import ConfigManager
from src.asr_backends.volcengine import VolcEngineASR


reset_environment()

def test_volcengine_basic():
    """测试VolcEngine基本功能"""

    print("🔧 Loading configuration...")
    config_manager = ConfigManager()
    config = config_manager.load_from_env('.env')

    print("✅ Configuration loaded")
    print(f"📋 Backend: {config.backend}")
    print(f"🔑 OSS Available: {os.getenv('OSS_ACCESS_KEY_ID') is not None}")
    print()

    # 创建VolcEngine实例
    backend_config = {
        'app_id': config.volcengine.app_id,
        'access_token': config.volcengine.access_token,
        'secret_key': config.volcengine.secret_key,
        'cluster': config.volcengine.cluster
    }

    volcengine = VolcEngineASR(backend_config)
    print("✅ VolcEngine ASR instance created")

    # 测试在线URL（不需要上传）
    test_url = "https://ttc-advisory-oss.oss-cn-hangzhou.aliyuncs.com/lark_audio/int/T_APLA_1941058348698869760.mp3"
    print(f"🎵 Testing with online URL: {test_url}")

    try:
        # 只测试任务提交，不等待完成
        task_id, x_tt_logid = volcengine._submit_task(test_url)
        print(f"✅ Task submitted successfully!")
        print(f"📝 Task ID: {task_id}")
        print(f"📋 Log ID: {x_tt_logid}")
        return True

    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    print("=" * 50)
    print("VolcEngine Basic Functionality Test")
    print("=" * 50)

    success = test_volcengine_basic()

    print()
    print("=" * 50)
    if success:
        print("✅ Basic functionality test PASSED!")
        print("ℹ️  You can now run full batch processing")
    else:
        print("❌ Basic functionality test FAILED!")
    print("=" * 50)
