"""Bind explicit evidence labels in visible prose to the same clickable citations."""

import re
import unicodedata

from .artifacts import require_text
from .model import ModelFailure
from .research import citations

ALIAS = re.compile(r"(?<![a-z_])([de])\s*([0-9]+)", re.IGNORECASE | re.ASCII)
EVENT_LABEL = re.compile(r"(?:模拟发言|事件|发言)\s*#\s*([0-9]+)")


def mentioned(text):
    normalized = unicodedata.normalize("NFKC", text)
    aliases = [m.group(1).upper() + m.group(2) for m in ALIAS.finditer(normalized)]
    aliases.extend("E" + m.group(1) for m in EVENT_LABEL.finditer(normalized))
    return list(dict.fromkeys(aliases))


def linked_statement(output, documents, events, maximum):
    text = require_text(output, "text", maximum)
    refs = output.get("refs")
    if (
        not isinstance(refs, list)
        or not 1 <= len(refs) <= 64
        or any(not isinstance(ref, str) for ref in refs)
    ):
        raise ModelFailure("invalid_reference", "回答缺少可核对的证据标识。")
    labels = dict.fromkeys([*refs, *mentioned(text)])
    resolved = []
    for label in labels:
        citation = citations([label], documents, events)[0]
        resolved.append({**citation, "alias": label})
    return text, resolved
