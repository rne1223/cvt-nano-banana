"""Runs a job of workflow.py in a window that stays live, so its Cancel button works."""

import threading
import time

from ..providers.base import ImageResult
from ..workflow import Cancelled

POLL_MS = 200      # how often the window looks at the requests
POLL_SHARE = 0.15  # seconds of each look given to the requests' thread; the rest is for the window


def ask_in_thread(shared, provider, key, request, count):
    """Send the requests one after another on a thread (no Fusion calls in it), so the window
    stays live. Progress, replies and "finished" go into `shared`; shared["cancel"] stops them."""
    def work():
        try:
            for n in range(1, count + 1):
                started = time.time()

                def tick(n=n, started=started):
                    waited = time.time() - started
                    # No service says how far it is, so the bar creeps towards the end of each request.
                    share = 1 - 1 / (1 + waited / 45.0)
                    shared["fraction"] = 0.06 + 0.9 * ((n - 1) + share) / count
                    shared["text"] = "Image %d of %d: waiting for %s (%d s) ..." % (
                        n, count, provider.name, waited)
                    time.sleep(0.1)
                    return not shared["cancel"]

                shared["replies"].append(provider.generate(key, request, tick))
                if shared["cancel"]:
                    break
        except Exception as e:  # reported like a failed request
            shared["replies"].append(ImageResult(error="the request failed: %s" % e))
        finally:
            try:
                provider.finished()
            except Exception as e:  # the images are what counts
                print("%s: %s" % (provider.name, e))
            shared["finished"] = True

    thread = threading.Thread(target=work)
    thread.daemon = True
    thread.start()


class JobRunner(object):
    """One window's jobs, one at a time. progress(fraction, text) shows how far it is, and
    finish((ok, message)) is called once at the end of each job."""

    def __init__(self, ui, disp, progress, finish):
        self.progress, self.finish = progress, finish
        self.running = False
        self.shared = {"cancel": False}
        self.make = self.job = None
        self.first = ui.Timer({"ID": "NBStart", "Interval": 150, "SingleShot": True})
        self.poll = ui.Timer({"ID": "NBPoll", "Interval": POLL_MS, "SingleShot": False})
        disp.On.Timeout = self.on_timeout  # timers report to the dispatcher, not to the window

    def start(self, make):
        """make(progress, cancelled) gives the job. It starts a moment later, once the window is drawn."""
        self.shared = {"cancel": False, "finished": False, "replies": [], "fraction": 0.06, "text": ""}
        self.make, self.job, self.running = make, None, True
        self.first.Start()

    def cancel(self):
        self.shared["cancel"] = True
        if self.running:
            self.progress(self.shared.get("fraction", 0), "Cancelling ...")

    def stop(self):
        """The window is gone: stop the request and the timer."""
        self.shared["cancel"] = True
        try:
            self.poll.Stop()
        except Exception:
            pass

    def _end(self, result):
        self.running = False
        self.finish(result)

    def _advance(self, replies):
        """Run the job up to its requests, or to its end."""
        shared = self.shared
        try:
            if self.job is None:
                self.job = self.make(self.progress, lambda: shared["cancel"])
                asked = next(self.job)
            else:
                asked = self.job.send(replies)
        except StopIteration as stop:
            return self._end(stop.value or (False, "Nothing came back."))
        except Cancelled:
            return self._end((False, "Cancelled: nothing was changed."))
        except Exception as e:  # shown in the window, never lost
            return self._end((False, "Something went wrong: %s" % e))
        if shared["cancel"]:
            return self._end((False, "Cancelled: nothing was changed."))
        self.progress(0.06, "Sending to %s ..." % asked[0].name)
        ask_in_thread(shared, *asked)
        self.poll.Start()

    def on_timeout(self, ev):
        who = ev["who"] if ev else ""
        if not self.running:
            return
        if who == "NBStart" and self.job is None:
            self._advance(None)
        elif who == "NBPoll":
            shared = self.shared
            if shared["text"]:
                self.progress(shared["fraction"], "Cancelling ..." if shared["cancel"] else shared["text"])
            if not shared["finished"]:
                # Fusion's loop keeps Python to itself between events, so the requests' thread runs only
                # while this handler sleeps. Without it a big reply is read so slowly that it times out.
                time.sleep(POLL_SHARE)
            if shared["finished"]:
                self.poll.Stop()
                self._advance(list(shared["replies"]))
