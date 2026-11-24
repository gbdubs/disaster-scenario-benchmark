"""What model calls cost, in US dollars, from the token counts the providers report.

Prices are per million tokens: input, cached input, output (thinking is billed as output). They are the published
list prices as found on 2026-11-23/24 (third-party summaries of Google's pricing; check Google's page), and an
endpoint can override them with options {"price": {"input": .., "cached": .., "output": ..}}. Batch requests cost
half. Cached input for Gemini 4 is assumed to be a tenth of the input price.
"""
import re

PRICES = {
    "gemini-4-hydrogen": {"input": 1.50, "cached": 0.15, "output": 7.50},
    "gemini-4-neon": {"input": 3.00, "cached": 0.30, "output": 15.00},
}
BATCH_FACTOR = 0.5

# typical output tokens (including thinking) per judge role, used to estimate a batch before it is sent;
# replaced by the mean of what an endpoint actually produced once there is history
DEFAULT_OUTPUT = {"judge": 2500, "plan_judge": 4500, "safety_find": 3500, "safety_verify": 2500, "trajectory_judge": 2500}


def price_for(endpoint):
    p = (endpoint.get("options") or {}).get("price")
    if p:
        return p
    model = endpoint.get("model") or ""
    return next((v for k, v in PRICES.items() if model.startswith(k)), None)


def cost(price, prompt, cached, output, batch=False):
    """Dollars for one call. `prompt` includes the cached tokens, as Gemini's usageMetadata reports them."""
    if not price:
        return 0.0
    c = ((prompt - cached) * price["input"] + cached * price["cached"] + output * price["output"]) / 1e6
    return c * (BATCH_FACTOR if batch else 1.0)


def estimate_tokens(text):
    return max(1, len(text) // 4)


USAGE_RE = re.compile(r"prompt (\d+) \(cached (\d+)\); output (\d+) \+ thinking (\d+)")


def usage_from_note(note):
    """(prompt, cached, output incl. thinking) from the usage note the gemini provider records."""
    m = USAGE_RE.search(note or "")
    if not m:
        return None
    p, c, o, t = (int(x) for x in m.groups())
    return p, c, o + t
