"""Proxy IP handling and development entry point defaults."""
import unittest
from unittest.mock import patch

from starlette.requests import Request
from util import middleware


def request(peer, **headers):
    return Request({
        "type": "http",
        "client": (peer, 123),
        "headers": [(key.replace("_", "-").encode(), value.encode()) for key, value in headers.items()],
    })


class ServerDefaultsTest(unittest.TestCase):
    def test_direct_client_cannot_select_rate_limit_key(self):
        with patch.object(middleware, "CLIENT_IP_TRUSTED_PROXIES", {"127.0.0.1"}):
            self.assertEqual(middleware.get_real_ip(request(
                "192.0.2.1", x_real_ip="198.51.100.1", x_forwarded_for="198.51.100.2"
            )), "192.0.2.1")

    def test_trusted_proxy_header_must_contain_valid_ip(self):
        with patch.object(middleware, "CLIENT_IP_TRUSTED_PROXIES", {"127.0.0.1"}):
            self.assertEqual(middleware.get_real_ip(request(
                "127.0.0.1", x_real_ip="2001:0db8::1"
            )), "2001:db8::1")
            self.assertEqual(middleware.get_real_ip(request(
                "127.0.0.1", x_real_ip="invalid"
            )), "127.0.0.1")
