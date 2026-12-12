import re
from urllib.parse import urlparse


class InvalidRepositoryUrl(ValueError):
    """Raised when a repository URL is not a supported Git remote."""


_SCP_STYLE_SSH_PATTERN = re.compile(
    r"^(?P<user>[^@/\s]+)@(?P<host>[^:/\s]+):"
    r"(?P<path>[^/\s]+/[^/\s]+(?:/[^/\s]+)*)$"
)


def validate_repository_url(url: str) -> str:
    """Validate and return a supported Git repository URL."""

    if not isinstance(url, str) or not url:
        raise InvalidRepositoryUrl("Repository URL is required.")

    if url != url.strip() or any(character.isspace() for character in url):
        raise InvalidRepositoryUrl(
            "Repository URL must not contain whitespace."
        )

    if _is_valid_scp_style_ssh_url(url):
        return url

    parsed_url = urlparse(url)

    if parsed_url.scheme not in {"http", "https", "ssh"}:
        raise InvalidRepositoryUrl(
            "Repository URL must use HTTP, HTTPS, or SSH."
        )

    if not parsed_url.hostname:
        raise InvalidRepositoryUrl(
            "Repository URL must include a host."
        )

    if parsed_url.query or parsed_url.fragment:
        raise InvalidRepositoryUrl(
            "Repository URL must not include a query string or fragment."
        )

    if parsed_url.scheme in {"http", "https"} and (
        parsed_url.username or parsed_url.password
    ):
        raise InvalidRepositoryUrl(
            "HTTP repository URLs must not include credentials."
        )

    if not _has_repository_path(parsed_url.path):
        raise InvalidRepositoryUrl(
            "Repository URL must include an owner and repository name."
        )

    return url


def _is_valid_scp_style_ssh_url(url: str) -> bool:
    """Return whether a URL uses the common user@host:path Git syntax."""

    return _SCP_STYLE_SSH_PATTERN.fullmatch(url) is not None


def _has_repository_path(path: str) -> bool:
    """Return whether a URL path has at least owner/repository segments."""

    path_parts = [part for part in path.split("/") if part]

    return len(path_parts) >= 2
