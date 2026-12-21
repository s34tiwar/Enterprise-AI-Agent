"""Generate and validate a typed claim answer using the local Ollama model."""

from experiments.context_token_demo import SYSTEM_PROMPT, build_prompts

from app.models.llm import ClaimAnswer
from app.services.llm import OllamaLLMService


def main() -> None:
    prompts = dict(build_prompts())
    service = OllamaLLMService()
    result = service.generate_structured(
        system_prompt=(
            f"{SYSTEM_PROMPT} Cite only evidence IDs explicitly present in the evidence. "
            "Do not invent dates, deadlines, completed actions, or policy requirements."
        ),
        user_prompt=prompts["question + CRM + procedure"],
        response_model=ClaimAnswer,
    )

    print(result.data.model_dump_json(indent=2))
    print(f"\nValidated as: {type(result.data).__name__}")
    print(result.metrics.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
