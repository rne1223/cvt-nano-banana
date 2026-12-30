"""Sending a request with Python's own urllib."""

import http.client
import json
import threading
import time
import urllib.error
import urllib.request


# Gemini request. Mac: curl, which ships with macOS and uses the system certificates (python.org's
# Python has none there until its certificate step is run). Windows: urllib, which uses Windows' own.


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is an error: following it would send the key's header to another address."""

    def redirect_request(self, *args, **kwargs):
        return None


def _post_urllib(url, key, body, tick=None, limit=400):
    """call_gemini's request with urllib. It runs on a thread, so tick() keeps the window alive; after a
    cancel or the time limit the thread is left to end by itself and its reply is ignored."""
    result, done = {}, threading.Event()

    def work():
        try:
            request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers={
                "Content-Type": "application/json", "x-goog-api-key": key})
            try:
                with urllib.request.build_opener(_NoRedirect).open(request, timeout=360) as reply:
                    result["data"] = reply.read()
            except urllib.error.HTTPError as e:  # Gemini says what is wrong in the body
                result["status"] = e.code
                result["data"] = e.read()
        except (OSError, http.client.HTTPException, ValueError) as e:  # URLError is an OSError
            result["error"] = "the request failed: %s" % (getattr(e, "reason", None) or e)
        except Exception as e:
            result["error"] = "the request failed: %r" % e
        finally:
            done.set()

    threading.Thread(target=work, daemon=True).start()
    started = time.time()
    # wait() also gives the thread time to run if Fusion's own Wait in tick() blocks Python.
    while not done.wait(0.05):
        if tick is not None and tick() is False:
            return None, "cancelled"
        if time.time() - started > limit:
            return None, "the request took too long"
    if "error" in result:
        return None, result["error"]
    try:
        response = json.loads(result["data"].decode("utf-8", "replace"))
    except ValueError:
        response = None
    status = result.get("status")
    if status and not (isinstance(response, dict) and "error" in response):
        return None, "the request failed: HTTP %d" % status
    if response is None:
        return None, "Gemini sent a reply that is not JSON"
    return response, ""
