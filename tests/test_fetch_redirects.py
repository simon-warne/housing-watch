"""Offline checks through each GET function and urllib's normal redirect processing."""

import io
import urllib.error
import urllib.request
from email.message import Message
from urllib.response import addinfourl

import pytest

from housing_watch import bf, fv, heimstaden, sssb


@pytest.mark.parametrize(
    ("fetch", "url"),
    [
        (sssb.http_get, sssb.list_url()),
        (bf.bf_get, bf.LIST_URL),
        (fv.fv_get, fv.LIST_URL),
        (heimstaden.hs_get, heimstaden.LIST_URL),
    ],
)
@pytest.mark.parametrize("destination", ["https://example.invalid/", "/login"])
def test_fetch_stops_at_redirect(monkeypatch, fetch, url, destination):
    requests = []

    def respond(handler, connection, req, **kwargs):
        requests.append(req.full_url)
        if len(requests) > 1:
            pytest.fail("redirect caused an extra GET")
        headers = Message()
        headers["Location"] = destination
        resp = addinfourl(io.BytesIO(), headers, req.full_url, 302)
        resp.msg = "Found"
        return resp

    monkeypatch.setattr(urllib.request.HTTPSHandler, "do_open", respond)
    with pytest.raises(urllib.error.HTTPError) as err:
        fetch(url)
    assert err.value.code == 302
    assert requests == [url]
