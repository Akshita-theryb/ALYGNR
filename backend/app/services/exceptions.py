class WorkflowError(Exception):
    """The action is not allowed at this point in the workflow."""


class NotAllowedError(Exception):
    """The user's role does not allow the action."""
