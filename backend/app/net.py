"""Outbound HTTP for agents. The address is resolved once, checked, and then connected to directly,
so a DNS answer cannot change between the check and the request (DNS rebinding)."""
import ipaddress
import socket
import time
from urllib.parse import urlsplit

import httpx

from .config import get_settings

PORTS = {80, 443}


class BlockedURL(ValueError):
    pass


def _resolve(host: str, port: int) -> list[str]:
    try:
        return [info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    except socket.gaierror as exc:
        raise BlockedURL(f"Could not resolve {host}") from exc


def public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = ip.ipv4_mapped or ip.sixtofour
        if embedded:
            ip = embedded
        elif ip in ipaddress.ip_network("64:ff9b::/96") or ip in ipaddress.ip_network("::/96"):
            return False
    return ip.is_global and not ip.is_multicast


def check_url(url: str) -> tuple[str, str, int]:
    """Returns (ip to connect to, host name, port) or raises BlockedURL."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise BlockedURL("Only http and https addresses are allowed")
    if parts.username or parts.password:
        raise BlockedURL("Addresses with a username or password are not allowed")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise BlockedURL("The address has no host name")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as exc:
        raise BlockedURL("Invalid port") from exc
    allowed_private = host in get_settings().allowed_private_hosts
    if port not in PORTS and not allowed_private:
        raise BlockedURL(f"Port {port} is not allowed")
    addresses = _resolve(host, port)
    if not addresses:
        raise BlockedURL(f"Could not resolve {host}")
    if not allowed_private and not all(public_ip(a) for a in addresses):
        raise BlockedURL(f"{host} points to a private or reserved address")
    return addresses[0], host, port


def request(method: str, url: str, *, body: str = "", headers: dict | None = None,
            timeout: float = 15, max_bytes: int = 200_000) -> dict:
    """One request, no redirects followed, response size capped."""
    ip, host, port = check_url(url)
    parts = urlsplit(url)
    netloc = f"[{ip}]" if ":" in ip else ip
    target = f"{parts.scheme}://{netloc}:{port}{parts.path or '/'}" + (f"?{parts.query}" if parts.query else "")
    sent = {k: v for k, v in (headers or {}).items() if k.lower() not in ("host", "content-length", "connection")}
    sent["Host"] = host if port in (80, 443) else f"{host}:{port}"
    sent["Accept-Encoding"] = "identity"
    deadline = time.monotonic() + timeout
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
            req = client.build_request(method, target, headers=sent, content=body.encode() or None,
                                       extensions={"sni_hostname": host})
            response = client.send(req, stream=True)
            data = bytearray()
            try:
                for chunk in response.iter_raw():
                    data += chunk
                    if len(data) > max_bytes or time.monotonic() > deadline:
                        break
            finally:
                response.close()
    except httpx.HTTPError as exc:
        raise ValueError(f"Request failed: {type(exc).__name__}") from exc
    return {"status": response.status_code, "content_type": response.headers.get("content-type", ""),
            "location": response.headers.get("location", ""), "truncated": len(data) > max_bytes,
            "body": bytes(data[:max_bytes]).decode("utf-8", "replace")}
