# feature: F04
"""Read rich state without depending on how adjacent runs are packed."""


def rich_positions(state):
    """Expand public Delta.toJSON children to typed, formatted positions.

    No product errors are intercepted. Text uses UTF-16 code units; array
    inserts remain embeds, even when an embedded value is itself a string.
    """
    assert isinstance(state, dict), state
    positions = []
    for op in state.get("children", []):
        assert op["type"] == "insert", op
        formatting = op.get("format", {})
        assert isinstance(formatting, dict), op
        content = op["insert"]
        if isinstance(content, str):
            encoded = content.encode("utf-16-le", errors="surrogatepass")
            positions.extend(("text", int.from_bytes(encoded[i:i + 2], "little"), formatting)
                             for i in range(0, len(encoded), 2))
        else:
            assert isinstance(content, list), op
            for value in content:
                if isinstance(value, dict) and value.get("type") == "delta":
                    positions.append(("node", rich_positions(value), formatting))
                else:
                    positions.append(("embed", value, formatting))
    return positions


def text_positions(text, formatting=None):
    """Build independent expected positions for the supplied literal text."""
    encoded = text.encode("utf-16-le")
    return [("text", int.from_bytes(encoded[i:i + 2], "little"),
             {} if formatting is None else formatting)
            for i in range(0, len(encoded), 2)]
