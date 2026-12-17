class WorkflowError(Exception):
    """The action is not allowed at this point in the workflow."""


class NotAllowedError(Exception):
    """The user's role does not allow the action."""


class InvalidCredentialsError(Exception):
    """The email, password, code or token is wrong."""


class AccountLockedError(Exception):
    """Too many wrong attempts."""


class TooManyRequestsError(Exception):
    """The user asked again too soon or too often."""


class InvalidInputError(Exception):
    """The link or file cannot be used."""


class FileTooLargeError(Exception):
    """The file is over the size limit."""


class NotFoundError(Exception):
    """The record does not exist in this company."""


class AIServiceError(Exception):
    """The AI model could not give a usable answer."""
