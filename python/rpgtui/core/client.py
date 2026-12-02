"""Build the model client for either BYOK Anthropic or AWS Bedrock.

Caller: engine.py. Both backends share the same messages.create / stream API,
so the engine is backend-agnostic once it has a client.
"""
from __future__ import annotations
from .config import Config


def is_bedrock_claude(cfg: Config) -> bool:
    """Claude-on-Bedrock uses the Anthropic SDK (Messages API). Any other Bedrock
    model (Qwen, etc.) must go through the boto3 Converse API instead."""
    return cfg.provider == "bedrock" and "anthropic" in (cfg.model or "").lower()


def make_client(cfg: Config):
    if cfg.provider == "bedrock":
        if is_bedrock_claude(cfg):
            from anthropic import AnthropicBedrock
            return AnthropicBedrock(
                max_retries=0,   # phase6-robustness.md: engine._opened retries (never a read timeout), as rust
                aws_region=cfg.aws_region,
                aws_access_key=cfg.aws_access_key_id,
                aws_secret_key=cfg.aws_secret_access_key,
            )
        # Non-Claude Bedrock (Qwen, …): native Converse API via boto3.
        import boto3
        from botocore.config import Config as BotoConfig
        return boto3.client(
            "bedrock-runtime",
            region_name=cfg.aws_region or "us-east-1",
            aws_access_key_id=cfg.aws_access_key_id,
            aws_secret_access_key=cfg.aws_secret_access_key,
            # botocore's default read_timeout is 60 s per socket read: a long prompt on a slow model (BOOKKEEP, a
            # big scene) can sit silent longer before its first byte. 600 s per read = the Ollama path / Rust twin.
            config=BotoConfig(connect_timeout=15, read_timeout=600, retries={"total_max_attempts": 1}),   # _opened retries
        )
    if cfg.provider == "openai":
        from openai import OpenAI
        return OpenAI(api_key=cfg.openai_api_key or "none", base_url=cfg.base_url or None, max_retries=0)   # _opened
    from anthropic import Anthropic
    return Anthropic(api_key=cfg.anthropic_api_key, max_retries=0)   # phase6-robustness.md: engine._opened retries
