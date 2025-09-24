import os
import json
from typing import Dict, Any, Optional
from dataclasses import dataclass, asdict


@dataclass
class VolcEngineConfig:
    """火山引擎配置"""
    app_id: str
    access_token: str
    secret_key: str
    cluster: str = "volcano_asr"


@dataclass
class OpenAIConfig:
    """OpenAI配置"""
    api_key: str
    model: str = "whisper-1"
    base_url: str = "https://api.openai.com/v1"


@dataclass
class ASRConfig:
    """ASR配置类"""
    backend: str  # 'volcengine' 或 'openai'
    language: Optional[str] = None  # 语言代码
    volcengine: Optional[VolcEngineConfig] = None
    openai: Optional[OpenAIConfig] = None


class ConfigManager:
    """配置管理器"""

    def __init__(self, config_file: Optional[str] = None):
        """
        初始化配置管理器

        Args:
            config_file: 配置文件路径，如果为None则使用默认路径
        """
        if config_file is None:
            # 默认配置文件路径
            home_dir = os.path.expanduser("~")
            self.config_file = os.path.join(home_dir, ".srt_extractor", "config.json")
        else:
            self.config_file = config_file

        self.config = None

    def load_config(self) -> ASRConfig:
        """
        加载配置文件

        Returns:
            ASR配置对象

        Raises:
            FileNotFoundError: 配置文件不存在
            ValueError: 配置文件格式错误
        """
        if not os.path.exists(self.config_file):
            raise FileNotFoundError(f"Configuration file not found: {self.config_file}")

        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                config_data = json.load(f)

            self.config = self._parse_config(config_data)
            return self.config

        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in configuration file: {e}")
        except Exception as e:
            raise ValueError(f"Error loading configuration: {e}")

    def save_config(self, config: ASRConfig) -> None:
        """
        保存配置到文件

        Args:
            config: ASR配置对象

        Raises:
            IOError: 文件写入失败
        """
        try:
            # 确保目录存在
            os.makedirs(os.path.dirname(self.config_file), exist_ok=True)

            config_data = self._config_to_dict(config)

            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2, ensure_ascii=False)

            self.config = config

        except Exception as e:
            raise IOError(f"Error saving configuration: {e}")

    def _load_env_file(self, env_file: str = '.env') -> Dict[str, str]:
        """
        加载.env文件并解析环境变量

        Args:
            env_file: .env文件路径

        Returns:
            环境变量字典
        """
        env_vars = {}
        if os.path.exists(env_file):
            with open(env_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        env_vars[key.strip()] = value.strip().strip('"').strip("'")
        return env_vars

    def load_from_env(self, env_file: str = '.env') -> ASRConfig:
        """
        从环境变量或.env文件加载配置

        Args:
            env_file: .env文件路径

        Returns:
            ASR配置对象
        """
        # 首先加载.env文件
        env_vars = self._load_env_file(env_file)

        # 获取配置值，优先使用.env文件，然后是系统环境变量
        def get_env_var(key: str, default: str = None) -> str:
            value = env_vars.get(key) or os.getenv(key, default)
            return value

        # 设置OSS相关环境变量到系统环境中
        oss_vars = ['OSS_ACCESS_KEY_ID', 'OSS_ACCESS_KEY_SECRET', 'OSS_BUCKET', 'OSS_REGION', 'OSS_PATH']
        for var in oss_vars:
            value = get_env_var(var)
            if value:
                os.environ[var] = value

        backend = get_env_var('ASR_BACKEND', 'volcengine')
        language = get_env_var('ASR_LANGUAGE')

        volcengine_config = None
        openai_config = None

        if backend == 'volcengine':
            app_id = get_env_var('VOLCENGINE_APP_ID')
            access_token = get_env_var('VOLCENGINE_ACCESS_TOKEN')
            secret_key = get_env_var('VOLCENGINE_SECRET_KEY')
            cluster = get_env_var('VOLCENGINE_CLUSTER', 'volcano_asr')

            if not all([app_id, access_token, secret_key]):
                raise ValueError("VolcEngine configuration incomplete. Required: VOLCENGINE_APP_ID, VOLCENGINE_ACCESS_TOKEN, VOLCENGINE_SECRET_KEY")

            volcengine_config = VolcEngineConfig(
                app_id=app_id,
                access_token=access_token,
                secret_key=secret_key,
                cluster=cluster
            )

        elif backend == 'openai':
            api_key = get_env_var('OPENAI_API_KEY')
            model = get_env_var('OPENAI_MODEL', 'whisper-1')
            base_url = get_env_var('OPENAI_BASE_URL', 'https://api.openai.com/v1')

            if not api_key:
                raise ValueError("OpenAI configuration incomplete. Required: OPENAI_API_KEY")

            openai_config = OpenAIConfig(
                api_key=api_key,
                model=model,
                base_url=base_url
            )

        else:
            raise ValueError(f"Unsupported backend: {backend}")

        self.config = ASRConfig(
            backend=backend,
            language=language,
            volcengine=volcengine_config,
            openai=openai_config
        )

        return self.config

    def create_default_config(self) -> None:
        """创建默认配置文件模板"""
        default_config = {
            "backend": "volcengine",
            "language": "zh-CN",
            "volcengine": {
                "app_id": "YOUR_APP_ID",
                "access_token": "YOUR_ACCESS_TOKEN",
                "secret_key": "YOUR_SECRET_KEY",
                "cluster": "volcano_asr"
            },
            "openai": {
                "api_key": "YOUR_OPENAI_API_KEY",
                "model": "whisper-1",
                "base_url": "https://api.openai.com/v1"
            }
        }

        # 确保目录存在
        os.makedirs(os.path.dirname(self.config_file), exist_ok=True)

        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(default_config, f, indent=2, ensure_ascii=False)

        print(f"Default configuration created at: {self.config_file}")
        print("Please edit the configuration file with your actual credentials.")

    def _parse_config(self, config_data: Dict[str, Any]) -> ASRConfig:
        """解析配置数据"""
        backend = config_data.get('backend')
        if not backend:
            raise ValueError("Backend not specified in configuration")

        language = config_data.get('language')

        volcengine_config = None
        openai_config = None

        if 'volcengine' in config_data:
            vc_data = config_data['volcengine']
            volcengine_config = VolcEngineConfig(
                app_id=vc_data.get('app_id', ''),
                access_token=vc_data.get('access_token', ''),
                secret_key=vc_data.get('secret_key', ''),
                cluster=vc_data.get('cluster', 'volcano_asr')
            )

        if 'openai' in config_data:
            oa_data = config_data['openai']
            openai_config = OpenAIConfig(
                api_key=oa_data.get('api_key', ''),
                model=oa_data.get('model', 'whisper-1'),
                base_url=oa_data.get('base_url', 'https://api.openai.com/v1')
            )

        return ASRConfig(
            backend=backend,
            language=language,
            volcengine=volcengine_config,
            openai=openai_config
        )

    def _config_to_dict(self, config: ASRConfig) -> Dict[str, Any]:
        """将配置对象转换为字典"""
        result = {
            "backend": config.backend,
            "language": config.language
        }

        if config.volcengine:
            result["volcengine"] = asdict(config.volcengine)

        if config.openai:
            result["openai"] = asdict(config.openai)

        return result

    def get_backend_config(self, backend: str) -> Dict[str, Any]:
        """
        获取指定后端的配置

        Args:
            backend: 后端名称

        Returns:
            后端配置字典
        """
        if not self.config:
            raise ValueError("Configuration not loaded")

        if backend == 'volcengine':
            if not self.config.volcengine:
                raise ValueError("VolcEngine configuration not found")
            return asdict(self.config.volcengine)

        elif backend == 'openai':
            if not self.config.openai:
                raise ValueError("OpenAI configuration not found")
            return asdict(self.config.openai)

        else:
            raise ValueError(f"Unsupported backend: {backend}")


def get_config_path() -> str:
    """获取默认配置文件路径"""
    home_dir = os.path.expanduser("~")
    return os.path.join(home_dir, ".srt_extractor", "config.json")