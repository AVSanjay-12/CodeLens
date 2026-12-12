import pytest

from app.domain.repository_url import (
    InvalidRepositoryUrl,
    validate_repository_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/openai/openai-python",
        "https://github.com/openai/openai-python.git",
        "git@github.com:openai/openai-python.git",
        "ssh://git@gitlab.example.com/platform/service.git",
    ],
)
def test_accepts_supported_git_repository_urls(url: str):
    assert validate_repository_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "",
        " https://github.com/openai/openai-python",
        "https://github.com/openai/openai-python ",
        "https://github.com/openai/openai python",
        "file:///Users/example/project",
        "ftp://github.com/openai/openai-python",
        "https://github.com",
        "https://github.com/openai",
        "https://user:password@github.com/openai/openai-python",
        "https://github.com/openai/openai-python?ref=main",
        "https://github.com/openai/openai-python#readme",
        "git@github.com",
    ],
)
def test_rejects_invalid_repository_urls(url: str):
    with pytest.raises(InvalidRepositoryUrl):
        validate_repository_url(url)
