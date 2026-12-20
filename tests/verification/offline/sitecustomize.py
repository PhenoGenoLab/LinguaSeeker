"""Disable outbound Python sockets during the offline Agent test suite."""

import ipaddress
import socket
import sys

_resolve = socket.getaddrinfo


def numeric_only(host, port, family=0, type=0, proto=0, flags=0):
    """Resolve literal IP addresses and the one public-address test fixture."""
    if host == "example.com":
        host = "93.184.216.34"
    return _resolve(host, port, family, type, proto, flags | socket.AI_NUMERICHOST)


def reject_outbound(event, args):
    """Permit local test setup while preventing real DNS and socket traffic."""
    if event == "socket.getaddrinfo":
        try:
            ipaddress.ip_address(args[0])
        except ValueError as exc:
            raise socket.gaierror("external name resolution disabled") from exc
    if event in {"socket.connect", "socket.gethostbyname", "socket.sendto", "socket.gethostbyaddr"}:
        raise OSError("outbound sockets disabled")


socket.getaddrinfo = numeric_only
sys.addaudithook(reject_outbound)
