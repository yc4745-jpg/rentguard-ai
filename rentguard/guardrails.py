"""Fail-closed publication gate. Temporary JSON boundary pending shared schemas."""
from decimal import Decimal, InvalidOperation

def validate_findings(findings, evidence, costs, housing, *, claim_sources=None, tool_calls=0, max_tools=4):
    """Return accepted findings and audit errors; never trust model-supplied totals."""
    accepted, errors = [], []
    # claim_sources is provided by trusted extraction/calculation/snapshot adapters,
    # not by the model or retrieved document text.
    allowed = {str(e["id"]) for e in evidence if isinstance(e, dict) and e.get("id")}
    claim_sources = claim_sources or {}
    if not isinstance(tool_calls, int) or not 0 <= tool_calls <= max_tools:
        return [], ["Tool budget exceeded"]
    for f in findings:
        if not isinstance(f, dict):
            errors.append("Malformed finding"); continue
        ids = f.get("evidence_ids")
        if not isinstance(ids, list) or not ids or any(not isinstance(i,str) or i not in allowed for i in ids):
            errors.append("Invalid citation"); continue
        kind, key, value = f.get("kind"), f.get("key"), f.get("value")
        if kind not in {"cost","housing","question"}:
            errors.append("Unsupported finding type"); continue
        if kind == "question":
            # Questions are rendered by the caller as questions, never factual claims.
            if not isinstance(key,str) or not key.strip() or value is not None:
                errors.append("Invalid question"); continue
            accepted.append({"kind":kind,"key":key,"value":None,"evidence_ids":ids}); continue
        source = costs if kind == "cost" else housing
        if not isinstance(key,str) or key not in source or source[key] is None or value is None:
            errors.append("Missing authoritative value"); continue
        if kind == "housing" and (not housing.get("building_id") or f.get("building_id") != housing.get("building_id")):
            errors.append("Building identity mismatch"); continue
        try:
            if isinstance(value,bool) or isinstance(source[key],bool):
                raise ValueError("boolean is not numeric")
            a,b = Decimal(str(value)), Decimal(str(source[key]))
            equal = a.is_finite() and b.is_finite() and a == b
        except (InvalidOperation, ValueError, TypeError):
            equal = False
        if not equal:
            errors.append("Authoritative value mismatch"); continue
        supported = set(claim_sources.get((kind, key), ()))
        if not supported or not set(ids).issubset(supported):
            errors.append("Citation does not support authoritative claim"); continue
        # Drop all free-form model prose and use authoritative values.
        accepted.append({"kind":kind,"key":key,"value":source[key],"evidence_ids":ids})
    return accepted, errors
