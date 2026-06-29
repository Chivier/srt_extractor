#!/usr/bin/env python3
"""Convert SRT/TXT transcripts into polished Markdown paragraphs via an AI model."""

import argparse
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Optional, Tuple

import requests


CLEAN_PROMPT = (
    "请将ASR转写文本整理为可读段落：仅允许修正错别字、标点与分段；"
    "不得增加、删除或改写任何信息或词语，禁止意译或总结。"
    "必须确保原文每一句话在输出中都能找到对应句子（可仅在标点和空格上有差异）。"
    "专有名词、口号、署名与结尾口播须原样保留（仅可修正标点/空格）。"
    "只输出完整文稿，不要额外说明。"
)


def load_env_file(env_path: Path) -> None:
    """Load environment variables from a .env file if present."""

    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if line.startswith("export "):
            line = line[len("export "):].strip()

        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and key not in os.environ:
            os.environ[key] = value


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Clean an SRT/TXT transcript using an AI model and save as Markdown.",
    )
    parser.add_argument("input", type=str, help="Path to the source SRT or TXT file")
    parser.add_argument(
        "-o",
        "--output",
        type=str,
        help="Optional output Markdown path (default: alongside input with .md extension)",
    )
    parser.add_argument(
        "--env-file",
        type=str,
        default=".env",
        help="Path to the .env file that holds AI credentials (default: ./.env)",
    )
    parser.add_argument(
        "--model",
        type=str,
        help="Override the model name (falls back to CLEANER_MODEL or OPENAI_MODEL)",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        help="Override the API base URL (falls back to CLEANER_BASE_URL or OPENAI_BASE_URL)",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.2,
        help="Sampling temperature for the model (default: 0.2)",
    )
    parser.add_argument(
        "--reasoning-effort",
        choices=["minimal", "medium", "high"],
        help="Reasoning effort hint for supported models (default: CLEANER_REASONING_EFFORT or minimal)",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        help="Maximum number of concurrent clean jobs when processing directories (default: CLEANER_MAX_WORKERS or 3)",
    )
    parser.add_argument(
        "--max-chunk-tokens",
        type=int,
        help="Approximate input tokens per chunk (default: CLEANER_MAX_CHUNK_TOKENS or 1500)",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        help="Approximate tokens of context carried between chunks (default: CLEANER_CHUNK_OVERLAP or 80)",
    )
    parser.add_argument(
        "--max-output-tokens",
        type=int,
        help="Max tokens the model may generate per chunk (default: CLEANER_MAX_OUTPUT_TOKENS or 700)",
    )
    parser.add_argument(
        "--continuations",
        type=int,
        help="If a chunk hits token limit, number of follow-up continue calls (default: CLEANER_CONTINUATIONS or 2)",
    )
    return parser.parse_args()


def read_transcript(path: Path) -> str:
    """Read and normalise transcript content from an SRT or TXT file."""

    suffix = path.suffix.lower()
    if suffix not in {".srt", ".txt"}:
        raise ValueError(f"Unsupported file type: {suffix}. Expected .srt or .txt")

    text = path.read_text(encoding="utf-8")

    if suffix == ".txt":
        return text

    cleaned_lines: List[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.isdigit():
            continue
        if "-->" in line:
            continue
        cleaned_lines.append(line)

    return "\n".join(cleaned_lines)


def unique_path(path: Path) -> Path:
    """Return a unique path by appending a numeric suffix if needed."""

    if not path.exists():
        return path

    parent = path.parent
    stem = path.stem
    suffix = path.suffix or ".md"
    counter = 1
    while True:
        candidate = parent / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def collect_transcripts(target: Path) -> List[Path]:
    """Collect SRT/TXT files from a file or directory target."""

    if target.is_file():
        if target.suffix.lower() not in {".srt", ".txt"}:
            raise ValueError(f"Unsupported file type: {target.suffix}. Expected .srt or .txt")
        return [target]

    if target.is_dir():
        files: List[Path] = []
        for pattern in ("*.srt", "*.txt"):
            files.extend(target.rglob(pattern))
        unique_files = sorted({file for file in files})
        return unique_files

    raise FileNotFoundError(f"Input path does not exist: {target}")


def resolve_credentials(args: argparse.Namespace) -> tuple[str, str, str]:
    api_key = os.getenv("CLEANER_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing API key. Set CLEANER_API_KEY or OPENAI_API_KEY in the environment.")

    model = (
        args.model
        or os.getenv("CLEANER_MODEL")
        or os.getenv("OPENAI_MODEL")
        or "gpt-4o-mini"
    )

    base_url = (
        args.base_url
        or os.getenv("CLEANER_BASE_URL")
        or os.getenv("OPENAI_BASE_URL")
        or "https://api.openai.com/v1"
    )

    return api_key, model, base_url


def resolve_reasoning_effort(args: argparse.Namespace) -> Optional[str]:
    if args.reasoning_effort:
        return args.reasoning_effort

    env_effort = os.getenv("CLEANER_REASONING_EFFORT")
    if env_effort:
        normalized = env_effort.strip().lower()
        if normalized in {"minimal", "medium", "high"}:
            return normalized

    return "minimal"


def resolve_max_workers(args: argparse.Namespace) -> int:
    if args.max_workers:
        return max(1, args.max_workers)

    env_workers = os.getenv("CLEANER_MAX_WORKERS")
    if env_workers:
        try:
            value = int(env_workers)
            if value > 0:
                return value
        except ValueError:
            pass

    return 3


PARAGRAPH_SPLIT_PATTERN = re.compile(r"\n\s*\n+")

# CJK Unified Ideographs + Extensions A, CJK Compatibility Ideographs
_CJK_RE = re.compile(r"[\u4E00-\u9FFF\u3400-\u4DBF\uF900-\uFAFF]")
_ASCII_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?")


def approx_token_count(text: str) -> int:
    """Rough token estimate that works for CJK and Latin.

    - CJK characters ≈ 1 token each
    - ASCII alphanumeric word sequences ≈ 1 token each
    """
    cjk = len(_CJK_RE.findall(text))
    ascii_words = len(_ASCII_WORD_RE.findall(text))
    return cjk + ascii_words


def split_text_by_tokens(text: str, max_tokens: int) -> List[str]:
    if approx_token_count(text) <= max_tokens:
        return [text]

    segments: List[str] = []
    current_parts: List[str] = []
    current_tokens = 0

    for match in re.finditer(r"\S+\s*|\n", text):
        piece = match.group()
        piece_tokens = approx_token_count(piece)

        if current_parts and current_tokens + piece_tokens > max_tokens:
            segment = ''.join(current_parts).strip()
            if segment:
                segments.append(segment)
            current_parts = []
            current_tokens = 0

        current_parts.append(piece)
        current_tokens += piece_tokens

    if current_parts:
        segment = ''.join(current_parts).strip()
        if segment:
            segments.append(segment)

    if not segments and text.strip():
        segments.append(text.strip())

    return segments


def extract_overlap_context(text: str, overlap_tokens: int) -> str:
    if overlap_tokens <= 0:
        return ""

    # Build a simple mixed token stream for overlap: CJK chars + ASCII words
    tokens: List[str] = []
    idx = 0
    n = len(text)
    while idx < n:
        ch = text[idx]
        if _CJK_RE.match(ch):
            tokens.append(ch)
            idx += 1
            continue
        m = _ASCII_WORD_RE.match(text, idx)
        if m:
            tokens.append(m.group(0))
            idx = m.end()
            continue
        idx += 1

    if not tokens:
        return ""

    selected = tokens[-overlap_tokens:]
    return ''.join(selected)


def chunk_transcript(transcript: str, max_tokens: int, overlap_tokens: int) -> List[Tuple[str, str]]:
    paragraphs = PARAGRAPH_SPLIT_PATTERN.split(transcript)
    block_sequence: List[str] = []

    for index, raw_paragraph in enumerate(paragraphs):
        paragraph = raw_paragraph.strip()
        if not paragraph:
            continue

        for block in split_text_by_tokens(paragraph, max_tokens):
            block_sequence.append(block)

        if index != len(paragraphs) - 1:
            block_sequence.append('\n\n')

    if not block_sequence:
        cleaned = transcript.strip()
        return [(cleaned, "")] if cleaned else []

    chunks: List[Tuple[str, str]] = []
    current_parts: List[str] = []
    current_tokens = 0
    previous_overlap = ""

    def finalize_current_chunk() -> None:
        nonlocal current_parts, current_tokens, previous_overlap
        if not current_parts:
            return

        chunk_text = ''.join(current_parts).strip()
        if not chunk_text:
            current_parts = []
            current_tokens = 0
            return

        chunks.append((chunk_text, previous_overlap))
        previous_overlap = extract_overlap_context(chunk_text, overlap_tokens)
        current_parts = []
        current_tokens = 0

    for block in block_sequence:
        block_tokens = approx_token_count(block) if block != '\n\n' else 0

        if current_parts and block != '\n\n' and current_tokens + block_tokens > max_tokens:
            finalize_current_chunk()

        current_parts.append(block)
        if block != '\n\n':
            current_tokens += block_tokens

    finalize_current_chunk()

    if not chunks:
        cleaned = transcript.strip()
        return [(cleaned, "")] if cleaned else []

    # First chunk should not carry overlap context
    first_chunk, first_context = chunks[0]
    if first_context:
        chunks[0] = (first_chunk, "")

    return chunks


def resolve_chunk_settings(args: argparse.Namespace) -> Tuple[int, int]:
    default_max_tokens = 1500
    default_overlap = 80

    max_tokens = args.max_chunk_tokens
    if max_tokens is None:
        env_value = os.getenv("CLEANER_MAX_CHUNK_TOKENS")
        if env_value:
            try:
                max_tokens = int(env_value)
            except ValueError:
                max_tokens = default_max_tokens
    if max_tokens is None or max_tokens <= 0:
        max_tokens = default_max_tokens

    overlap_tokens = args.chunk_overlap
    if overlap_tokens is None:
        env_overlap = os.getenv("CLEANER_CHUNK_OVERLAP")
        if env_overlap:
            try:
                overlap_tokens = int(env_overlap)
            except ValueError:
                overlap_tokens = default_overlap
    if overlap_tokens is None or overlap_tokens < 0:
        overlap_tokens = default_overlap

    if overlap_tokens >= max_tokens:
        overlap_tokens = max_tokens // 4

    return max_tokens, overlap_tokens


def resolve_generation_settings(args: argparse.Namespace) -> Tuple[int, int]:
    default_max_output = 700
    default_continuations = 2

    max_output = args.max_output_tokens
    if max_output is None:
        env_out = os.getenv("CLEANER_MAX_OUTPUT_TOKENS")
        if env_out:
            try:
                max_output = int(env_out)
            except ValueError:
                max_output = default_max_output
    if max_output is None or max_output <= 0:
        max_output = default_max_output

    continuations = args.continuations
    if continuations is None:
        env_cont = os.getenv("CLEANER_CONTINUATIONS")
        if env_cont:
            try:
                continuations = int(env_cont)
            except ValueError:
                continuations = default_continuations
    if continuations is None or continuations < 0:
        continuations = default_continuations

    return max_output, continuations


def build_chat_endpoint(base_url: str) -> str:
    """Return the full chat completion endpoint for a given base URL."""

    normalized = base_url.strip()
    if not normalized:
        raise ValueError("Base URL cannot be empty")

    normalized = normalized.rstrip("/")
    if normalized.lower().endswith("/chat/completions"):
        return normalized

    return f"{normalized}/chat/completions"


UNIQUE_PATH_LOCK = threading.Lock()


def call_chat_completion(
    api_key: str,
    model: str,
    base_url: str,
    prompt: str,
    transcript: str,
    temperature: float,
    reasoning_effort: Optional[str],
    max_output_tokens: Optional[int] = None,
    previous_context: Optional[str] = None,
    chunk_index: Optional[int] = None,
    total_chunks: Optional[int] = None,
) -> Tuple[str, Optional[str]]:
    url = build_chat_endpoint(base_url)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    system_message = "You are a helpful assistant for polishing ASR transcripts."
    if reasoning_effort:
        system_message += f" Use reasoning effort: {reasoning_effort}."

    user_sections = [prompt]
    if total_chunks and chunk_index:
        user_sections.append(
            f"当前片段：{chunk_index}/{total_chunks}。请与其它片段保持逻辑一致，不要重复上文内容。"
        )

    if previous_context:
        user_sections.append("上文片段：")
        user_sections.append(previous_context)

    if total_chunks and chunk_index == total_chunks:
        user_sections.append(
            "这是最后一个片段：严格保留原文用词，不要任何同义替换；"
            "尤其是结尾口播/署名/口号必须逐字保留，仅可修正标点和换行。"
        )

    user_sections.append("当前内容：")
    user_sections.append(transcript)

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_message},
            {"role": "user", "content": "\n\n".join(user_sections)},
        ],
        "temperature": temperature,
    }
    if max_output_tokens is not None and max_output_tokens > 0:
        payload["max_tokens"] = max_output_tokens

    response = requests.post(url, headers=headers, data=json.dumps(payload), timeout=120)

    if response.status_code != 200:
        detail = response.text
        try:
            detail_json = response.json()
            detail = detail_json.get("error", {}).get("message", detail)
        except ValueError:
            pass
        raise RuntimeError(f"Chat completion request failed ({response.status_code}): {detail}")

    try:
        data = response.json()
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON response from API. Status: {response.status_code}, Body: {response.text[:500]}") from exc
    try:
        content = data["choices"][0]["message"]["content"].strip()
        finish_reason = data["choices"][0].get("finish_reason")
        return content, finish_reason
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Unexpected response payload: {data}") from exc


def clean_file(
    file_path: Path,
    target_path: Path,
    output_dir: Path,
    api_key: str,
    model: str,
    base_url: str,
    reasoning_effort: Optional[str],
    temperature: float,
    max_chunk_tokens: int,
    chunk_overlap: int,
    max_output_tokens: int,
    continuations: int,
    explicit_output: Optional[Path] = None,
) -> Tuple[bool, Path, str]:
    try:
        transcript = read_transcript(file_path)
    except Exception as exc:
        return False, file_path, f"Skipping {file_path}: {exc}"

    if not transcript.strip():
        return False, file_path, f"Skipping {file_path}: transcript is empty after preprocessing."

    chunks = chunk_transcript(transcript, max_chunk_tokens, chunk_overlap)
    if not chunks:
        return False, file_path, f"Skipping {file_path}: transcript yielded no content after chunking."

    cleaned_fragments: List[str] = []
    total_chunks = len(chunks)

    for index, (chunk_text, context_text) in enumerate(chunks, 1):
        try:
            piece, finish_reason = call_chat_completion(
                api_key=api_key,
                model=model,
                base_url=base_url,
                prompt=CLEAN_PROMPT,
                transcript=chunk_text,
                temperature=temperature,
                reasoning_effort=reasoning_effort,
                max_output_tokens=max_output_tokens,
                previous_context=context_text,
                chunk_index=index,
                total_chunks=total_chunks,
            )
        except Exception as exc:
            return (
                False,
                file_path,
                f"AI cleaning failed for {file_path} (chunk {index}/{total_chunks}): {exc}",
            )

        cleaned = piece.strip()

        steps = 0
        while finish_reason == "length" and steps < continuations:
            steps += 1
            try:
                cont_piece, finish_reason = call_chat_completion(
                    api_key=api_key,
                    model=model,
                    base_url=base_url,
                    prompt="请从上句末尾继续输出，保持相同风格，直到完整处理当前片段。不要重复已输出内容。",
                    transcript="",
                    temperature=temperature,
                    reasoning_effort=reasoning_effort,
                    max_output_tokens=max_output_tokens,
                    previous_context=cleaned[-800:] if len(cleaned) > 800 else cleaned,
                    chunk_index=index,
                    total_chunks=total_chunks,
                )
            except Exception as exc:
                return (
                    False,
                    file_path,
                    f"AI continuation failed for {file_path} (chunk {index}/{total_chunks}): {exc}",
                )
            cleaned += ("\n" if cleaned and not cleaned.endswith("\n") else "") + cont_piece.strip()

        cleaned_fragments.append(cleaned)

    cleaned_markdown = "\n\n".join(fragment for fragment in cleaned_fragments if fragment)

    # Tail guard: ensure Markdown ends with the same last non-empty line as the source
    def _last_non_empty_line(s: str) -> str:
        for line in reversed([ln.rstrip() for ln in s.splitlines()]):
            if line.strip():
                return line.strip()
        return ""

    def _normalize(s: str) -> str:
        return ''.join(s.split())

    src_tail = _last_non_empty_line(transcript)
    if src_tail:
        if _normalize(src_tail) not in _normalize(cleaned_markdown):
            cleaned_markdown = (cleaned_markdown.rstrip() + "\n\n" + src_tail)

    # Tail guard: ensure Markdown ends with the same last non-empty line as the source
    def _last_non_empty_line(s: str) -> str:
        for line in reversed([ln.rstrip() for ln in s.splitlines()]):
            if line.strip():
                return line.strip()
        return ""

    def _normalize(s: str) -> str:
        return ''.join(s.split())

    src_tail = _last_non_empty_line(transcript)
    if src_tail:
        if _normalize(src_tail) not in _normalize(cleaned_markdown):
            cleaned_markdown = (cleaned_markdown.rstrip() + "\n\n" + src_tail)

    if explicit_output is not None:
        candidate_path = explicit_output
        candidate_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        relative_parent = file_path.parent.relative_to(target_path) if target_path.is_dir() else Path()
        output_parent = output_dir / relative_parent
        output_parent.mkdir(parents=True, exist_ok=True)
        candidate_path = output_parent / f"{file_path.stem}.md"

    # If output already exists, skip writing (idempotent behavior)
    with UNIQUE_PATH_LOCK:
        if candidate_path.exists():
            return True, candidate_path, "SKIPPED"
        final_path = candidate_path

    try:
        final_path.write_text(cleaned_markdown, encoding="utf-8")
    except Exception as exc:
        return False, file_path, f"Failed to write output for {file_path}: {exc}"

    return True, final_path, ""


def main() -> int:
    args = parse_args()
    target_path = Path(args.input)

    if not target_path.exists():
        print(f"Input path does not exist: {target_path}")
        return 1

    target_path = target_path.resolve()

    load_env_file(Path(args.env_file))

    try:
        api_key, model, base_url = resolve_credentials(args)
    except RuntimeError as exc:
        print(str(exc))
        return 1

    reasoning_effort = resolve_reasoning_effort(args)
    max_chunk_tokens, chunk_overlap = resolve_chunk_settings(args)
    max_output_tokens, continuations = resolve_generation_settings(args)

    try:
        transcript_files = collect_transcripts(target_path)
    except Exception as exc:
        print(f"Failed to locate transcripts: {exc}")
        return 1

    if not transcript_files:
        print("No SRT/TXT files found to clean.")
        return 1

    multiple_files = len(transcript_files) > 1 or target_path.is_dir()

    output_arg = Path(args.output) if args.output else None

    if multiple_files:
        if output_arg and output_arg.exists() and not output_arg.is_dir():
            print("When cleaning a directory or multiple files, the output path must be a directory.")
            return 1

        output_dir = output_arg if output_arg else target_path.with_name(f"{target_path.name}_cleaned")
        output_dir.mkdir(parents=True, exist_ok=True)

        max_workers = resolve_max_workers(args)
        worker_count = min(max_workers, len(transcript_files))
        success_count = 0
        failure_count = 0

        # Pre-filter and plan work items with explicit output paths
        work_items: List[Tuple[Path, Path]] = []  # (input_file, target_md)
        for f in transcript_files:
            rel = f.parent.relative_to(target_path) if target_path.is_dir() else Path()
            out_parent = output_dir / rel
            target_md = out_parent / f"{f.stem}.md"
            if target_md.exists():
                print(f"Skip existing: {target_md}")
                continue
            work_items.append((f, target_md))

        if not work_items:
            print("Nothing to do: all outputs already exist.")
            return 0

        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            future_to_file = {
                executor.submit(
                    clean_file,
                    f,
                    target_path,
                    output_dir,
                    api_key,
                    model,
                    base_url,
                    reasoning_effort,
                    args.temperature,
                    max_chunk_tokens,
                    chunk_overlap,
                    max_output_tokens,
                    continuations,
                    target_md,
                ): f
                for (f, target_md) in work_items
            }

            for future in as_completed(future_to_file):
                file_path = future_to_file[future]
                try:
                    success, result_path, message = future.result()
                except Exception as exc:
                    print(f"Unexpected error while cleaning {file_path}: {exc}")
                    failure_count += 1
                    continue

                if success:
                    if message == "SKIPPED":
                        print(f"Skip existing: {result_path}")
                    else:
                        print(f"Cleaned Markdown saved to: {result_path}")
                    success_count += 1
                else:
                    print(message)
                    failure_count += 1

        if success_count == 0:
            print("No files were cleaned successfully.")
            return 1

        print(
            f"Cleaned {success_count} file(s); {failure_count} failed; results stored under {output_dir}."
        )
        return 0

    # Single file case
    file_path = transcript_files[0]

    # Compute target path early and skip if exists
    if output_arg:
        if output_arg.is_dir():
            output_arg.mkdir(parents=True, exist_ok=True)
            desired_path = output_arg / f"{file_path.stem}.md"
        else:
            desired_path = output_arg
    else:
        desired_path = file_path.with_suffix(".md")

    if desired_path.exists():
        print(f"Skip existing: {desired_path}")
        return 0

    try:
        transcript = read_transcript(file_path)
    except Exception as exc:
        print(f"Failed to read transcript: {exc}")
        return 1

    if not transcript.strip():
        print("Transcript is empty after preprocessing; nothing to clean.")
        return 1

    chunks = chunk_transcript(transcript, max_chunk_tokens, chunk_overlap)
    if not chunks:
        print("Transcript yielded no content after chunking; nothing to clean.")
        return 1

    cleaned_fragments: List[str] = []
    total_chunks = len(chunks)

    for index, (chunk_text, context_text) in enumerate(chunks, 1):
        try:
            piece, finish_reason = call_chat_completion(
                api_key=api_key,
                model=model,
                base_url=base_url,
                prompt=CLEAN_PROMPT,
                transcript=chunk_text,
                temperature=args.temperature,
                reasoning_effort=reasoning_effort,
                max_output_tokens=max_output_tokens,
                previous_context=context_text,
                chunk_index=index,
                total_chunks=total_chunks,
            )
        except Exception as exc:
            print(f"AI cleaning failed (chunk {index}/{total_chunks}): {exc}")
            return 1

        cleaned = piece.strip()
        steps = 0
        while finish_reason == "length" and steps < continuations:
            steps += 1
            try:
                cont_piece, finish_reason = call_chat_completion(
                    api_key=api_key,
                    model=model,
                    base_url=base_url,
                    prompt="请从上句末尾继续输出，保持相同风格，直到完整处理当前片段。不要重复已输出内容。",
                    transcript="",
                    temperature=args.temperature,
                    reasoning_effort=reasoning_effort,
                    max_output_tokens=max_output_tokens,
                    previous_context=cleaned[-800:] if len(cleaned) > 800 else cleaned,
                    chunk_index=index,
                    total_chunks=total_chunks,
                )
            except Exception as exc:
                print(f"AI continuation failed (chunk {index}/{total_chunks}): {exc}")
                return 1
            cleaned += ("\n" if cleaned and not cleaned.endswith("\n") else "") + cont_piece.strip()

        cleaned_fragments.append(cleaned)

    cleaned_markdown = "\n\n".join(fragment for fragment in cleaned_fragments if fragment)

    if output_arg:
        if output_arg.is_dir():
            output_arg.mkdir(parents=True, exist_ok=True)
            final_path = output_arg / f"{file_path.stem}.md"
        else:
            final_path = output_arg
    else:
        final_path = file_path.with_suffix(".md")

    try:
        final_path.write_text(cleaned_markdown, encoding="utf-8")
    except Exception as exc:
        print(f"Failed to write output file: {exc}")
        return 1

    print(f"Cleaned Markdown saved to: {final_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
