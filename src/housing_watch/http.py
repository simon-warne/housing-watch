"""One request per allowed listing URL, even if the source redirects."""

import urllib.request


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # urllib raises HTTPError for the original response


open_without_redirects = urllib.request.build_opener(_NoRedirects()).open
