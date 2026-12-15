"""Domain error shared by the Scenario 2, Scenario 5 and RAG modules."""


class ScenarioError(ValueError):
    """An expected, user-facing failure with a stable MCP error code."""

    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable
