import hashlib
import json
import re
from urllib.parse import urlsplit
from uuid import uuid4

from django.db import transaction

from console.exception.main import ServiceHandleException
from console.models.main import ConsoleSysConfig
from console.services.agent_llm_config_service import agent_llm_config_service as legacy


PROVIDER_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
CONNECTION_ID = re.compile(r"[a-f0-9]{32}\Z")
PROTOCOLS = {"openai-completions", "openai-responses", "anthropic-messages"}
PROFILE_FIELDS = {
    "api", "baseURL", "models", "modelOverrides", "defaultContextWindow", "defaultMaxTokens",
    "maxTokens", "defaultInput", "reasoning", "thinking", "reasoningEffort", "thinkingBudgets",
    "compat", "transport", "cacheRetention",
}
DEFAULT_STATE = '{"catalog_revision":0,"default_revision":0,"default_selection":null,"providers":{}}'


def invalid(message):
    return ServiceHandleException("invalid_model_config", message, status_code=400)


def conflict():
    return ServiceHandleException("model_config_conflict", "模型配置已更新，请刷新后重试", status_code=409)


def check_revision(expected, actual):
    if type(expected) is not int or expected != actual:
        raise conflict()


class AgentModelConfigService:
    def __init__(self, enterprise_id, validate_connection=None):
        self.enterprise_id = enterprise_id
        self.validate_connection = validate_connection

    def _key(self, *parts):
        raw = "\0".join(("AGENT_DSH_MODELS", self.enterprise_id, *map(str, parts)))
        return hashlib.sha256(raw.encode()).hexdigest()[:32]

    @transaction.atomic
    def migrate_legacy(self):
        if self._state()["catalog_revision"]:
            return
        old = legacy.get_runtime_config()
        if not old["OPENAI_API_KEY"]:
            return
        row = self._state(write=True)
        state = json.loads(row.value)
        if state["catalog_revision"]:
            return
        provider_id = self._key("legacy")
        base_url = old["OPENAI_BASE_URL"] or "https://api.openai.com/v1"
        provider = old["LLM_PROVIDER"]
        display_name = {"deepseek": "DeepSeek", "qwen": "Qwen", "kimi": "Kimi", "glm": "GLM",
                        "mimo": "MiMo", "doubao": "Doubao"}.get(provider, "OpenAI Compatible")
        model = {"id": old["OPENAI_MODEL"]}
        # Preserve the exact wire behaviour of the old adapter for this imported revision.
        thinking = old["LLM_THINKING_ENABLED"] == "true"
        effort = old["LLM_REASONING_EFFORT"] or None
        selection = {"connection_id": provider_id, "model_id": model["id"]}
        effective_effort = "off" if not thinking else {"medium": "high"}.get(effort, effort)
        if effective_effort:
            selection["reasoning_effort"] = effective_effort
        profile = {"api": "openai-completions", "baseURL": base_url, "models": [model]}
        connection = {"id": provider_id, "provider": "custom", "display_name": display_name, "revision": 1,
                      "profile": profile, "api_key": legacy._encrypt_api_key(old["OPENAI_API_KEY"]),
                      "legacy_model": {"provider": provider, "thinking": thinking, "effort": effort}}
        ConsoleSysConfig.objects.create(key=self._key(provider_id, 1), type="json",
                                        value=json.dumps(connection), enterprise_id=self.enterprise_id)
        state["providers"][provider_id] = 1
        state.update(default_selection=selection, default_revision=1)
        self._write_state(row, state)

    def _state(self, write=False):
        key = self._key("state")
        if not write:
            row = ConsoleSysConfig.objects.filter(key=key).first()
            return json.loads(row.value if row else DEFAULT_STATE)
        ConsoleSysConfig.objects.get_or_create(
            key=key, defaults={"type": "json", "value": DEFAULT_STATE, "enterprise_id": self.enterprise_id})
        return ConsoleSysConfig.objects.select_for_update().get(key=key)

    def _provider(self, provider_id, revision):
        row = ConsoleSysConfig.objects.filter(key=self._key(provider_id, revision)).first()
        if row is None:
            raise ServiceHandleException("model_provider_missing", "模型提供商版本已找不到", status_code=404)
        return json.loads(row.value)

    def _write_state(self, row, state):
        state["catalog_revision"] += 1
        row.value = json.dumps(state, ensure_ascii=False)
        row.save(update_fields=["value"])

    def _display(self, provider):
        return {**{key: value for key, value in provider.items() if key != "api_key"},
                "has_api_key": bool(legacy._decrypt_api_key(provider.get("api_key", "")))}

    def list_providers(self):
        self.migrate_legacy()
        state = self._state()
        return [self._display(self._provider(key, rev)) for key, rev in state["providers"].items()]

    def defaults(self):
        self.migrate_legacy()
        state = self._state()
        return {"selection": state["default_selection"], "revision": state["default_revision"]}

    def runtime(self, provider_id=None, revision=None):
        self.migrate_legacy()
        state = self._state()
        if provider_id is not None:
            provider = self._provider(provider_id, revision)
            revoked = revision <= state.get("revoked_through", {}).get(provider_id, 0)
            key = "" if revoked else legacy._decrypt_api_key(provider["api_key"])
            if provider.get("legacy_model") and not legacy.get_runtime_config()["OPENAI_API_KEY"]:
                key = ""
            return {**provider, "api_key": key}
        providers = [self.runtime(key, rev) for key, rev in state["providers"].items()]
        selection = state["default_selection"]
        if selection and not any(item["id"] == selection["connection_id"] and item["api_key"] for item in providers):
            selection = None
        return {
            "catalog_revision": state["catalog_revision"],
            "default_selection": selection,
            "providers": providers,
        }

    @transaction.atomic
    def save_provider(self, data, provider_id=None):
        if not isinstance(data, dict):
            raise invalid("提供商配置必须为对象")
        row = self._state(write=True)
        state = json.loads(row.value)
        providers = state["providers"]
        if provider_id is not None and provider_id not in providers:
            raise ServiceHandleException("model_provider_missing", "模型提供商不存在", status_code=404)
        revision = providers.get(provider_id, 0)
        previous = self._provider(provider_id, revision) if revision else {}
        if provider_id:
            check_revision(data.get("expected_revision"), revision)
        provider = data.get("provider", previous.get("provider"))
        if not isinstance(provider, str) or not PROVIDER_ID.fullmatch(provider):
            raise invalid("提供商 ID 格式无效")
        if previous and provider != previous["provider"]:
            raise invalid("已保存的提供商 ID 不可修改")
        display_name = data.get("display_name", previous.get("display_name", ""))
        if not isinstance(display_name, str) or len(display_name) > 128:
            raise invalid("提供商名称格式无效")
        profile = data.get("profile", previous.get("profile", {}))
        self._validate_profile(provider, profile)
        stored_key = previous.get("api_key", "")
        if "api_key" in data:
            key = data["api_key"]
            if key is not None and (not isinstance(key, str) or not key.strip() or len(key) > 8192 or
                                    any(ord(char) < 32 or ord(char) >= 127 for char in key)):
                raise invalid("API Key 格式无效")
            stored_key = legacy._encrypt_api_key(key.strip()) if key is not None else ""
        selection = state["default_selection"]
        if selection and selection["connection_id"] == provider_id and not stored_key:
            raise conflict()
        if len(providers) >= 100 and not previous:
            raise invalid("模型提供商数量已达上限")
        provider_id = provider_id or uuid4().hex
        connection = {
            "id": provider_id,
            "revision": revision + 1,
            "provider": provider,
            "display_name": display_name.strip(),
            "profile": profile,
            "api_key": stored_key,
        }
        if previous.get("legacy_model") and profile == previous.get("profile"):
            connection["legacy_model"] = previous["legacy_model"]
        active_selection = selection if selection and selection["connection_id"] == provider_id else None
        self._check_connection(connection, active_selection)
        if "api_key" in data and data["api_key"] is None:
            state.setdefault("revoked_through", {})[provider_id] = revision
        ConsoleSysConfig.objects.create(
            key=self._key(provider_id, revision + 1), type="json",
            value=json.dumps(connection, ensure_ascii=False), enterprise_id=self.enterprise_id)
        providers[provider_id] = revision + 1
        self._write_state(row, state)
        return self._display(connection)

    @staticmethod
    def _validate_profile(provider, profile):
        if not isinstance(profile, dict) or profile.keys() - PROFILE_FIELDS:
            raise invalid("存在不支持的模型配置字段")
        if len(json.dumps(profile, ensure_ascii=False).encode()) > 32768:
            raise invalid("模型配置过长")
        base_url = profile.get("baseURL")
        if base_url is not None or provider == "custom":
            try:
                if not isinstance(base_url, str) or len(base_url) > 2048:
                    raise ValueError
                url = urlsplit(base_url)
                if (url.scheme not in ("http", "https") or not url.hostname
                        or url.username is not None or url.query or url.fragment):
                    raise ValueError
            except ValueError:
                raise invalid("模型地址需为不含账号、查询参数和片段的 HTTP(S) URL")
        api = profile.get("api")
        if (api is not None or provider == "custom") and (not isinstance(api, str) or api not in PROTOCOLS):
            raise invalid("模型协议无效")
        if provider == "deepseek-official" and api is not None:
            raise invalid("DeepSeek 官方使用原生 Messages 协议")
        models = profile.get("models")
        if models is not None or provider == "custom":
            if not isinstance(models, list) or not models or len(models) > 150:
                raise invalid("请提供至少一个模型，最多 150 个")
            ids = set()
            for model in models:
                model_id = model.get("id") if isinstance(model, dict) else None
                if not isinstance(model_id, str) or not model_id.strip() or len(model_id) > 200 or model_id in ids:
                    raise invalid("模型请求 ID 为空、过长或重复")
                ids.add(model_id)

    def _check_connection(self, provider, selection=None):
        if selection:
            models = provider["profile"].get("models")
            if models:
                model = next((item for item in models if item["id"] == selection["model_id"]), None)
                if model is None:
                    raise invalid("默认模型不在提供商模型列表中")
                efforts = model.get("reasoningEfforts")
                effort = selection.get("reasoning_effort")
                if effort and (efforts is False or isinstance(efforts, dict) and effort not in efforts):
                    raise invalid("默认推理等级不受该模型支持")
        if self.validate_connection:
            self.validate_connection(provider, selection)

    @transaction.atomic
    def delete_provider(self, provider_id, expected_revision):
        row = self._state(write=True)
        state = json.loads(row.value)
        revision = state["providers"].get(provider_id)
        if revision is None:
            raise ServiceHandleException("model_provider_missing", "模型提供商不存在", status_code=404)
        check_revision(expected_revision, revision)
        if (state["default_selection"] or {}).get("connection_id") == provider_id:
            raise conflict()
        state.setdefault("revoked_through", {})[provider_id] = revision
        del state["providers"][provider_id]
        self._write_state(row, state)

    @transaction.atomic
    def set_default(self, selection, expected_revision):
        row = self._state(write=True)
        state = json.loads(row.value)
        check_revision(expected_revision, state["default_revision"])
        if selection is not None:
            if not isinstance(selection, dict) or selection.keys() - {"connection_id", "model_id", "reasoning_effort"}:
                raise invalid("默认模型格式无效")
            connection_id, model_id = selection.get("connection_id"), selection.get("model_id")
            effort = selection.get("reasoning_effort")
            if not isinstance(connection_id, str) or not isinstance(model_id, str) or not model_id or len(model_id) > 200:
                raise invalid("默认模型格式无效")
            if effort is not None and (not isinstance(effort, str) or not effort or len(effort) > 32):
                raise invalid("推理等级格式无效")
            revision = state["providers"].get(connection_id)
            if revision is None:
                raise invalid("默认模型提供商不存在")
            connection = self._provider(connection_id, revision)
            if not connection["api_key"]:
                raise invalid("请先为默认模型提供商配置 API Key")
            self._check_connection(connection, selection)
        state["default_selection"] = selection
        state["default_revision"] += 1
        self._write_state(row, state)
        return {"revision": state["default_revision"], "selection": selection}
