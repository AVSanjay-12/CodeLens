from pathlib import Path

import pytest

from app.application.language_detector import LanguageDetector
from app.domain.enums import Language


@pytest.mark.parametrize(
    ("file_name", "expected_language"),
    [
        ("App.java", Language.JAVA),
        ("app.py", Language.PYTHON),
        ("app.js", Language.JAVASCRIPT),
        ("app.ts", Language.TYPESCRIPT),
        ("App.tsx", Language.TYPESCRIPT),
        ("main.go", Language.GO),
        ("main.cpp", Language.CPP),
        ("main.c", Language.C),
        ("main.h", Language.C_CPP_HEADER),
        ("schema.sql", Language.SQL),
        ("pom.xml", Language.XML),
        ("application.yaml", Language.YAML),
        ("application.yml", Language.YAML),
        ("package.json", Language.JSON),
    ],
)
def test_detect_returns_the_language_for_supported_extensions(
    file_name: str,
    expected_language: Language,
):
    assert LanguageDetector().detect(Path(file_name)) == expected_language


def test_detect_matches_extensions_case_insensitively():
    assert LanguageDetector().detect(Path("App.JAVA")) == Language.JAVA


@pytest.mark.parametrize("file_name", ["README.md", "Dockerfile"])
def test_detect_returns_none_for_an_unknown_extension(file_name: str):
    assert LanguageDetector().detect(Path(file_name)) is None
