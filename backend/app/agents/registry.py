"""Pluggable extension registry for future QA capabilities (mobile, Locust, Jira, Slack, custom agents)."""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict


@dataclass
class PluginExtension:
    key: str
    name: str
    category: str
    version: str
    enabled: bool = False
    description: str = ""
    config_schema: dict[str, Any] = field(default_factory=dict)


class ExtensionRegistry:
    """Central plugin registry enabling modular upgrades without modifying core orchestration."""

    def __init__(self) -> None:
        self._plugins: Dict[str, PluginExtension] = {}
        self._hooks: Dict[str, list[Callable[..., Any]]] = {}
        self._register_builtin_extension_points()

    def _register_builtin_extension_points(self) -> None:
        builtins = [
            PluginExtension(
                key="locust_performance",
                name="Locust Performance & Load Runner",
                category="performance",
                version="1.0.0-ext",
                description="Distributed load and stress testing extension point via Locust.",
            ),
            PluginExtension(
                key="mobile_appium",
                name="Android & iOS Appium Driver",
                category="mobile",
                version="1.0.0-ext",
                description="Mobile UI automation adapter for Android UIAutomator2 and iOS XCUITest.",
            ),
            PluginExtension(
                key="visual_ocr_ai",
                name="Visual AI & OCR Inspector",
                category="visual_ai",
                version="1.0.0-ext",
                description="OCR-based assertion and semantic screenshot layout analyzer.",
            ),
            PluginExtension(
                key="jira_sync",
                name="Jira Issue Tracker Bridge",
                category="integrations",
                version="1.0.0-ext",
                description="Sync detected bugs and severity metadata directly to Jira projects.",
            ),
            PluginExtension(
                key="slack_notifier",
                name="Slack Alerting Webhook",
                category="notifications",
                version="1.0.0-ext",
                description="Stream regression alerts and execution summaries to Slack channels.",
            ),
            PluginExtension(
                key="github_gitlab_ci",
                name="GitHub / GitLab PR Gate",
                category="cicd",
                version="1.0.0-ext",
                description="Trigger automated QA runs on pull requests and report commit statuses.",
            ),
            PluginExtension(
                key="voice_qa_controller",
                name="Voice-Controlled QA Commands",
                category="ai_interface",
                version="1.0.0-ext",
                description="Speech-to-intent adapter for natural language test triggers.",
            ),
            PluginExtension(
                key="multi_tenant_enterprise",
                name="Enterprise Multi-Tenant Isolation",
                category="enterprise",
                version="1.0.0-ext",
                description="Organization-scoped RBAC, SSO, and tenant data partitioning hooks.",
            ),
        ]
        for plugin in builtins:
            self._plugins[plugin.key] = plugin

    def register(self, plugin: PluginExtension) -> None:
        self._plugins[plugin.key] = plugin

    def list_extensions(self) -> list[dict[str, Any]]:
        return [
            {
                "key": p.key,
                "name": p.name,
                "category": p.category,
                "version": p.version,
                "enabled": p.enabled,
                "description": p.description,
            }
            for p in self._plugins.values()
        ]

    def register_hook(self, event_name: str, callback: Callable[..., Any]) -> None:
        self._hooks.setdefault(event_name, []).append(callback)


extension_registry = ExtensionRegistry()
