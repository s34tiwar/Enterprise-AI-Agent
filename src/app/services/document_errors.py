"""Stable ingestion errors that do not expose document content."""


class DocumentIngestionError(Exception):
    pass


class UnsupportedDocumentFormatError(DocumentIngestionError):
    pass


class DocumentTooLargeError(DocumentIngestionError):
    pass


class EmptyDocumentError(DocumentIngestionError):
    pass


class MalformedDocumentError(DocumentIngestionError):
    pass


class DocumentPersistenceError(DocumentIngestionError):
    pass
