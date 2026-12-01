"""Search-agnostic, deterministic result ranking. No network operations."""

__version__ = "1.1.0"


def rank_request(request, config=None):
    from .pipeline import rank_request as run
    return run(request, config)
