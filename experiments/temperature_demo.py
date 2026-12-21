import math
import random

TOKENS = ["approved", "delayed", "denied"]
LOGITS = [3.0, 2.0, 1.0]


def probabilities_with_temperature(
    logits: list[float],
    temperature: float,
) -> list[float]:
    scaled_logits = [logit / temperature for logit in logits]
    exponentials = [math.exp(logit) for logit in scaled_logits]
    total = sum(exponentials)
    return [value / total for value in exponentials]


random.seed(7)

for temperature in [0.2, 1.0, 2.0]:
    probabilities = probabilities_with_temperature(LOGITS, temperature)

    samples = random.choices(
        TOKENS,
        weights=probabilities,
        k=20,
    )

    print(f"\nTemperature: {temperature}")

    for token, probability in zip(TOKENS, probabilities, strict=True):
        print(f"{token:10} {probability:.3f}")

    print("Samples:", samples)