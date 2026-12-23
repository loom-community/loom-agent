"""Personal agent preset, built only on LOOM's public API."""

from loom.harness import simple_agent


def personal_agent(*, model, tools=(), budget=None, policy=None):
    kwargs = {"model": model, "tools": tools, "budget": budget}
    if policy is not None:
        kwargs["policy"] = policy
    return simple_agent(**kwargs)
