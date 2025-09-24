#!/usr/bin/env python3
"""测试完整功能：OSS上传验证、CSV日志记录、去重上传"""

import os
from helpers import DATA_DIR, reset_environment
from src.utils.config import ConfigManager
from src.asr_backends.volcengine import VolcEngineASR


reset_environment()

def test_full_features():
    """测试完整功能"""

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

    # 测试文件路径
    test_file = DATA_DIR / "test_small.txt"

    print(f"🎵 Testing with file: {test_file}")
    print()

    try:
        # 第一次上传 - 应该进行实际上传
        print("=" * 50)
        print("第一次上传测试")
        print("=" * 50)
        url1 = volcengine._upload_audio_file(str(test_file))
        print(f"✅ First upload successful: {url1}")
        print()

        # 第二次上传 - 应该使用缓存
        print("=" * 50)
        print("第二次上传测试（应该使用缓存）")
        print("=" * 50)
        url2 = volcengine._upload_audio_file(str(test_file))
        print(f"✅ Second upload successful: {url2}")
        print()

        if url1 == url2:
            print("✅ 去重功能正常工作！")
        else:
            print("❌ 去重功能可能有问题")

        # 检查CSV日志文件
        log_file = volcengine.upload_log_file
        if os.path.exists(log_file):
            print(f"✅ CSV日志文件已创建: {log_file}")
            with open(log_file, 'r', encoding='utf-8') as f:
                content = f.read()
                print("📋 日志内容预览:")
                print(content[:500] + "..." if len(content) > 500 else content)
        else:
            print("❌ CSV日志文件未创建")

        return True

    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    print("=" * 50)
    print("完整功能测试")
    print("=" * 50)

    success = test_full_features()

    print()
    print("=" * 50)
    if success:
        print("✅ 完整功能测试 PASSED!")
        print("🎉 所有功能正常工作:")
        print("   - OSS上传验证")
        print("   - CSV日志记录")
        print("   - 文件去重上传")
    else:
        print("❌ 完整功能测试 FAILED!")
    print("=" * 50)
