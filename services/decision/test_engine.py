"""Karar kurallarının birim testleri.  Çalıştırma: python -m unittest (services/decision içinde)"""
import unittest

from engine import DecisionEngine, window_sim_time

DECISION = {"queue_thresholds": {"medium": 8, "high": 15}, "hysteresis": 3,
            "consecutive_windows": 3, "min_control_interval": 60}
PLANS = {"default": "fixed", "options": ["fixed", "main_priority", "side_priority"]}


def metric(t, queue, main=None, side=0.0, plan=None, junction="J1"):  # t: simülasyon saniyesi
    m = {"run_id": "r1", "junction_id": junction, "sim_time": t, "avg_queue": queue,
         "avg_queue_main": queue if main is None else main, "avg_queue_side": side,
         "max_source_ts_ms": 1000}
    if plan:
        m["current_plan"] = plan
    return m


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.e = DecisionEngine(DECISION, PLANS)

    def feed(self, items):
        return [c for m in items for c in self.e.process(m, 2000)]

    def test_needs_consecutive_high_windows(self):
        cmds = self.feed([metric(10, 20), metric(20, 20)])
        self.assertEqual(cmds, [])
        cmds = self.feed([metric(30, 20)])
        self.assertEqual(len(cmds), 1)
        self.assertEqual(cmds[0]["new_plan"], "main_priority")
        self.assertEqual(cmds[0]["level"], "high")
        self.assertEqual(cmds[0]["source_ts_ms"], 1000)

    def test_interrupted_streak_restarts(self):
        cmds = self.feed([metric(10, 20), metric(20, 20), metric(30, 10), metric(40, 20), metric(50, 20)])
        self.assertEqual(cmds, [])

    def test_side_queue_selects_side_priority(self):
        cmds = self.feed([metric(t, 20, main=5, side=15) for t in (10, 20, 30)])
        self.assertEqual(cmds[0]["new_plan"], "side_priority")

    def test_hysteresis_keeps_high_until_below_margin(self):
        self.assertEqual(self.e.level_for(13, "high"), "high")    # 13 >= 15-3
        self.assertEqual(self.e.level_for(11, "high"), "medium")
        self.assertEqual(self.e.level_for(6, "medium"), "medium")  # 6 >= 8-3
        self.assertEqual(self.e.level_for(4, "medium"), "low")
        self.assertEqual(self.e.level_for(16, "low"), "high")      # yükselme anında

    def test_returns_to_default_after_low_streak_and_interval(self):
        self.feed([metric(t, 20) for t in (10, 20, 30)])                 # t=30 main_priority
        cmds = self.feed([metric(t, 2, plan="main_priority") for t in (40, 50, 60)])
        self.assertEqual(cmds, [])                                       # 60 s dolmadı
        cmds = self.feed([metric(90, 2, plan="main_priority")])
        self.assertEqual([c["new_plan"] for c in cmds], ["fixed"])

    def test_medium_keeps_current_plan(self):
        self.feed([metric(t, 20) for t in (10, 20, 30)])
        cmds = self.feed([metric(t, 10, plan="main_priority") for t in range(40, 300, 10)])
        self.assertEqual(cmds, [])

    def test_min_interval_blocks_direction_flip(self):
        self.feed([metric(t, 20, main=15, side=5) for t in (10, 20, 30)])
        cmds = self.feed([metric(40, 20, main=5, side=15, plan="main_priority")])
        self.assertEqual(cmds, [])
        cmds = self.feed([metric(90, 20, main=5, side=15, plan="main_priority")])
        self.assertEqual([c["new_plan"] for c in cmds], ["side_priority"])

    def test_duplicate_and_late_windows_ignored(self):
        self.feed([metric(10, 20), metric(20, 20)])
        cmds = self.feed([metric(20, 20), metric(15, 20)])
        self.assertEqual(cmds, [])

    def test_junctions_are_independent(self):
        cmds = self.feed([metric(t, 20, junction=j) for t in (10, 20, 30) for j in ("J1", "J2")])
        self.assertEqual(sorted(c["junction_id"] for c in cmds), ["J1", "J2"])

    def test_no_command_when_already_on_target(self):
        cmds = self.feed([metric(t, 20, plan="main_priority") for t in (10, 20, 30)])
        self.assertEqual(cmds, [])

    def test_window_time_formats(self):
        self.assertEqual(window_sim_time({"window_end": "1970-01-01T00:20:30.000Z"}), 1230)
        self.assertEqual(window_sim_time({"window_end": "1970-01-01 00:20:30"}), 1230)
        self.assertEqual(window_sim_time({"window_end": 1230000}), 1230)
        self.assertEqual(window_sim_time({"sim_time": 1230, "window_end": "x"}), 1230)
        self.assertIsNone(window_sim_time({}))


class BufferedEngineTest(unittest.TestCase):
    """Spark 'update' modu: pencereler yarım, tekrarlı ve sırasız gelir."""

    def setUp(self):
        cfg = {**DECISION, "finalize_margin_seconds": 30}
        self.e = DecisionEngine(cfg, PLANS, window_seconds=30)  # bitiş + 60 s'de tamamlanır

    def feed(self, items):
        return [c for m in items for c in self.e.process(m, 2000)]

    def test_window_waits_until_complete(self):
        self.feed([metric(10, 20)])
        self.assertIn(10, self.e.states[("r1", "J1")].pending)
        self.feed([metric(60, 0)])                       # 10 + 60 = 70'e ulaşılmadı
        self.assertEqual(self.e.states[("r1", "J1")].last_window, float("-inf"))
        self.feed([metric(70, 0)])
        self.assertEqual(self.e.states[("r1", "J1")].last_window, 10)

    def test_latest_update_of_window_is_used(self):
        # Pencereler önce düşük (yarım) değerle, sonra gerçek yüksek değerle gelir
        partial = [metric(t, 2) for t in (10, 20, 30)]
        full = [metric(t, 20) for t in (10, 20, 30)]
        cmds = self.feed(partial + full + [metric(90, 0)])  # 90: 10, 20, 30 tamamlanır
        self.assertEqual([c["new_plan"] for c in cmds], ["main_priority"])
        self.assertEqual(cmds[0]["sim_time"], 30)

    def test_out_of_order_windows_processed_in_order(self):
        cmds = self.feed([metric(30, 20), metric(10, 20), metric(20, 20), metric(90, 0)])
        self.assertEqual(len(cmds), 1)
        self.assertEqual(cmds[0]["sim_time"], 30)            # 3. ardışık yüksek pencere

    def test_late_update_after_finalize_ignored(self):
        self.feed([metric(10, 20), metric(70, 0)])
        self.assertEqual(self.e.states[("r1", "J1")].last_window, 10)
        self.feed([metric(10, 99)])
        self.assertNotIn(10, self.e.states[("r1", "J1")].pending)

    def test_runs_are_independent(self):
        # İkinci koşu simülasyon zamanında baştan başlar; ilk koşunun ilerlemesi onu engellemez
        self.feed([dict(metric(t, 20), run_id="r1") for t in range(10, 3610, 10)])
        cmds = self.feed([dict(metric(t, 20), run_id="r2") for t in (10, 20, 30, 90)])
        self.assertEqual([(c["run_id"], c["sim_time"]) for c in cmds], [("r2", 30)])

    def test_own_command_counts_as_current_plan(self):
        # Komut sonrası pencereler hâlâ eski planı bildirse de aynı komut tekrar gönderilmez
        cmds = self.feed([metric(t, 20, plan="fixed") for t in range(10, 400, 10)])
        self.assertEqual([c["new_plan"] for c in cmds], ["main_priority"])


if __name__ == "__main__":
    unittest.main()
