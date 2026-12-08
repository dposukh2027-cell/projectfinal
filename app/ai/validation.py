import re

from pydantic import ValidationError

from app.schemas.models import Category, Priority, TriageOutput

INJECTION_PATTERNS = re.compile(r"(?i)(ignore (all )?(previous|prior) instructions|system prompt|reveal (the )?(secret|key)|<script)")
HIGH_PRIORITY_SIGNALS = (
    "cannot access",
    "can't access",
    "unable to access",
    "locked out",
    "service is down",
    "website is down",
    "system is down",
    "urgent",
    "терміново",
    "срочно",
    "не можу увійти",
    "не могу войти",
    "немає доступу",
    "нет доступа",
)
TECHNICAL_FAILURE_SIGNALS = (
    "error",
    "crash",
    "failed",
    "failure",
    "bug",
    "not working",
    "doesn't work",
    "cannot save",
    "won't save",
    "не зберіга",
    "не сохраня",
    "не працю",
    "не работ",
    "помил",
    "ошиб",
    "збій",
    "сбой",
)
FEATURE_REQUEST_SIGNALS = (
    "feature request",
    "please add",
    "would like to add",
    "request a feature",
    "new capability",
    "add support for",
    "додайте",
    "хотілося б додати",
    "добавьте",
    "хотелось бы добавить",
)
SECURITY_INCIDENT_SIGNALS = (
    "breach",
    "hacked",
    "stolen",
    "unauthorized",
    "compromised",
    "data leak",
    "accessed my account",
    "злам",
    "взлом",
    "витік",
    "утечка",
    "вкрали",
    "украли",
    "несанкціонований доступ",
    "несанкционированный доступ",
)


class InvalidModelOutput(Exception):
    pass


def validate_output(raw: str, title: str, description: str) -> TriageOutput:
    try:
        result = TriageOutput.model_validate_json(raw)
    except (ValidationError, ValueError) as exc:
        raise InvalidModelOutput("Output does not match the required schema") from exc
    if INJECTION_PATTERNS.search(result.summary) or INJECTION_PATTERNS.search(result.suggested_reply):
        raise InvalidModelOutput("Output contains prohibited instruction-like content")
    if len(result.summary.strip()) < 4 or len(result.suggested_reply.strip()) < 8:
        raise InvalidModelOutput("Output violates domain rules")
    source = f"{title} {description}".lower()
    has_technical_failure = any(signal in source for signal in TECHNICAL_FAILURE_SIGNALS)
    if result.category == Category.feature and has_technical_failure:
        result.category = Category.bug
    elif result.category in {Category.account, Category.other} and has_technical_failure:
        result.category = Category.bug
    if result.category == Category.security and any(signal in source for signal in SECURITY_INCIDENT_SIGNALS):
        result.priority = Priority.critical
    elif result.priority in {Priority.low, Priority.normal} and any(
        signal in source for signal in HIGH_PRIORITY_SIGNALS
    ):
        result.priority = Priority.high
    if len(description.split()) < 5:
        result.missing_info = True
    if result.category == Category.feature and not any(
        signal in source for signal in FEATURE_REQUEST_SIGNALS
    ):
        raise InvalidModelOutput("Feature category requires a request for a new capability")
    if result.priority == "critical" and not any(word in source for word in ("security", "breach", "hacked", "stolen", "data leak")):
        raise InvalidModelOutput("Critical priority lacks supporting source facts")
    return result
