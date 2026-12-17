from enum import Enum

class RepositoryStatus(str, Enum):
    PENDING = "PENDING"
    INDEXING = "INDEXING"
    READY = "READY"
    FAILED = "FAILED"
    REINDEXING = "REINDEXING"

class IndexingJobStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

class IndexingJobType(str, Enum):
    INITIAL = "INITIAL"
    REINDEX = "REINDEX"


class Language(str, Enum):
    JAVA = "JAVA"
    PYTHON = "PYTHON"
    JAVASCRIPT = "JAVASCRIPT"
    TYPESCRIPT = "TYPESCRIPT"
    GO = "GO"
    CPP = "CPP"
    C = "C"
    C_CPP_HEADER = "C_CPP_HEADER"
    SQL = "SQL"
    XML = "XML"
    YAML = "YAML"
    JSON = "JSON"
