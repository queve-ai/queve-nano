"""The addresses that somebody else gives and queve asks (docs/design/software-architecture.md, 2.6): the name is resolved,
and what it gives is checked before each request and on every redirect, so that a URL cannot reach what is inside the
network. **One check of what is public,** for everybody who asks an address of anybody:

    check_public_url(url, schemes=…, ports=…, query=…) -> [ip, …]    every address of its name is public: the notices of a job,
                                                    the external stores, the import of a page, the web search, the servers
                                                    of models outside the network
    is_public(ip)                                   the same for an address: global, not multicast, not the metadata of a cloud,
                                                    nor an IPv6 one that carries an IPv4 one that is not
    pinned(url, ip) -> Pinned                       how to ask it to an address that was checked, and not to what the name says a
                                                    moment later: with the name in the Host and in the certificate

The servers of models that the administration registers (portal/jobs/serving/addresses.py) have two more rules: check_internal_url,
only inside the networks and the names that the environment gives, and check_named_url, whatever the administration writes but
the metadata of a cloud, the loopback and the pieces of queve.

Whatever is wrong with an address is Refused, also what cannot be read as one. The messages are in English, for the logs; a
piece that shows them gives its own.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Iterable
from typing import NamedTuple
from urllib.parse import urlsplit, urlunsplit


class Refused(Exception):
    """An address that is not fetched; the message says why."""


class NotAllowed(Refused):
    """A scheme or a port that is not allowed."""


class Unresolved(Refused):
    """The name does not resolve, or cannot be one (the error of the resolver is the cause)."""


class NotPublic(Refused):
    """An address of the name is not public."""


# -- The addresses inside the network (the servers of models that the administration registers) -------------------------

class Forbidden(Refused):
    """An address that nothing of queve asks: the loopback, the link-local ones (the metadata of a cloud)…"""


class OutsideNetworks(Refused):
    """An address of the name is outside the networks allowed."""


class Piece(Refused):
    """The address of a piece of queve."""


IP = ipaddress.IPv4Address | ipaddress.IPv6Address
Network = ipaddress.IPv4Network | ipaddress.IPv6Network
# The metadata services of the clouds that are not link-local (AWS over IPv6, Alibaba).
METADATA = frozenset(ipaddress.ip_address(a) for a in ("fd00:ec2::254", "100.100.100.200"))
NAT64 = ipaddress.ip_network("64:ff9b::/96")


def real(ip: IP) -> IP:
    """The IPv4 address that an IPv6 one carries (::ffff:169.254.169.254 reaches 169.254.169.254)."""
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        if ip.sixtofour is not None:
            return ip.sixtofour
        if ip in NAT64:
            return ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
    return ip


def addresses_of(host: str, port: int | None = None) -> list[IP]:
    """Every address of a name, without repeating. Unresolved if it has none."""
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError) as e:
        raise Unresolved(f"name not resolved: {e}") from e
    return list(dict.fromkeys(ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos))


def host_of(url: str, query: bool = False) -> tuple[str, int]:
    """The host and the port of an http or https URL without credentials nor fragment and, without `query`, without a query."""
    if any(ord(c) <= 32 or ord(c) == 127 for c in url):         # urlsplit takes some out, and a client does not
        raise NotAllowed("not a valid URL")
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError as e:
        raise NotAllowed("not a valid URL") from e
    if parts.scheme not in ("http", "https") or not host:
        raise NotAllowed("only http and https URLs")
    if parts.username is not None or parts.password is not None or parts.fragment or (parts.query and not query):
        raise NotAllowed("a URL without credentials, query nor fragment")
    return host, port or (443 if parts.scheme == "https" else 80)


def _usable(found: list[IP]) -> None:
    for ip in map(real, found):
        if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip.is_reserved \
                or ip in METADATA:
            raise Forbidden("loopback, link-local or multicast address")


def allowed_networks(text: str) -> tuple[tuple[Network, ...], frozenset[str]]:
    """The networks (CIDR) and the names of a list separated by commas or spaces: "10.96.0.0/16, llm-chat-a"."""
    networks, names = [], set()
    for entry in text.replace(",", " ").split():
        try:
            networks.append(ipaddress.ip_network(entry))
        except ValueError:
            if entry[:1].isdigit() or "/" in entry or ":" in entry:
                raise ValueError(f"{entry!r} is neither a network (10.96.0.0/16) nor a name") from None
            names.add(entry.lower())
    return tuple(networks), frozenset(names)


def is_public(ip: IP) -> bool:
    ip = real(ip)
    return ip.is_global and not ip.is_multicast and ip not in METADATA


def check_public_url(url: str, *, schemes: Iterable[str] = ("https",), ports: Iterable[int] | None = None,
                     query: bool = False) -> list[IP]:
    """A URL whose every address is public, with one of `schemes` and, if they are given, on one of `ports`. Its addresses."""
    host, port = host_of(url, query)
    if urlsplit(url).scheme not in tuple(schemes):
        raise NotAllowed("only https URLs outside the network")
    if ports is not None and port not in set(ports):
        raise NotAllowed(f"only ports {' and '.join(str(p) for p in ports)}")
    found = addresses_of(host, port)
    _usable(found)
    if not all(map(is_public, found)):
        raise NotPublic("private or reserved address")
    return found


class Pinned(NamedTuple):
    """A request to one address, for httpx: `url` with the address, `headers` with its Host and the `extensions` with the
    name that its certificate has to be of. Without the proxies of the environment (trust_env=False): they would resolve it."""
    url: str
    headers: dict[str, str]
    extensions: dict[str, str]


def pinned(url: str, ip: IP) -> Pinned:
    parts = urlsplit(url)
    port = f":{parts.port}" if parts.port else ""
    host = parts.hostname or ""
    name = host if ":" in host else host.encode("idna").decode()          # «ni\u00f1o.example», as a resolver and a server know it
    return Pinned(urlunsplit((parts.scheme, (f"[{ip}]" if ip.version == 6 else str(ip)) + port, parts.path, parts.query, "")),
                  {"Host": (f"[{host}]" if ":" in host else name) + port}, {"sni_hostname": name})


def check_internal_url(url: str, networks: Iterable[Network], names: Iterable[str] = ()) -> list[IP]:
    """An http or https URL whose host is one of `names`, or whose every address is inside one of `networks`; never the
    loopback nor a link-local address, though a network has it. Its addresses."""
    host, port = host_of(url)
    found = addresses_of(host, port)
    _usable(found)
    if host.lower().rstrip(".") not in set(names):
        networks = tuple(networks)
        for ip in map(real, found):
            if not any(ip.version == n.version and ip in n for n in networks):
                raise OutsideNetworks("an address outside the networks allowed")
    return found


def check_named_url(url: str, is_piece: Callable[[str, list[IP]], bool]) -> list[IP]:
    """An http or https URL to any address, also an internal one, but the loopback, a link-local one and what `is_piece`
    (the host and its addresses) says that is a piece of queve. Its addresses."""
    host, port = host_of(url)
    found = addresses_of(host, port)
    _usable(found)
    if is_piece(host.lower().rstrip("."), found):
        raise Piece("the address of a piece of queve")
    return found
