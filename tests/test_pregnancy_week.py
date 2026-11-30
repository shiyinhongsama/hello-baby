from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from pregnancy_week import compute, render_alert  # noqa: E402

# 示例数据（与 profile 无关的独立基准）：末次月经 2026-04-20，2026-06-15 恰好是孕 8 周+0
LMP = "2026-04-20"
TODAY = dt.date(2026, 6, 15)


class PregnancyWeekTest(unittest.TestCase):
    def setUp(self) -> None:
        self.milestones = [
            {
                "id": "first_ultrasound",
                "name": "首次 B 超",
                "start": [6, 0],
                "end": [8, 6],
                "note": "测试",
            }
        ]

    def test_lmp_calculation(self) -> None:
        mom = {"pregnancy": {"lmp": LMP, "edd_method": "lmp"}}
        result = compute(mom, self.milestones, TODAY)
        self.assertEqual(result["ga"], "8周+0")
        self.assertEqual(result["edd"], "2027-01-25")
        self.assertTrue(result["is_new_week"])
        self.assertEqual(result["open_milestones"][0]["id"], "first_ultrasound")

    def test_ultrasound_edd_overrides_lmp_anchor(self) -> None:
        mom = {
            "pregnancy": {
                "lmp": LMP,
                "edd_method": "ultrasound",
                "edd": "2027-01-31",
            }
        }
        result = compute(mom, self.milestones, TODAY)
        self.assertEqual(result["ga"], "7周+1")
        self.assertEqual(result["edd_method_label"], "按B超")

    def test_completed_milestone_does_not_alert(self) -> None:
        milestones = [dict(self.milestones[0], done="2026-05-30")]
        mom = {"pregnancy": {"lmp": LMP}}
        result = compute(mom, milestones, dt.date(2026, 6, 1))
        self.assertEqual(result["alerts"], [])
        self.assertNotIn("首次 B 超", render_alert(result))


if __name__ == "__main__":
    unittest.main()
