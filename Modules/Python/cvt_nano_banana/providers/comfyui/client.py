"""Talking to a ComfyUI server: send pictures, queue a workflow, wait for it, fetch the result."""

import hashlib
import http.client
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

LIMIT = 1800         # seconds for one image; other jobs in ComfyUI's queue count too
SILENCE = 60         # seconds it may give no answer before it counts as stopped
UPLOAD_FOLDER = "nano_banana"  # in ComfyUI's temp folder, which it empties when it starts

# No proxy: the server is this computer or one on the local network.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ComfyError(Exception):
    """Something to show the user."""


class Unreachable(ComfyError):
    slow = False  # no answer in time, as opposed to nobody there


class Client(object):
    def __init__(self, address):
        address = (address or "").strip().rstrip("/")
        self.address = address if "://" in address else "http://" + address

    def _send(self, path, data=None, content_type="application/json", timeout=30):
        try:
            request = urllib.request.Request(self.address + "/api" + path, data=data,
                                             headers={"Content-Type": content_type})
            with _OPENER.open(request, timeout=timeout) as reply:
                return reply.read()
        except urllib.error.HTTPError as e:
            raise ComfyError(explain_refusal(e.code, e.read()))
        except (OSError, http.client.HTTPException, ValueError) as e:  # URLError is an OSError; ValueError: a bad address
            reason = getattr(e, "reason", None) or e
            error = Unreachable("ComfyUI is not answering at %s. Start it, wait until it is ready, then try again "
                                "(%s)" % (self.address, reason))
            error.slow = isinstance(reason, socket.timeout)
            raise error

    def _json(self, reply):
        try:
            return json.loads(reply.decode("utf-8", "replace")) if reply.strip() else {}
        except ValueError:
            raise ComfyError("%s answers, but not like ComfyUI does. Check the address" % self.address)

    def get(self, path):
        return self._json(self._send(path))

    def post(self, path, body):
        return self._json(self._send(path, json.dumps(body).encode("utf-8")))

    def check(self):
        """Raises ComfyError unless ComfyUI answers."""
        if "system" not in self._json(self._send("/system_stats", timeout=3)):
            raise ComfyError("%s answers, but it is not ComfyUI. Check the address" % self.address)

    def problem(self):
        """Why it cannot be used now, or "". Slow is fine: it may be busy loading a model."""
        try:
            self.check()
        except ComfyError as e:
            return "" if getattr(e, "slow", False) else str(e)
        return ""

    def upload(self, data, mime):
        """Send a picture. Returns the name a Load Image node takes. The same picture has the same name,
        so ComfyUI need not read it again for the next variation."""
        name = hashlib.sha1(data).hexdigest()[:20] + (".jpg" if mime == "image/jpeg" else ".png")
        edge = uuid.uuid4().hex
        body = b""
        for field, value in (("type", "temp"), ("subfolder", UPLOAD_FOLDER), ("overwrite", "true")):
            body += ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (edge, field, value)).encode()
        body += ('--%s\r\nContent-Disposition: form-data; name="image"; filename="%s"\r\nContent-Type: %s\r\n\r\n'
                 % (edge, name, mime)).encode() + data + ("\r\n--%s--\r\n" % edge).encode()
        reply = self._json(self._send("/upload/image", body, "multipart/form-data; boundary=" + edge, 120))
        return "%s/%s [%s]" % (reply["subfolder"], reply["name"], reply["type"])

    def run(self, workflow, output, tick=None):
        """Queue a workflow and wait. Returns the pictures of its node `output` as [(bytes, mime)], or None
        when tick() said to stop."""
        job = self.post("/prompt", {"prompt": workflow, "client_id": uuid.uuid4().hex})["prompt_id"]
        started = heard = asked = time.time()
        while True:
            if tick is None:
                time.sleep(0.1)
            elif tick() is False:
                self.cancel(job)
                return None
            now = time.time()
            if now - asked < 0.4:
                continue
            asked = now
            try:
                entry = (self.get("/history/" + job) or {}).get(job)
                heard = time.time()
            except Unreachable:  # it can be slow to answer while it loads a model
                if time.time() - heard > SILENCE:
                    raise
                continue
            if entry:
                break
            if now - started > LIMIT:
                self.cancel(job)
                raise ComfyError("ComfyUI took longer than %d minutes" % (LIMIT // 60))
        status = entry.get("status") or {}
        if status.get("status_str") == "error":
            raise ComfyError(explain_failure(status))
        pictures = (entry.get("outputs") or {}).get(output, {}).get("images") or []
        return [(self._send("/view?" + urllib.parse.urlencode({k: p.get(k, "") for k in (
            "filename", "subfolder", "type")}), timeout=120), "image/png") for p in pictures]

    def free(self):
        """Have it let go of its models, in graphics and normal memory. It does so once nothing is running."""
        self._send("/free", b'{"unload_models": true, "free_memory": true}', timeout=5)

    def cancel(self, job):
        """Take our job out of the queue, or stop it if it is running. Never another job."""
        for path, body in (("/queue", {"delete": [job]}), ("/interrupt", {"prompt_id": job})):
            try:
                running = (self.get("/queue") or {}).get("queue_running") or []
                if path == "/interrupt" and job not in [item[1] for item in running]:
                    return  # an older ComfyUI ignores prompt_id and would stop whatever is running
                self.post(path, body)
            except ComfyError:
                pass


def explain_refusal(code, data):
    """Why ComfyUI refused a workflow, from its reply."""
    try:
        reply = json.loads(data.decode("utf-8", "replace"))
        for node in (reply.get("node_errors") or {}).values():
            for error in node.get("errors") or []:
                got = (error.get("extra_info") or {}).get("received_value")
                if error.get("type") == "value_not_in_list" and re.search(r"\.(safetensors|gguf|sft|pt|pth|ckpt)$",
                                                                         str(got)):
                    return ("ComfyUI does not have the model file %s (its %s node). Put it in ComfyUI's models "
                            "folder and restart ComfyUI" % (got, node.get("class_type")))
                return "ComfyUI refused the workflow: %s, %s: %s" % (
                    node.get("class_type"), error.get("message"), error.get("details"))
        return "ComfyUI refused the workflow: %s" % reply["error"]["message"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return "ComfyUI answered with HTTP %s" % code


def explain_failure(status):
    """Why a workflow stopped, from its history entry."""
    for kind, details in status.get("messages") or []:
        if kind == "execution_error":
            text = " ".join(str(details.get("exception_message", "")).split())
            if "out of memory" in text.lower() or "OutOfMemory" in str(details.get("exception_type")):
                return ("the graphics card ran out of memory. Close other programs that use it, or lower "
                        "Resolve's memory use, and try again")
            return "ComfyUI stopped in its %s node: %s" % (details.get("node_type"), text[:300])
        if kind == "execution_interrupted":
            return "it was stopped in ComfyUI"
    return "ComfyUI stopped without saying why"
