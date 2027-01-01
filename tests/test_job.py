"""The runner behind both windows: progress, Cancel and failures, with timers fired by hand."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import nb  # noqa: E402


class Timer(object):
    def __init__(self, options):
        self.id, self.on = options["ID"], False

    def Start(self):
        self.on = True

    def Stop(self):
        self.on = False


class Ui(object):
    def __init__(self):
        self.timers = []

    def Timer(self, options):
        self.timers.append(Timer(options))
        return self.timers[-1]


class Dispatcher(object):
    class On(object):
        Timeout = None


class Service(object):
    name = "Test"

    def __init__(self, waits=0):
        self.waits, self.asked, self.stopped, self.ends = waits, 0, False, 0

    def finished(self):
        self.ends += 1

    def generate(self, key, request, tick=None):
        self.asked += 1
        until = time.time() + self.waits
        while time.time() < until:
            if tick() is False:
                self.stopped = True
                return nb.ImageResult(error="cancelled")
        return nb.ImageResult([(b"picture", "image/png")])


class Runner(unittest.TestCase):
    def setUp(self):
        self.ui, self.disp, self.shown, self.ended = Ui(), Dispatcher(), [], []
        self.runner = nb.JobRunner(self.ui, self.disp, lambda f, t: self.shown.append(t), self.ended.append)

    def job(self, service, count=1):
        def make(progress, cancelled):
            replies = yield service, "", None, count
            return True, " ".join(r.error or "made" for r in replies)
        return make

    def turn(self, times=1):
        for _ in range(times):
            for timer in self.ui.timers:
                if timer.on:
                    timer.on = timer.id == "NBPoll"
                    self.disp.On.Timeout({"who": timer.id})

    def run_out(self):
        until = time.time() + 5
        while self.runner.running and time.time() < until:
            self.turn()
        self.assertFalse(self.runner.running)

    def test_runs_twice(self):
        for _ in range(2):
            service = Service()
            self.runner.start(self.job(service, 2))
            self.run_out()
            self.assertEqual((service.asked, service.ends), (2, 1))
        self.assertEqual(self.ended, [(True, "made made")] * 2)
        self.assertFalse(any(t.on for t in self.ui.timers))

    def test_cancel_stops_the_request(self):
        service = Service(waits=60)
        self.runner.start(self.job(service, 3))
        self.turn(3)
        self.assertTrue(self.runner.running)
        self.runner.cancel()
        self.assertEqual(self.shown[-1], "Cancelling ...")
        self.run_out()
        self.assertTrue(service.stopped)
        self.assertEqual(service.ends, 1)
        self.assertEqual((service.asked, self.ended), (1, [(True, "cancelled")]))

    def test_cancel_before_sending(self):
        service = Service()
        self.runner.start(self.job(service))
        self.runner.cancel()
        self.run_out()
        self.assertEqual(service.asked, 0)
        self.assertEqual(self.ended, [(False, "Cancelled: nothing was changed.")])

    def test_failures_are_shown(self):
        def broken(progress, cancelled):
            raise ValueError("oh no")
            yield

        def refused(progress, cancelled):
            return False, "no key"
            yield

        class Bad(Service):
            def generate(self, *a):
                raise ValueError("bad")

            def finished(self):
                raise ValueError("this is only printed")

        for make, text in ((broken, "Something went wrong: oh no"), (refused, "no key")):
            self.runner.start(make)
            self.run_out()
            self.assertEqual(self.ended[-1], (False, text))
        self.runner.start(self.job(Bad()))
        self.run_out()
        self.assertEqual(self.ended[-1], (True, "the request failed: bad"))


if __name__ == "__main__":
    unittest.main()
