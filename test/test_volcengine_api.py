#!/usr/bin/env python3
"""测试VolcEngine API连接的脚本"""

import requests
from helpers import reset_environment
from src.utils.config import ConfigManager


reset_environment()

def test_volcengine_api():
    """测试VolcEngine API连接"""
    try:
        # 加载配置
        config_manager = ConfigManager()
        config = config_manager.load_from_env('.env')

        print("Configuration loaded successfully:")
        print(f"Backend: {config.backend}")
        print(f"Language: {config.language}")

        if config.volcengine:
            print(f"VolcEngine App ID: {config.volcengine.app_id}")
            print(f"VolcEngine Cluster: {config.volcengine.cluster}")
            print(f"Has Access Token: {bool(config.volcengine.access_token)}")
            print(f"Has Secret Key: {bool(config.volcengine.secret_key)}")

            # 测试API端点可访问性
            print("\nTesting API endpoint accessibility...")
            api_url = "https://openspeech.bytedance.com/api/v1/auc"

            try:
                response = requests.get(api_url, timeout=10)
                print(f"API endpoint status: {response.status_code}")
                if response.status_code == 405:  # Method Not Allowed is expected for GET on POST endpoint
                    print("✓ API endpoint is accessible (405 Method Not Allowed is expected)")
                else:
                    print(f"Response: {response.text[:200]}...")

            except requests.RequestException as e:
                print(f"✗ Error accessing API endpoint: {e}")

        else:
            print("✗ VolcEngine configuration not found")

    except Exception as e:
        print(f"✗ Error: {e}")
        return False

    return True

if __name__ == '__main__':
    print("Testing VolcEngine API Configuration...")
    test_volcengine_api()
