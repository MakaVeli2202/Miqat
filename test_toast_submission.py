"""Nonintrusive verification of the Windows toast submission path."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import prayer_calendar as calendar

class ToastSubmissionTest(unittest.TestCase):
    def test_submitted_and_rejected_results(self):
        class ImmediateThread:
            def __init__(self, *, target, **kwargs): self.target = target
            def start(self): self.target()
        for code, output, expected in ((0, b"MIQAT_TOAST_SUBMITTED", "submitted"),
                                        (1, b"", "Windows rejected the request")):
            results = []
            with self.subTest(expected=expected), patch.object(calendar.threading, "Thread", ImmediateThread), \
                 patch.object(calendar.subprocess, "run", return_value=SimpleNamespace(returncode=code, stdout=output)) as run:
                self.assertTrue(calendar.toast("Maghrib", "18:00", results.append))
                self.assertEqual(results, [expected])
                self.assertIn("-EncodedCommand", run.call_args.args[0])
