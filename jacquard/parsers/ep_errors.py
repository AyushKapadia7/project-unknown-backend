"""Exception types for EP file import."""


class EpImportError(Exception):
    """Raised when an EP file cannot be parsed into a valid design.

    The message always describes the specific structural problem
    (file size, divisibility, etc.) so the caller can report it clearly.
    """
