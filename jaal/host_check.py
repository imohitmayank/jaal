"""
Protect a dashboard served on the local machine from DNS rebinding.

A web page can point its own domain name to 127.0.0.1 and then talk to the dashboard as if it
was the same site. The browser still sends the domain name in the Host header, so refuse
the requests which do not use a local name.
"""
# import
import ipaddress
import re
import socket
from flask import request


def _is_loopback_name(name):
    """Is it localhost or a loopback ip address? (never does a DNS lookup)"""
    if name.lower() == 'localhost':
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def is_loopback_bind(host):
    """Will a server started on this host only listen on the loopback interface?"""
    if _is_loopback_name(host):
        return True
    try:
        # other spellings, like 127.1 or a name from the hosts file
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except (OSError, UnicodeError):
        return False
    return bool(addresses) and all(_is_loopback_name(x) for x in addresses)


def is_allowed_host_header(header, bind_host):
    """Does the Host header name the local machine, or the exact host given to plot()?"""
    match = re.fullmatch(r"(?:\[([^\[\]]+)\]|([^:\[\]]+))(?::[0-9]+)?", header)
    if match is None:
        return False
    name = match.group(1) or match.group(2)
    return _is_loopback_name(name) or name.lower() == bind_host.lower()


def add_host_check(server, bind_host):
    """Make the flask server answer 403 to the requests with any other Host header"""
    @server.before_request
    def check_host():
        if not is_allowed_host_header(request.headers.get('Host', ''), bind_host):
            return "Forbidden: unexpected Host header", 403
