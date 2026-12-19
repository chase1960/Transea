"""Register an OpenAI-compatible provider without changing TinyTroupe source."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def configure(output_dir: Path):
    from engineering.credentials import load_local_config
    load_local_config()
    # OPENAI_* takes precedence, so the same runner can use a native endpoint.
    use_silicon_key = not os.getenv("OPENAI_API_KEY") and bool(os.getenv("SILICONFLOW_API_KEY"))
    if use_silicon_key:
        os.environ["OPENAI_API_KEY"] = os.environ["SILICONFLOW_API_KEY"]
        os.environ["OPENAI_BASE_URL"] = "https://api.siliconflow.cn/v1"
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Set OPENAI_API_KEY or SILICONFLOW_API_KEY in your environment; do not put keys in files.")
    sys.path.insert(0, str(ROOT / "vendor" / "TinyTroupe"))
    from openai import OpenAI
    from pydantic import BaseModel
    from tinytroupe import config_manager
    from tinytroupe.clients import OpenAIClient, register_client

    silicon = "siliconflow" in os.getenv("OPENAI_BASE_URL", "")
    ark = "ark.cn-beijing.volces.com" in os.getenv("OPENAI_BASE_URL", "")
    json_mode = silicon or os.getenv("SIM_JSON_MODE", "0") == "1"
    model = os.getenv("SIM_MODEL", "deepseek-ai/DeepSeek-V3" if silicon else "gpt-4.1-mini")
    config_manager.update_multiple({
        "model": model,
        "enable_memory_consolidation": False,
        "enable_continuous_contextual_semantic_memory_retrieval": False,
        "loglevel_console": "ERROR",
        "loglevel_file": "NONE",
        "cache_api_calls": True,
        "cache_file_name": str(output_dir / "api_cache.json"),
        "action_generator_enable_action_sampling": True,
        "action_generator_sampling_seed": 42,
    })

    class CompatibleClient(OpenAIClient):
        def _count_tokens(self, messages, model):
            if json_mode:
                # Prompt estimates only. Actual usage in reports comes from the API.
                return super()._count_tokens(messages, "gpt-4-0613")
            return super()._count_tokens(messages, model)

        def _raw_model_call(self, model, chat_api_params):
            if not json_mode:
                return super()._raw_model_call(model, chat_api_params)
            params = chat_api_params.copy()
            params["messages"] = [dict(message) for message in params["messages"]]
            params["max_tokens"] = params.pop("max_completion_tokens", 6144)
            params.pop("reasoning_effort", None)
            if ark and model.startswith("doubao-seed"):
                params["extra_body"] = {"thinking": {"type": "disabled"}}
            schema = params.pop("response_format", None)
            if isinstance(schema, type) and issubclass(schema, BaseModel):
                # SiliconFlow supports JSON mode. Pydantic validation still runs
                # in TinyTroupe, including distribution/action structure checks.
                params["messages"].append({
                    "role": "user",
                    "content": "Return only JSON matching this schema exactly. No markdown.\n" + json.dumps(schema.model_json_schema()),
                })
                params["response_format"] = {"type": "json_object"}
            elif schema is not None:
                params["response_format"] = schema
            return self.client.chat.completions.create(**params)

        def _setup_from_config(self, timeout=None):
            self.client = OpenAI(
                api_key=os.environ["OPENAI_API_KEY"],
                base_url=os.getenv("OPENAI_BASE_URL"),
                max_retries=0,
                timeout=float(timeout or config_manager.get("timeout")),
            )

    client = CompatibleClient()
    register_client("openai", client)
    return client, {"model": model, "provider": "Volcengine Ark" if ark else "SiliconFlow" if silicon else "OpenAI-compatible", "base_url": os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"), "sampling_seed": 42, "quality_checks": False, "memory_consolidation": False, "thinking": "disabled" if ark and model.startswith("doubao-seed") else "provider_default", "adapter": "JSON mode + explicit schema + TinyTroupe structural validation" if json_mode else "native structured output"}
