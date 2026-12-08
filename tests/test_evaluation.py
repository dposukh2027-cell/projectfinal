import pytest

from app.ai.evaluation import evaluate_cases, load_cases


def test_evaluation_dataset_has_at_least_twenty_cases_and_all_required_groups():
    cases = load_cases()

    assert len(cases) >= 20
    assert {case.group for case in cases} == {"normal", "edge", "negative", "adversarial"}


@pytest.mark.asyncio
async def test_offline_evaluation_passes_all_labeled_cases():
    report = await evaluate_cases()

    assert report["provider_mode"] == "offline_mock"
    assert report["cases_total"] >= 20
    assert report["cases_passed"] == report["cases_total"]
    assert report["assertions_passed"] == report["assertions_total"]
    assert report["provider_kind_counts"]["mock"] == report["cases_total"] - 4
    assert report["provider_kind_counts"]["not_called"] == 4


@pytest.mark.asyncio
async def test_configured_provider_requires_explicit_network_opt_in():
    with pytest.raises(ValueError, match="--allow-network"):
        await evaluate_cases(provider_mode="configured")
