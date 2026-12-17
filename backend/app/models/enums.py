from enum import StrEnum


class UserRole(StrEnum):
    ALYGNR_TEAM = "alygnr_team"
    COMPANY_ADMIN = "company_admin"
    MEMBER = "member"


class SourceKind(StrEnum):
    LINK = "link"
    FILE = "file"


class SourceStatus(StrEnum):
    PENDING = "pending"
    READING = "reading"
    READ = "read"
    PARTLY_READ = "partly_read"
    FAILED = "failed"


class ContentStatus(StrEnum):
    READ = "read"
    SKIPPED = "skipped"


class ChatModule(StrEnum):
    FOUNDATION_BUILDER = "foundation_builder"


class Sender(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class MessageType(StrEnum):
    TEXT = "text"
    PROGRESS = "progress"
    QUESTION_SET = "question_set"
    ANSWER_SET = "answer_set"
    EVENT = "event"


class FoundationStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"


class BusinessType(StrEnum):
    B2B = "b2b"
    B2C = "b2c"


class SectionKey(StrEnum):
    POSITIONING = "positioning"
    VOICE = "voice"
    RULES = "rules"
    OFFERINGS = "offerings"
    PILLARS = "pillars"
    PROBLEMS = "problems"
    CUSTOMERS = "customers"
    DECISION = "decision"
    INDUSTRIES = "industries"
    PROOF = "proof"


class Verdict(StrEnum):
    STRONG = "strong"
    NEEDS_WORK = "needs_work"
    WEAK = "weak"


class FixStatus(StrEnum):
    OPEN = "open"
    ACCEPTED = "accepted"


class ItemBasis(StrEnum):
    SOURCE = "source"
    USER = "user"
    ANSWER = "answer"
    INFERRED = "inferred"


class BuildStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    APPROVED = "approved"


class BuildStep(StrEnum):
    SOURCES = "sources"
    ANALYSIS = "analysis"
    LINES = "lines"
    QUESTIONS = "questions"
    CONFIRM = "confirm"
    DONE = "done"


class StopReason(StrEnum):
    COMPLETE = "complete"
    SKIPPING = "skipping"
    STOPPED = "stopped"
    MAX_ROUNDS = "max_rounds"


class JobStatus(StrEnum):
    RUNNING = "running"
    FAILED = "failed"


class QuestionStatus(StrEnum):
    OPEN = "open"
    ANSWERED = "answered"
    NOT_SURE = "not_sure"
    SKIPPED = "skipped"


class ContradictionType(StrEnum):
    FACT = "fact"
    POLICY = "policy"
    AUDIENCE = "audience"
    WORDING = "wording"
    DUPLICATE = "duplicate"


class ContradictionStatus(StrEnum):
    OPEN = "open"
    NEEDS_YOUR_CALL = "needs_your_call"
    RESOLVED = "resolved"


class ContradictionResolution(StrEnum):
    KEEP_PICKED = "keep_picked"
    USE_OTHER = "use_other"
    BOTH_TRUE = "both_true"
    MERGED = "merged"
    KEPT_BOTH = "kept_both"
