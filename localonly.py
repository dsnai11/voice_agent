"""Is this request coming from Ria's own computer? Used for the pages that show customer data or play recordings.

Own computer = the loopback address (localhost) OR this computer's own network address (so https://<this PC's IP>:8443 opened on the SAME computer works).
A request from any other computer on the network is refused. The address in the browser's address bar (Host) must be one of these too,
so a web page on the internet cannot trick the browser into asking for the data.
"""
import socket
import time

LOOPBACK = {"127.0.0.1", "::1"}
_cache = [0.0, set()]


def own_addresses() -> set:
    """This computer's own network addresses (cached for a minute)."""
    if time.time() - _cache[0] < 60 and _cache[1]:
        return _cache[1]
    found = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            address = info[4][0]
            if "%" not in address:
                found.add(address)
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("10.255.255.255", 1))                 # nothing is sent: it only shows which address this computer would use
        found.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    found.discard("0.0.0.0")
    _cache[0], _cache[1] = time.time(), found
    return found


def is_this_pc(client: str, url_host: str, origin_host: str = None, own: set = None) -> bool:
    """client = the address the request came from; url_host = the host in the address bar; origin_host = the page that made the request, if any."""
    own = own_addresses() if own is None else set(own)
    names = LOOPBACK | {"localhost"} | own
    return bool(client in (LOOPBACK | own) and url_host in names and (not origin_host or origin_host in names))
