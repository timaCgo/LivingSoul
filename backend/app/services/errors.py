class ServiceError(Exception):
    """An expected failure with a message that is safe to show the user."""

    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(ServiceError):
    status_code = 404


class AINotConfiguredError(ServiceError):
    status_code = 503


class UpstreamError(ServiceError):
    status_code = 502
