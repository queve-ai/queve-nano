"""The check against SSRF, with a resolver that gives the addresses of each case (without network)."""

import ipaddress
import socket

import pytest

from queve_common import addresses

NAMES = {"public.example": ["93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"],
         "mixed.example": ["93.184.216.34", "10.0.0.5"], "multicast.example": ["224.0.1.1"],
         "multicast6.example": ["ff0e::1"], "llm-chat-c": ["172.20.0.9"], "example.org": ["10.96.0.7"],
         "two-networks.example": ["10.96.0.7", "192.168.1.1"], "litellm": ["172.20.0.30"], "portal": ["172.20.0.5"],
         "nasty.example": ["169.254.169.254"]}


@pytest.fixture(autouse=True)
def resolver(monkeypatch):
    asked = []

    def getaddrinfo(host, port, *args, **kwargs):
        asked.append((host, port))
        if host in NAMES:
            found = NAMES[host]
        else:
            try:
                found = [str(ipaddress.ip_address(host.strip("[]")))]
            except ValueError:
                raise socket.gaierror(socket.EAI_NONAME, "Name or service not known") from None
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 0))
                for ip in found]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    return asked


# What anybody may write and is not a public address, however it is said: every check of queve refuses these.
NOT_PUBLIC = ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "[::1]", "[fd00::1]", "[fe80::1]", "0.0.0.0", "mixed.example",
              "100.64.0.1", "100.100.100.200",                              # the network that operators share, and a metadata there
              "[::ffff:10.0.0.1]", "[64:ff9b::a9fe:a9fe]", "[2002:a00:1::]",      # an IPv4 address inside an IPv6 one
              "224.0.0.1", "multicast.example", "multicast6.example", "255.255.255.255", "nasty.example"]
# And what is no address at all, which the resolver and the parser say with errors of their own.
NOT_READ = ["https://a..b/", "https://" + "a" * 64 + ".example/", "https://[x", "https://8.8.8.8:99999/", "https://public.example/\x01",
            "https://public.example/a b", "https:///path", "file:///etc/passwd", "", "https://u:p@public.example/", "https://public.example/#x"]


@pytest.mark.parametrize("host", NOT_PUBLIC)
def test_a_host_with_an_address_that_is_not_public_is_refused(host):
    with pytest.raises((addresses.NotPublic, addresses.Forbidden)):
        addresses.check_public_url(f"https://{host}/x")


@pytest.mark.parametrize("url", NOT_READ)
def test_what_cannot_be_read_as_an_address_is_refused_as_any_other(url):
    with pytest.raises((addresses.NotAllowed, addresses.Unresolved)):
        addresses.check_public_url(url, query=True)


def test_a_public_address_passes_with_those_that_its_name_gives():
    assert [str(ip) for ip in addresses.check_public_url("https://public.example/x")] == NAMES["public.example"]
    assert addresses.check_public_url("https://8.8.8.8:8443/x")
    assert addresses.check_public_url("https://public.example/x?token=1", query=True)
    with pytest.raises(addresses.NotAllowed):
        addresses.check_public_url("https://public.example/x?token=1")


def test_a_name_that_does_not_resolve():
    with pytest.raises(addresses.Unresolved, match="name not resolved: ") as refused:
        addresses.check_public_url("https://nowhere.invalid/")
    assert isinstance(refused.value.__cause__, socket.gaierror)


@pytest.mark.parametrize("url, message", [
    ("ftp://public.example/", "only http and https URLs"), ("https://public.example:8443/", "only ports 80 and 443"),
    ("http://public.example:443/", None), ("http://127.0.0.1/", "loopback"), ("https://public.example/a?b=c", None),
])
def test_a_url_as_the_extractor_of_the_web_search_checks_it(url, message):
    def check():
        return addresses.check_public_url(url, schemes=("http", "https"), ports=(80, 443), query=True)

    if message is None:
        assert check()
    else:
        with pytest.raises(addresses.Refused, match=message):
            check()


def test_a_request_goes_to_the_address_that_was_checked_with_the_name_of_who_was_asked():
    ip4, ip6 = addresses.check_public_url("https://public.example/x")
    assert addresses.pinned("https://public.example/x?a=1", ip4) == (
        "https://93.184.216.34/x?a=1", {"Host": "public.example"}, {"sni_hostname": "public.example"})
    assert addresses.pinned("https://public.example:8443/x", ip6)[:2] == (
        "https://[2606:2800:220:1:248:1893:25c8:1946]:8443/x", {"Host": "public.example:8443"})
    assert addresses.pinned("https://niño.example/", ip4)[1:] == ({"Host": "xn--nio-8ma.example"}, {"sni_hostname": "xn--nio-8ma.example"})


# -- The servers of models that the administration registers by their address ------------------------------------------------

NETWORKS, ALLOWED = addresses.allowed_networks("10.96.0.0/16, llm-chat-c 169.254.0.0/16")
NEVER = ["127.0.0.1", "169.254.169.254", "0.0.0.0", "224.0.1.1", "[::1]", "[fe80::1]", "[::ffff:169.254.169.254]",
         "[::ffff:127.0.0.1]", "[64:ff9b::a9fe:a9fe]", "[2002:7f00:1::]", "[fd00:ec2::254]", "100.100.100.200",
         "255.255.255.255", "nasty.example"]


@pytest.mark.parametrize("host", ["10.96.0.7", "example.org", "llm-chat-c"])
def test_an_address_of_the_networks_or_a_name_allowed_passes(host):
    assert addresses.check_internal_url(f"http://{host}:8000/v1", NETWORKS, ALLOWED)


@pytest.mark.parametrize("host", ["10.97.0.1", "8.8.8.8", "two-networks.example", "portal", "litellm"])
def test_an_address_outside_the_networks_is_refused_also_if_only_one_of_the_name_is(host):
    with pytest.raises(addresses.OutsideNetworks):
        addresses.check_internal_url(f"http://{host}:8000/v1", NETWORKS, ALLOWED)


@pytest.mark.parametrize("host", NEVER)
def test_the_loopback_and_the_metadata_never_pass_though_a_network_has_them(host):
    for check in (lambda u: addresses.check_internal_url(u, NETWORKS, ALLOWED | {host}),
                  lambda u: addresses.check_named_url(u, lambda h, found: False)):
        with pytest.raises(addresses.Forbidden):
            check(f"http://{host}/v1")
    with pytest.raises((addresses.Forbidden, addresses.NotPublic)):
        addresses.check_public_url(f"https://{host}/v1")


def test_a_named_address_passes_also_inside_but_not_a_piece():
    pieces = {"172.20.0.5"}

    def is_piece(host, found):
        return bool({str(ip) for ip in found} & pieces)
    assert [str(ip) for ip in addresses.check_named_url("http://litellm:4000", is_piece)] == ["172.20.0.30"]
    with pytest.raises(addresses.Piece):
        addresses.check_named_url("http://portal:8000", is_piece)
    with pytest.raises(addresses.Unresolved):
        addresses.check_named_url("http://nobody:8000", is_piece)


def test_a_public_address_is_https_and_every_one_of_the_name_is_public():
    assert addresses.check_public_url("https://public.example/v1")
    with pytest.raises(addresses.NotAllowed):
        addresses.check_public_url("http://public.example/v1")
    with pytest.raises(addresses.NotPublic):
        addresses.check_public_url("https://mixed.example/v1")


@pytest.mark.parametrize("url", ["ftp://example.org/", "http:///v1", "http://u:p@example.org/", "http://example.org/?a=1",
                                 "http://example.org/#x", "http://example.org:99999/", "http://[::1", "example.org"])
def test_what_is_not_a_plain_url_is_refused(url):
    with pytest.raises(addresses.NotAllowed):
        addresses.check_internal_url(url, NETWORKS, ALLOWED)


@pytest.mark.parametrize("text", ["10.96.0.0/33", "10.96", "a/b"])
def test_a_list_of_networks_that_is_not_one_is_refused(text):
    with pytest.raises(ValueError):
        addresses.allowed_networks(text)
