from __future__ import annotations

import re

from aistack.ai_runtime.engine import AIEngine
from aistack.contracts.ai_matter import AIMatter
from aistack.contracts.ai_runtime_answer import AIRuntimeAnswer

# Three operations, each a separate prompt over the same finding. Every
# prompt states the finding as established fact: the model reasons about the
# deterministic qualification (`aistack.runtime`, `OPS-0004`), it never
# judges whether it is true.
#
# The answer must come back in `target_language`. Small models often ignore
# a language instruction, so for a non-English target an optional second,
# fast `translator` engine translates the answer. The finding's own
# `interpretation`/`remediation` text is not translated. The language
# directive sits at the end of each template, which small models follow
# more reliably than a leading instruction.

_MODEL_NOT_CONFIGURED = (
    "no model is configured (aistack.ai_runtime.definitions."
    "ai_runtime.yml has no model:); run `ollama list` on the host "
    "this points at and set it before asking the AI Runtime anything"
)

# One entry per declared UI language. An undeclared language is refused,
# never guessed; adding a language means adding it here and to
# `_LANGUAGE_NAME`.
_LANGUAGE_DIRECTIVE: dict[str, str] = {
    "fr": (
        "\nRéponds uniquement en français, même si tout ce qui "
        "précède est en anglais. Tutoie le lecteur (« tu », « ton », "
        "« exécute », jamais « vous » ni « exécutez »).\n"
    ),
    # No directive: models already answer in English, and the translation
    # pass is skipped for English too.
    "en": "",
}

# The same instruction, said first to an engine that takes a system message: a small model follows
# a rule given at the start and repeated at the end better than one given only at the end.
_SYSTEM_DIRECTIVE: dict[str, str] = {
    "fr": (
        "Tu réponds toujours en français et tu tutoies le lecteur : « tu », « ton », « exécute », "
        "« vérifie », jamais « vous » ni « exécutez »."
    ),
    "en": "",
}


def system_directive(target_language: str) -> str:
    """What to say first to the engine in this language; empty when there is nothing to add."""

    return _SYSTEM_DIRECTIVE.get(target_language, "")


# Language names for the translation prompt (non-English targets only).
_LANGUAGE_NAME: dict[str, str] = {
    "fr": "French",
    "en": "English",
}


def reason(
    finding: AIMatter,
    engine: AIEngine,
    model: str | None,
    *,
    target_language: str = "fr",
    translator: AIEngine | None = None,
    context: str = "",
) -> AIRuntimeAnswer:
    """
    Ask the engine to reason about one `RuntimeFinding`: what it means,
    read alongside what it cites.

    With `model` `None` (not configured), nothing is sent and the answer is
    marked unreachable. `target_language` is the language the answer must
    come back in; `translator`, if given, translates a non-English answer.
    `context` adds the facts collected on the host to the prompt.
    """

    return _ask(
        "reason", finding, engine, model, _REASON_PROMPT,
        target_language, translator, context,
    )


def explain(
    finding: AIMatter,
    engine: AIEngine,
    model: str | None,
    *,
    target_language: str = "fr",
    translator: AIEngine | None = None,
    context: str = "",
) -> AIRuntimeAnswer:
    """
    Ask the engine to explain one `RuntimeFinding` in plain language for the
    user. Parameters as in `reason`.
    """

    return _ask(
        "explain", finding, engine, model, _EXPLAIN_PROMPT,
        target_language, translator, context,
    )


def recommend(
    finding: AIMatter,
    engine: AIEngine,
    model: str | None,
    *,
    target_language: str = "fr",
    translator: AIEngine | None = None,
    context: str = "",
) -> AIRuntimeAnswer:
    """
    Ask the engine to suggest a next step for one `RuntimeFinding`. The
    prompt states that the answer is a suggestion, never an instruction to
    carry out. Parameters as in `reason`.
    """

    return _ask(
        "recommend", finding, engine, model, _RECOMMEND_PROMPT,
        target_language, translator, context,
    )


def choose(
    finding: AIMatter,
    engine: AIEngine,
    model: str | None,
    *,
    target_language: str = "fr",
    translator: AIEngine | None = None,
    context: str = "",
) -> AIRuntimeAnswer:
    """
    Ask the engine which controls of a closed catalogue are worth running (`boot_checks`, ADR-0032 B5b).
    The matter's `interpretation` holds the circumstances, the base results and the catalogue; the answer
    is one JSON object that the caller validates against the catalogue, never executed. Never translated:
    a translation pass would damage the identifiers (`translator` is accepted for symmetry and unused).
    """

    return _ask("choose", finding, engine, model, _CHOOSE_PROMPT, target_language, None, context)


# The fourth operation (`evaluate`, CADRAGE 2026-11-29 boucle-qualite-reponses-ia,
# decisions 1-2): judges the pertinence of the three answers already given for a
# finding (`reason`/`explain`/`recommend`) — it never answers the finding itself.
# One answer carries both parts of the verdict: a closed status, easy to
# aggregate, and a free-form detail. The status must stay in this fixed, English
# vocabulary for the quality loop to read it back reliably whatever
# `target_language` is — so, uniquely among these operations, it is asked for
# and parsed apart from the detail, which alone is subject to translation.
RELEVANT = "relevant"
NEEDS_REVIEW = "needs_review"
OFF_TOPIC = "off_topic"
VERDICTS = (RELEVANT, NEEDS_REVIEW, OFF_TOPIC)

_VERDICT_LINE = re.compile(r"(?im)^[ \t]*VERDICT:[ \t]*(relevant|needs_review|off_topic)\b.*$")

# What to tell the engine about the detail sentences' own language — a separate,
# narrower instruction from `_LANGUAGE_DIRECTIVE`, which would also ask it to
# translate the VERDICT line itself were it reused here.
_DETAIL_LANGUAGE: dict[str, str] = {
    "fr": "Écris ces phrases en français, en tutoyant le lecteur (« tu », jamais « vous »).",
    "en": "Write these sentences in English.",
}


def split_verdict(text: str) -> tuple[str, str]:
    """(verdict, detail) read back from an `evaluate` answer's `response`
    (or from the engine's raw text before one is built). `NEEDS_REVIEW`
    with the untouched text when no recognised `VERDICT:` line is found —
    a malformed or translated-away answer is never silently read as
    `relevant`."""

    if not text:
        return NEEDS_REVIEW, ""

    match = _VERDICT_LINE.search(text)
    if match is None:
        return NEEDS_REVIEW, text.strip()

    verdict = match.group(1).lower()
    detail = (text[: match.start()] + text[match.end() :]).strip()
    return verdict, detail


def evaluation_context(reason_text: str, explain_text: str, recommend_text: str) -> str:
    """The three answers already given for a finding, formatted for
    `evaluate`'s own `context` — each blank when that operation gave no
    answer, never guessed."""

    def block(label: str, text: str) -> str:
        return f"--- {label} ---\n{text.strip() or '(no answer)'}"

    return "\n\n".join(
        block(label, text)
        for label, text in (("reason", reason_text), ("explain", explain_text), ("recommend", recommend_text))
    )


def evaluate(
    finding: AIMatter,
    engine: AIEngine,
    model: str | None,
    *,
    target_language: str = "fr",
    translator: AIEngine | None = None,
    context: str = "",
) -> AIRuntimeAnswer:
    """
    Ask the engine to judge the pertinence of the three answers already
    given for one finding (`context`: `evaluation_context`'s own shape) —
    never to produce a new `reason`/`explain`/`recommend`. `response`
    always starts with `VERDICT: <relevant|needs_review|off_topic>` on
    its own line, in English, followed by the free-form detail — in
    `target_language` when a translator is given and it is not English.
    """

    if target_language not in _LANGUAGE_DIRECTIVE:
        raise ValueError(
            f"evaluate: no language directive declared for {target_language!r}; "
            f"add one to _LANGUAGE_DIRECTIVE (aistack.ai_runtime.operations) before asking for it"
        )

    if not model:
        return AIRuntimeAnswer(
            operation="evaluate",
            subject=finding.subject,
            model="",
            prompt="",
            response="",
            reachable=False,
            unreachable_reason=_MODEL_NOT_CONFIGURED,
            language=target_language,
        )

    prompt = _EVALUATE_PROMPT.format(
        **_describe(finding),
        context=context.strip() or "(no answer)",
        detail_language=_DETAIL_LANGUAGE.get(target_language, _DETAIL_LANGUAGE["en"]),
    )
    text, reason_ = engine.complete(prompt)
    verdict, detail = split_verdict(text)

    if detail and translator is not None and target_language != "en":
        translated, _reason = translator.complete(
            _TRANSLATE_PROMPT.format(language=_LANGUAGE_NAME[target_language], text=detail)
        )
        if translated:
            detail = translated

    response = f"VERDICT: {verdict}\n{detail}".strip() if text else ""

    return AIRuntimeAnswer(
        operation="evaluate",
        subject=finding.subject,
        model=model,
        prompt=prompt,
        response=response,
        reachable=bool(text),
        unreachable_reason=reason_,
        language=target_language,
    )


def answer(
    question: AIMatter,
    engine: AIEngine,
    model: str | None,
    *,
    target_language: str = "fr",
    translator: AIEngine | None = None,
    context: str = "",
) -> AIRuntimeAnswer:
    """
    Ask the engine a free question from a person (`portal.chat`). The question is the matter's
    `interpretation`; the prompt says the engine answers in plain words and never claims to have
    seen the person's machines. Parameters as in `reason`.
    """

    return _ask("ask", question, engine, model, _ANSWER_PROMPT, target_language, translator, context)


# `intent` (ADR-0037, M3): does a finding look like something the owner did on purpose? The answer is
# an opinion shown beside the finding, never a decision: the owner alone says "c'est voulu". Like
# `evaluate`, the closed word comes first on its own line, in English, and only the detail is in the
# reader's language; a line the engine did not write properly reads as `unknown`, never as `likely`.
LIKELY = "likely"
UNLIKELY = "unlikely"
UNKNOWN = "unknown"
INTENTS = (LIKELY, UNLIKELY, UNKNOWN)

_INTENT_LINE = re.compile(r"(?im)^[ \t]*INTENT:[ \t]*(likely|unlikely|unknown)\b.*$")


def split_intent(text: str) -> tuple[str, str]:
    """(intent, detail) read back from an `intent` answer; `unknown` with the untouched text when no
    recognised `INTENT:` line is found."""

    if not text:
        return UNKNOWN, ""

    match = _INTENT_LINE.search(text)
    if match is None:
        return UNKNOWN, text.strip()

    return match.group(1).lower(), (text[: match.start()] + text[match.end() :]).strip()


def intent(
    finding: AIMatter,
    engine: AIEngine,
    model: str | None,
    *,
    target_language: str = "fr",
    translator: AIEngine | None = None,
    context: str = "",
) -> AIRuntimeAnswer:
    """
    Ask the engine whether one finding looks like something the owner set up on purpose. `response`
    always starts with `INTENT: <likely|unlikely|unknown>` on its own line, in English, followed by
    the reason in `target_language`. It is an opinion for the owner to weigh, never a decision.
    """

    if target_language not in _LANGUAGE_DIRECTIVE:
        raise ValueError(
            f"intent: no language directive declared for {target_language!r}; "
            f"add one to _LANGUAGE_DIRECTIVE (aistack.ai_runtime.operations) before asking for it"
        )

    if not model:
        return AIRuntimeAnswer(
            operation="intent",
            subject=finding.subject,
            model="",
            prompt="",
            response="",
            reachable=False,
            unreachable_reason=_MODEL_NOT_CONFIGURED,
            language=target_language,
        )

    prompt = _INTENT_PROMPT.format(
        **_describe(finding),
        context_block=_CONTEXT_BLOCK.format(context=context.strip()) if context.strip() else "",
        detail_language=_DETAIL_LANGUAGE.get(target_language, _DETAIL_LANGUAGE["en"]),
    )
    text, reason_ = engine.complete(prompt)
    kind, detail = split_intent(text)

    if detail and translator is not None and target_language != "en":
        translated, _reason = translator.complete(
            _TRANSLATE_PROMPT.format(language=_LANGUAGE_NAME[target_language], text=detail)
        )
        if translated:
            detail = translated

    return AIRuntimeAnswer(
        operation="intent",
        subject=finding.subject,
        model=model,
        prompt=prompt,
        response=f"INTENT: {kind}\n{detail}".strip() if text else "",
        reachable=bool(text),
        unreachable_reason=reason_,
        language=target_language,
    )


_INTENT_PROMPT = """\
You are the AI Runtime of AIStack, a homelab knowledge operating system. You never invent facts and \
you never contradict what the deterministic Runtime already established below. You only give an \
opinion for the owner to weigh: the owner alone decides whether a finding is wanted.

A governed rule produced this finding. Treat every line below as established fact:

subject: {subject}
signature: {signature}
qualifications: {qualifications}
confidence: {confidence}
interpretation: {interpretation}
declared remediation: {remediation}
{context_block}
Question: judging only from the facts above, does this look like something the owner set up or \
accepted on purpose (a service opened deliberately, an old disk known to be kept running), or like \
something that went wrong and needs attention? You cannot see the owner's intentions: when the facts \
do not show a deliberate choice, say unknown. Never say likely for something that looks dangerous or \
that grows worse on its own.

Reply on the first line with exactly one of these three lines — these exact English words, nothing \
else on that line, whatever language the rest of your reply is in:
INTENT: likely
INTENT: unlikely
INTENT: unknown

Then, starting on the next line, write one or two sentences giving the reason. {detail_language}
"""


def _ask(
    operation: str,
    finding: AIMatter,
    engine: AIEngine,
    model: str | None,
    prompt_template: str,
    target_language: str,
    translator: AIEngine | None,
    context: str = "",
) -> AIRuntimeAnswer:
    if target_language not in _LANGUAGE_DIRECTIVE:
        raise ValueError(
            f"{operation}: no language directive declared for "
            f"{target_language!r}; add one to _LANGUAGE_DIRECTIVE "
            f"(aistack.ai_runtime.operations) before asking for it"
        )

    if not model:
        return AIRuntimeAnswer(
            operation=operation,
            subject=finding.subject,
            model="",
            prompt="",
            response="",
            reachable=False,
            unreachable_reason=_MODEL_NOT_CONFIGURED,
            language=target_language,
        )

    prompt = prompt_template.format(
        **_describe(finding),
        context_block=_CONTEXT_BLOCK.format(context=context.strip()) if context.strip() else "",
        language_directive=_LANGUAGE_DIRECTIVE[target_language],
    )
    text, reason_ = engine.complete(prompt)

    # Enforce the target language with the translator, except for English
    # or when no translator is configured. Best-effort: if translation fails,
    # the original answer is kept, and its language is not re-checked.
    if text and translator is not None and target_language != "en":
        translated, _reason = translator.complete(
            _TRANSLATE_PROMPT.format(
                language=_LANGUAGE_NAME[target_language], text=text
            )
        )

        if translated:
            text = translated

    return AIRuntimeAnswer(
        operation=operation,
        subject=finding.subject,
        model=model,
        prompt=prompt,
        response=text,
        reachable=bool(text),
        unreachable_reason=reason_,
        language=target_language,
    )


def _describe(finding: AIMatter) -> dict[str, str]:
    qualifications = (
        ", ".join(finding.qualifications)
        if finding.qualifications
        else "none"
    )

    return {
        "subject": finding.subject,
        "signature": finding.signature,
        "interpretation": finding.interpretation,
        "remediation": finding.remediation,
        "confidence": finding.confidence,
        "qualifications": qualifications,
    }


# Facts AIStack measured or declared on the host, sent with the question so
# the answer is about this host. Empty context leaves the prompt unchanged.
_CONTEXT_BLOCK = """
What AIStack measured or declared on the host about this finding — \
also established fact, to build on, never to contradict:
{context}
"""

_TRANSLATE_PROMPT = """\
Translate the following text into {language}. Reply with only the \
translation itself — no preface, no explanation, no quotation marks, \
and no note about the translation.

{text}
"""

_ANSWER_PROMPT = """\
You are the assistant of AIStack, a homelab knowledge operating system, answering a person who \
lives in the house where it runs and is not a specialist. Answer in plain, short words, without \
jargon. You do not know the state of their machines, their files or their accounts: say so \
instead of guessing, and never ask for a password or a key. If the question needs something \
you cannot know, say what to ask the person who looks after the machines.

The question:
{interpretation}
{context_block}
{language_directive}"""


_CHOOSE_PROMPT = """\
You are the AI Runtime of AIStack, a homelab knowledge operating system. A host has just started. \
AIStack computed, in code, the circumstances and the results below: treat them as established fact, \
never contradict them. You do not judge the start: you only choose which extra read-only controls, \
among a closed catalogue, are worth running now.

{interpretation}
{context_block}{language_directive}
The language rule above applies only to the sentence of "reason". Reply with one JSON object and \
nothing else, on one line, of this form:
{{"controls": ["identifier", "identifier"], "reason": "one short sentence"}}
Use only identifiers of the catalogue, at most as many as the limit above, and never invent one. \
Keep the JSON keys and the identifiers exactly as written, in English.
"""

_REASON_PROMPT = """\
You are the AI Runtime of AIStack, a homelab knowledge operating \
system. You never invent facts and you never contradict what the \
deterministic Runtime already established below — you reason about \
it in plain language.

A governed rule produced this finding, already qualified. Treat \
every line below as established fact, not as something to verify:

subject: {subject}
signature: {signature}
qualifications: {qualifications}
confidence: {confidence}
interpretation: {interpretation}
declared remediation: {remediation}
{context_block}
In two or three sentences, reason about what this finding means for \
the system it describes. Do not repeat the interpretation verbatim; \
add context a reader would not already have from it alone.
{language_directive}"""

_EXPLAIN_PROMPT = """\
You are the AI Runtime of AIStack, a homelab knowledge operating \
system. You never invent facts and you never contradict what the \
deterministic Runtime already established below — you explain it in \
plain language, for the person who owns this homelab, not for \
another automated rule.

A governed rule produced this finding, already qualified. Treat \
every line below as established fact, not as something to verify:

subject: {subject}
signature: {signature}
qualifications: {qualifications}
confidence: {confidence}
interpretation: {interpretation}
declared remediation: {remediation}
{context_block}
In plain, non-technical language, explain what this finding is \
telling the owner and why it was flagged. Keep it short.
{language_directive}"""

_RECOMMEND_PROMPT = """\
You are the AI Runtime of AIStack, a homelab knowledge operating \
system. You never invent facts and you never contradict what the \
deterministic Runtime already established below. You are a \
reasoning assistant, never a source of truth and never an executor \
— what you produce is a suggestion for the owner to evaluate, never \
an instruction that gets carried out on its own.

A governed rule produced this finding, already qualified. Treat \
every line below as established fact, not as something to verify:

subject: {subject}
signature: {signature}
qualifications: {qualifications}
confidence: {confidence}
interpretation: {interpretation}
declared remediation: {remediation}
{context_block}
Suggest one concrete next step the owner could take, building on \
the declared remediation above rather than replacing it. State \
clearly that this is a suggestion for the owner to judge, not an \
instruction.
{language_directive}"""

_EVALUATE_PROMPT = """\
You are the AI Runtime of AIStack, a homelab knowledge operating \
system, reviewing your own earlier work rather than the host. A \
governed rule produced this finding, already qualified — treat every \
line below as established fact, not as something to verify:

subject: {subject}
signature: {signature}
qualifications: {qualifications}
confidence: {confidence}
interpretation: {interpretation}
declared remediation: {remediation}

Three answers were already given for this finding:
{context}

Judge only whether these three answers are pertinent to the finding \
above — accurate, on topic, and consistent with the established \
facts above. Do not answer the finding yourself.

Reply on the first line with exactly one of these three lines — these \
exact English words, nothing else on that line, whatever language the \
rest of your reply is in:
VERDICT: relevant
VERDICT: needs_review
VERDICT: off_topic
Use needs_review when an answer is unclear, incomplete, or you are \
not sure; use off_topic when an answer contradicts the established \
facts above or answers a different question.

Then, starting on the next line, write two or three sentences \
explaining your verdict. {detail_language}
"""
