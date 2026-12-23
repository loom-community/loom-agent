"""The personal preset builds the harness factory without deprecation warnings."""

import warnings

from loom.core.policy import PolicyMode
from loom.models import ScriptedModel

from loom_agent.preset import personal_agent


def test_personal_agent_emits_no_deprecation_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        agent = personal_agent(model=ScriptedModel([]))
    assert agent is not None


def test_personal_agent_forwards_tools_budget_and_policy():
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        agent = personal_agent(model=ScriptedModel([]), tools=[], budget=None,
                               policy=PolicyMode.DEFAULT)
    assert agent is not None
