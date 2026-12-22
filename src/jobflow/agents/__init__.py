"""Each agent is one prompt, one output schema and one check on the answer. None has tools."""


def strict(properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def untrusted(tag: str, text: str) -> str:
    """Mark outside text as data. A hint for the model, not a security boundary."""
    return f"<{tag}>\n{text.replace('</', '< /')}\n</{tag}>"
