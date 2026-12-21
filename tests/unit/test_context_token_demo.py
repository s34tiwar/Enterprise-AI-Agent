from experiments.context_token_demo import QUESTION, build_prompts


def test_build_prompts_adds_relevant_evidence_in_stages() -> None:
    prompts = dict(build_prompts())

    assert prompts["question only"] == QUESTION
    assert "CLM-1001" in prompts["question + CRM"]
    assert "Attending physician statement" in prompts["question + CRM"]
    assert "DOC-1001" in prompts["question + CRM + procedure"]
    assert "ten business days" in prompts["question + CRM + procedure"]
