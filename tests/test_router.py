"""Phase 2 – Router basic sanity tests."""
import pytest


def test_private_prompt_detected():
    """Prompts containing sensitive keywords are marked private."""
    from loki.core.router import _is_private_prompt

    assert _is_private_prompt("give me my api key") is True
    assert _is_private_prompt("what is the weather") is False
    assert _is_private_prompt("--local run this") is True


def test_lane_picking():
    """Short prompts go to fast_reflex, long to heavy_agent, private to private_offline."""
    from loki.core.router import _pick_lane

    # short
    assert _pick_lane("hi").name == "fast_reflex"
    # long (substantial content >200 words)
    long_prompt = "What is the meaning of life the universe and everything? " * 30  # ~300 words
    assert _pick_lane(long_prompt).name == "heavy_agent"
    # private
    assert _pick_lane("my password is secret").name == "private_offline"


def test_lanes_defined():
    """At least the three expected lanes exist."""
    from loki.core.router import LANES

    names = {lane.name for lane in LANES}
    assert "fast_reflex" in names
    assert "heavy_agent" in names
    assert "private_offline" in names


def test_route_result_fields():
    """RouteResult can be constructed with expected fields."""
    from loki.core.router import LANES, RouteResult

    result = RouteResult(chosen_lane=LANES[0], model="qwen", response="hello")
    assert result.chosen_lane.name == "fast_reflex"
    assert result.model == "qwen"
    assert result.response == "hello"