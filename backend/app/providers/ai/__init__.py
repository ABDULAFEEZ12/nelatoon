from .base import AIProvider, AIProviderError


def get_ai_provider(name: str, **kwargs) -> AIProvider:
    if name == "mock":
        from .mock_provider import MockAIProvider
        return MockAIProvider()
    if name == "anthropic":
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider(**kwargs)
    raise ValueError(f"Unknown AI_PROVIDER '{name}' (expected 'mock' or 'anthropic')")


__all__ = ["AIProvider", "AIProviderError", "get_ai_provider"]
