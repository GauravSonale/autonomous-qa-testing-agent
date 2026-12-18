# Future Upgrade & Modular Extension Architecture

The platform is engineered with clean interfaces and a central plugin registry (`app/agents/registry.py`) so future capabilities can be added without modifying core orchestration:

1. **Multiple & Local LLM Providers**: Implement `BaseLLMProvider` in `app/agents/llm_provider.py` for Anthropic, Azure OpenAI, Ollama, or vLLM.
2. **Cross-Browser & Cloud/Mobile Automation**: Implement `BrowserDriverAdapter` in `app/automation/drivers.py` (a `SeleniumArchitectureAdapter` scaffold is already included) for Selenium Grid, BrowserStack, or Appium Android/iOS drivers.
3. **Locust Performance, Visual OCR, Jira, Slack, Voice QA, CI/CD, Multi-Tenant**: Pre-registered as extension points in `extension_registry` (`GET /api/v1/agents/extensions`) with event hooks (`register_hook`) for zero-invasive integration.
4. **API Versioning**: All routes are mounted under `/api/v1`, allowing `/api/v2` introduction alongside full backward compatibility.
