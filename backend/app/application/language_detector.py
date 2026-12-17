from pathlib import Path

from app.domain.enums import Language


class LanguageDetector:
    """Detect a supported file's language from its filename extension."""

    _LANGUAGE_BY_EXTENSION = {
        ".java": Language.JAVA,
        ".py": Language.PYTHON,
        ".js": Language.JAVASCRIPT,
        ".ts": Language.TYPESCRIPT,
        ".tsx": Language.TYPESCRIPT,
        ".go": Language.GO,
        ".cpp": Language.CPP,
        ".c": Language.C,
        ".h": Language.C_CPP_HEADER,
        ".sql": Language.SQL,
        ".xml": Language.XML,
        ".yaml": Language.YAML,
        ".yml": Language.YAML,
        ".json": Language.JSON,
    }

    def detect(self, path: Path) -> Language | None:
        """Return the language indicated by a path's extension, if known."""

        return self._LANGUAGE_BY_EXTENSION.get(path.suffix.lower())
