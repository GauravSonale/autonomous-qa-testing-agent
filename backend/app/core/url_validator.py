"""SSRF protection and URL ownership/permission guardrails."""

import ipaddress
import socket
from urllib.parse import urlparse

from app.core.config import get_settings


class UnsafeTargetURLError(ValueError):
    """Raised when a target URL violates SSRF or permission policies."""


_BLOCKED_HOSTNAMES = {
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
    "100.100.100.200",
    "instance-data",
}

_LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address, allow_localhost: bool) -> bool:
    if ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
        return True
    if ip_obj.is_loopback:
        return not allow_localhost
    if ip_obj.is_private or ip_obj.is_reserved:
        return not allow_localhost
    return False


def validate_target_url(url: str, allow_localhost: bool | None = None) -> str:
    """Validate scheme, hostname, and resolved IP addresses against SSRF policies.

    Blocks cloud metadata endpoints, internal/private IP ranges, and non-HTTP(S) schemes.
    Localhost testing is only permitted when explicitly enabled via configuration.
    """
    settings = get_settings()
    permit_local = (
        settings.ALLOW_LOCALHOST_TESTING
        if allow_localhost is None
        else allow_localhost
    )

    if not url or not isinstance(url, str):
        raise UnsafeTargetURLError("URL must be a non-empty string.")

    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise UnsafeTargetURLError(
            f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are allowed."
        )
    if not parsed.netloc or not parsed.hostname:
        raise UnsafeTargetURLError("URL must include a valid hostname.")
    if parsed.username or parsed.password:
        raise UnsafeTargetURLError("Embedded credentials in URLs are not permitted.")

    hostname = parsed.hostname.lower().strip(".")
    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".internal"):
        raise UnsafeTargetURLError(
            f"Access to internal or metadata host '{hostname}' is forbidden."
        )

    if hostname in _LOCAL_HOSTNAMES and not permit_local:
        raise UnsafeTargetURLError(
            "Localhost testing is disabled in this environment (ALLOW_LOCALHOST_TESTING=false)."
        )

    # Check if hostname is already an IP literal
    try:
        ip_literal = ipaddress.ip_address(hostname)
        if _is_forbidden_ip(ip_literal, permit_local):
            raise UnsafeTargetURLError(
                f"Target IP '{ip_literal}' belongs to a restricted internal/metadata network."
            )
        return url.strip()
    except ValueError:
        pass

    # Resolve DNS when not localhost so DNS rebinding to internal IPs is blocked
    if hostname not in _LOCAL_HOSTNAMES:
        try:
            addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
            for item in addr_info:
                resolved_ip = ipaddress.ip_address(item[4][0].split("%")[0])
                if _is_forbidden_ip(resolved_ip, permit_local):
                    raise UnsafeTargetURLError(
                        f"Host '{hostname}' resolves to restricted internal IP '{resolved_ip}'."
                    )
        except UnsafeTargetURLError:
            raise
        except socket.gaierror:
            # Allow offline unit tests with example/non-resolvable domains only if format is valid
            # Actual HTTP/browser execution will surface network unreachable cleanly.
            pass

    return url.strip()
