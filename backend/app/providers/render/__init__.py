from .base import RenderError, RenderProvider


def get_render_provider(settings) -> RenderProvider:
    if settings.render_provider == "local":
        from .local_blender import LocalBlenderProvider
        return LocalBlenderProvider(settings.blender_path)
    if settings.render_provider == "remote":
        from .remote_blender import RemoteBlenderProvider
        return RemoteBlenderProvider(settings.blender_agent_url, settings.blender_agent_token)
    raise ValueError(f"Unknown RENDER_PROVIDER '{settings.render_provider}' (expected 'local' or 'remote')")


__all__ = ["RenderError", "RenderProvider", "get_render_provider"]
