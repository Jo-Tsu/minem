"""Exercise the release state machine without network or credential access."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from minem import miaoda


class PublishTest(unittest.TestCase):
    def test_snapshot_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(miaoda, "run") as run, \
                patch.object(miaoda.sys, "platform", "darwin"), patch.object(miaoda.subprocess, "run") as prompt:
            prompt.return_value.returncode = 0
            root = Path(tmp)
            entry = root / "site" / "index.html"
            entry.parent.mkdir()
            entry.write_text("demo")

            def request(action, **kwargs):
                return miaoda.request(root, tmp, dict(action=action, **kwargs), lambda: (entry, "Demo", 2))

            def finish():
                for _ in range(100):
                    state = request("status")
                    if state["phase"] != "busy":
                        return state
                    time.sleep(0.01)
                self.fail("timeout")

            request("prepare", scope="keep")
            ready = finish()
            self.assertEqual(ready["phase"], "ready")
            with self.assertRaises(ValueError):
                request("publish", token="wrong")
            entry.write_text("changed")
            request("publish", token=ready["token"])
            self.assertEqual(finish()["phase"], "failed")
            self.assertEqual(run.call_count, 1)
            request("prepare", scope="tenant")
            token = finish()["token"]
            request("publish", token=token)
            self.assertEqual(finish()["phase"], "done")
            self.assertFalse(run.call_args.args[-1])
            with self.assertRaises(ValueError):
                request("publish", token=token)
            task = request("start", scope="keep")
            result = finish()
            self.assertEqual(result["phase"], "done")
            self.assertEqual(result["taskId"], task["taskId"])
            self.assertEqual([call.args[-1] for call in run.call_args_list[-2:]], [True, False])
            miaoda.JOBS.clear()
            self.assertEqual(request("status")["taskId"], task["taskId"])
