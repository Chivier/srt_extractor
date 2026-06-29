# SRT Extractor

一个支持多个ASR后端的音频转字幕工具，可以将音频文件转换为SRT字幕文件。

## 功能特性

- 🎯 **模块化设计**: 支持多个ASR后端，易于扩展
- 🔥 **VolcEngine支持**: 集成火山引擎ASR服务
- 🤖 **OpenAI Whisper支持**: 集成OpenAI Whisper API
- 📄 **SRT生成**: 自动生成标准SRT字幕文件
- ⚙️ **灵活配置**: 支持配置文件和环境变量
- 🛡️ **错误处理**: 完善的错误处理和验证机制

## 安装

### 方法1: 直接运行
```bash
git clone <repository-url>
cd srt_extractor
pip install -r requirements.txt
```

### 方法2: 安装包
```bash
pip install -e .
```

## 快速开始

### 1. 初始化配置

```bash
python srt_extractor.py config --init
```

这将在 `~/.srt_extractor/config.json` 创建默认配置文件。

### 2. 配置ASR后端

#### 配置VolcEngine
```bash
python srt_extractor.py config --set-volcengine "APP_ID,ACCESS_TOKEN,SECRET_KEY"
```

#### 配置OpenAI
```bash
python srt_extractor.py config --set-openai "YOUR_OPENAI_API_KEY"
```

### 3. 转录音频

```bash
# 使用默认配置
python srt_extractor.py transcribe audio.wav

# 指定输出文件
python srt_extractor.py transcribe audio.mp3 -o subtitles.srt

# 使用特定后端
python srt_extractor.py transcribe audio.wav -b openai

# 指定语言
python srt_extractor.py transcribe audio.wav -l en-US

# 批量处理文件夹
python srt_extractor.py batch ./audio_folder ./output_folder

# 批量处理，使用5个并发，自动优化中英文混合
python srt_extractor.py batch ./mp3_files ./srt_files -w 5 --auto-language

# 批量处理，覆盖已存在的文件
python srt_extractor.py batch ./audio ./output --overwrite
```

### 批量处理功能

支持批量处理文件夹中的所有音频文件，特别优化了中英文混合环境：

```bash
# 基本批量处理
python srt_extractor.py batch input_folder output_folder

# 高级批量处理选项
python srt_extractor.py batch input_folder output_folder \
  --auto-language \      # 自动优化中英文混合内容
  --workers 5 \          # 使用5个并发处理
  --overwrite \          # 覆盖已存在的文件
  --backend openai       # 指定ASR后端
```

## 配置说明

### 配置文件格式

```json
{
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
```

### 环境变量配置

```bash
# ASR后端选择
export ASR_BACKEND=volcengine  # 或 openai
export ASR_LANGUAGE=zh-CN

# VolcEngine配置
export VOLCENGINE_APP_ID=your_app_id
export VOLCENGINE_ACCESS_TOKEN=your_access_token
export VOLCENGINE_SECRET_KEY=your_secret_key
export VOLCENGINE_CLUSTER=volcano_asr

# OpenAI配置
export OPENAI_API_KEY=your_api_key
export OPENAI_MODEL=whisper-1
export OPENAI_BASE_URL=https://api.openai.com/v1
```

使用环境变量：
```bash
python srt_extractor.py transcribe audio.wav --use-env
```

## 命令行参考

### transcribe 命令

转录音频文件为SRT字幕：

```bash
python srt_extractor.py transcribe [OPTIONS] AUDIO_FILE
```

**参数：**
- `AUDIO_FILE`: 音频文件路径

**选项：**
- `-o, --output`: 输出SRT文件路径
- `-b, --backend`: ASR后端 (volcengine, openai)
- `-l, --language`: 语言代码 (如: zh-CN, en-US)
- `--use-env`: 使用环境变量配置
- `--no-merge`: 不合并转录片段
- `--validate`: 验证SRT片段

### config 命令

管理配置：

```bash
python srt_extractor.py config [OPTIONS]
```

**选项：**
- `--init`: 创建默认配置文件
- `--show`: 显示当前配置
- `--set-backend`: 设置默认后端
- `--set-volcengine`: 设置VolcEngine配置
- `--set-openai`: 设置OpenAI API密钥

### batch 命令

批量处理文件夹中的音频文件：

```bash
python srt_extractor.py batch [OPTIONS] INPUT_FOLDER OUTPUT_FOLDER
```

**参数：**
- `INPUT_FOLDER`: 输入文件夹路径
- `OUTPUT_FOLDER`: 输出文件夹路径

**选项：**
- `-b, --backend`: ASR后端 (volcengine, openai)
- `-l, --language`: 语言代码 (如: zh-CN, en-US)
- `-w, --workers`: 并发处理数 (默认: 3)
- `--use-env`: 使用环境变量配置
- `--overwrite`: 覆盖已存在的SRT文件
- `--auto-language`: 自动优化中英文混合内容
- `--quiet`: 静默模式，不显示进度

**特性：**
- 🚀 **并发处理**: 支持多线程并发处理多个文件
- 🎯 **智能过滤**: 自动识别支持的音频格式
- 📊 **实时进度**: 显示处理进度和统计信息
- 🛡️ **错误处理**: 单个文件失败不影响其他文件处理
- 🔄 **断点续传**: 支持跳过已存在的文件（除非使用 --overwrite）
- 🌏 **中英优化**: 特别优化中英文混合内容的识别效果

## 支持的音频格式

### VolcEngine
- WAV
- MP3
- FLAC

### OpenAI Whisper
- MP3
- MP4
- MPEG
- MPGA
- M4A
- WAV
- WEBM
- FLAC
- OGG

## 支持的语言

### VolcEngine
- 中文简体 (zh-CN)
- 英语 (en-US)
- 中文繁体 (zh-TW)
- 日语 (ja-JP)
- 韩语 (ko-KR)

### OpenAI Whisper
支持99种语言，包括但不限于：
- 中文 (zh-CN, zh-TW)
- 英语 (en-US)
- 日语 (ja-JP)
- 韩语 (ko-KR)
- 西班牙语 (es-ES)
- 法语 (fr-FR)
- 德语 (de-DE)
- 意大利语 (it-IT)
- 葡萄牙语 (pt-BR)
- 俄语 (ru-RU)

## 示例

### 基本使用
```bash
# 转录中文音频
python srt_extractor.py transcribe speech.wav -l zh-CN

# 转录英文音频并保存到指定位置
python srt_extractor.py transcribe english_audio.mp3 -l en-US -o /path/to/subtitles.srt

# 使用OpenAI Whisper转录
python srt_extractor.py transcribe audio.wav -b openai
```

### 配置管理
```bash
# 查看当前配置
python srt_extractor.py config --show

# 切换到OpenAI后端
python srt_extractor.py config --set-backend openai

# 更新VolcEngine配置
python srt_extractor.py config --set-volcengine "2972179815,ZlUb-staHn-pPfoAqdgnxJLwPJmOC-Qb,0-eneETMSCg7MOXg_jymL3psHOMK-K7x"
```

### 批量处理示例

特别适合您的中英文混合环境：

```bash
# 处理包含mp3文件的文件夹，输出到output文件夹
python srt_extractor.py batch ./mp3_folder ./output

# 中英文混合内容优化处理，使用5个并发
python srt_extractor.py batch ./audio_files ./srt_files \
  --auto-language \
  --workers 5 \
  --backend volcengine

# 使用uv运行批量转换并输出TXT字幕
uv run python srt_extractor.py batch ./mp3 ./srt_files \
  --auto-language \
  --workers 4 \
  --backend volcengine \
  --output-format txt

# 处理时显示详细信息
python srt_extractor.py -v batch ./input ./output --auto-language

# 覆盖已存在的SRT文件
python srt_extractor.py batch ./audio ./output --overwrite

# 静默处理（无进度显示）
python srt_extractor.py batch ./audio ./output --quiet
```

### 文稿清洗示例

使用内置清洗脚本将 SRT 或 TXT 转为可读的 Markdown：

```bash
# 读取转写脚本并输出为 Markdown
python srt_cleaner.py ./srt_files/sample.srt \
  --output ./srt_files/sample_clean.md

# 指定自定义模型或 API 入口（例如 DeepSeek）
python srt_cleaner.py ./srt_files/sample.txt \
  --model deepseek-chat \
  --base-url https://api.deepseek.com \
  --reasoning-effort minimal

# 批量清洗整个目录，输出到指定文件夹
python srt_cleaner.py ./srt_files \
  --output ./clean_markdown \
  --max-workers 6

# 长文本可设置自动切分策略
python srt_cleaner.py "./srt_files/说书人歌词里唱的是哪本书？.txt" \
  --max-chunk-tokens 1400 \
  --chunk-overlap 100 \
  --max-output-tokens 900 \
  --continuations 2
```

`srt_cleaner.py` 会优先从 `.env` 中读取所需的 AI 环境变量，支持以下键：

```bash
CLEANER_API_KEY=your_api_key          # 必填，DeepSeek/OpenAI 或兼容服务的密钥
CLEANER_MODEL=deepseek-chat           # 可选，可改为 openai/其他兼容模型
CLEANER_BASE_URL=https://api.deepseek.com      # 可选，可改为 OPENAI_BASE_URL 等
CLEANER_REASONING_EFFORT=minimal      # 可选，可设为 minimal/medium/high
CLEANER_MAX_WORKERS=6                 # 可选，批量清洗时的最大并发数
CLEANER_MAX_CHUNK_TOKENS=1500         # 可选，触发切分的最大近似token数
CLEANER_CHUNK_OVERLAP=80              # 可选，相邻片段保留的上下文token数
CLEANER_MAX_OUTPUT_TOKENS=700         # 可选，每个片段允许的最大输出token数
CLEANER_CONTINUATIONS=2               # 可选，如触发长度截断，追加“继续输出”的最大次数
```

切分参数说明：
- `--max-chunk-tokens` 仅指“输入片段”的近似 token 上限；模型输出长度由 `--max-output-tokens` 单独控制。
- 实际 token 统计为近似值（中文以单字估算、英文以单词估算），建议预留裕量。

输出会自动以 Markdown 格式保存到新文件，不会覆盖原始的 SRT/TXT。

**批量处理特色功能：**
- 📁 **自动扫描**: 递归扫描文件夹中的所有音频文件
- ⚡ **并发处理**: 默认3个并发，可通过 `-w` 调整
- 🎯 **智能识别**: 自动过滤非音频文件
- 📊 **进度显示**: 实时显示处理进度和成功/失败统计
- 🔄 **续传支持**: 跳过已存在的SRT文件，避免重复处理
- 🌏 **中英优化**: `--auto-language` 特别优化中英文混合内容

## 错误处理

工具提供详细的错误信息和建议：

```bash
# 启用详细输出
python srt_extractor.py transcribe audio.wav -v

# 验证生成的SRT文件
python srt_extractor.py transcribe audio.wav --validate
```

## 项目结构

```
srt_extractor/
├── src/
│   ├── asr_backends/          # ASR后端实现
│   │   ├── base.py           # 抽象基类
│   │   ├── volcengine.py     # VolcEngine实现
│   │   └── openai_whisper.py # OpenAI Whisper实现
│   ├── utils/                # 工具模块
│   │   ├── config.py         # 配置管理
│   │   └── srt_generator.py  # SRT生成器
│   └── main.py               # 主程序
├── srt_extractor.py          # 命令行入口
├── requirements.txt          # 依赖列表
├── setup.py                  # 安装配置
└── README.md                 # 说明文档
```

## 扩展开发

### 添加新的ASR后端

1. 继承 `ASRBackend` 基类
2. 实现必要的抽象方法
3. 在 `main.py` 中注册新后端

示例：
```python
from .base import ASRBackend, TranscriptionSegment

class NewASRBackend(ASRBackend):
    def transcribe_audio(self, audio_file_path, language=None):
        # 实现转录逻辑
        pass

    def get_supported_formats(self):
        return ['wav', 'mp3']

    def get_supported_languages(self):
        return ['zh-CN', 'en-US']
```

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request！
