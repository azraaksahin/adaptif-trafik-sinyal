"""Karar mantığı: Kafka'dan bağımsız, her kavşak için bir durum makinesi.

Her pencere için (config.yaml -> decision):
  1. Düzey: ortalama kuyruğa göre low / medium / high.
     Düzey yükselirken eşik aynen uygulanır; düşerken eşiğin 'hysteresis' kadar altına
     inilmesi gerekir (eşik çevresinde titremeyi önler).
  2. Hedef plan:
     - 'high' en az 'consecutive_windows' ardışık pencere sürerse, kuyruğu daha uzun olan
       yöne öncelik veren plan (ana yön -> main_priority, yan yön -> side_priority)
     - 'low' en az 'consecutive_windows' ardışık pencere sürerse varsayılan plan (fixed)
     - 'medium' iken mevcut plan korunur (iki plan arasındaki tampon bölge)
  3. Hedef plan mevcut plandan farklıysa ve aynı kavşakta son değişiklikten bu yana en az
     'min_control_interval' simülasyon saniyesi geçtiyse komut üretilir.

Pencere tamponu (Spark'ın 'update' çıktı modu için):
  Spark bir pencereyi verisi tamamlanmadan, her mikro-yığında güncelleyerek tekrar tekrar ve
  sırasız gönderebilir. Bu yüzden her pencerenin en son gelen hali saklanır ve pencere ancak
  tamamlandığı kesinleşince işlenir: aynı koşu ve kavşaktan, bitişi
  'pencere bitişi + window_seconds + finalize_margin_seconds' anına ulaşan bir pencere
  görüldüğünde. Tamamlanan pencereler zaman sırasıyla işlenir; sonradan gelen güncellemeleri
  yok sayılır. Bekleme koşu başına ayrı tutulduğu için ardışık koşular birbirini etkilemez.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

LEVELS = ["low", "medium", "high"]


def window_sim_time(metric) -> Optional[float]:
    """Pencerenin bitiş anını simülasyon saniyesi olarak döndürür.

    Spark pencereleri sim_time'dan üretilen zaman damgasıyla kurar. Kabul edilen biçimler:
      sim_time   sayı, saniye (varsa öncelikli)
      window_end ISO metin (1970-01-01T00:20:30Z) ya da sayı, milisaniye (epoch ms)
    """
    for key, scale in (("sim_time", 1), ("window_end", 1000)):
        value = metric.get(key)
        if value is None:
            continue
        if isinstance(value, (int, float)):
            return float(value) / scale
        text = str(value).replace("Z", "+00:00").replace(" ", "T")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    return None


@dataclass
class JunctionState:
    level: str = "low"
    high_streak: int = 0
    low_streak: int = 0
    plan: Optional[str] = None
    last_change: float = float("-inf")
    last_window: float = float("-inf")   # en son işlenen (tamamlanmış) pencerenin bitişi
    pending: dict = field(default_factory=dict)  # pencere bitişi -> en son gelen ölçüm


class DecisionEngine:
    def __init__(self, decision_cfg, plans_cfg, window_seconds=0):
        """window_seconds: Spark pencere uzunluğu (config.yaml -> spark.window_seconds).
        0 verilirse pencereler beklemeden, geldiği anda işlenir (her pencere bir kez ve
        tamamlanmış geliyorsa, ör. Spark 'append' modu)."""
        self.finalize_after = (float(window_seconds) + float(decision_cfg.get("finalize_margin_seconds", 0))
                               if window_seconds else 0.0)
        self.medium = float(decision_cfg["queue_thresholds"]["medium"])
        self.high = float(decision_cfg["queue_thresholds"]["high"])
        self.hysteresis = float(decision_cfg["hysteresis"])
        self.needed = int(decision_cfg["consecutive_windows"])
        self.min_interval = float(decision_cfg["min_control_interval"])
        self.default_plan = plans_cfg["default"]
        self.plans = set(plans_cfg["options"])
        self.states = {}  # (run_id, junction_id) -> JunctionState

    def level_for(self, queue, previous):
        """Hysteresis'li düzey: yükselme eşikte, düşme eşiğin 'hysteresis' altında."""
        raw = "high" if queue >= self.high else "medium" if queue >= self.medium else "low"
        if LEVELS.index(raw) >= LEVELS.index(previous):
            return raw
        # Düşüş: önceki düzeyin eşiğinin yeterince altına inilmedikçe düzey korunur
        threshold = self.high if previous == "high" else self.medium
        if queue >= threshold - self.hysteresis:
            return previous
        return raw

    def priority_plan(self, metric):
        main = float(metric.get("avg_queue_main", 0) or 0)
        side = float(metric.get("avg_queue_side", 0) or 0)
        return "side_priority" if side > main else "main_priority"

    def process(self, metric, now_ms):
        """Bir pencere ölçümünü alır; tamamlanan pencerelerden çıkan komutların listesini döndürür."""
        sim_time = window_sim_time(metric)
        if sim_time is None or "avg_queue" not in metric:
            return []
        key = (metric.get("run_id", ""), metric.get("junction_id", ""))
        st = self.states.setdefault(key, JunctionState())
        if sim_time <= st.last_window:
            return []  # zaten işlenmiş pencerenin geç gelen güncellemesi
        st.pending[sim_time] = metric  # aynı pencerenin önceki halinin yerine geçer

        newest = max(st.pending)
        ready = sorted(t for t in st.pending if t + self.finalize_after <= newest)
        commands = []
        for t in ready:
            command = self._decide(key, st, st.pending.pop(t), t, now_ms)
            if command:
                commands.append(command)
        return commands

    def _decide(self, key, st, metric, sim_time, now_ms):
        """Tamamlanmış tek bir pencere için durum makinesini işletir."""
        st.last_window = sim_time

        st.level = self.level_for(float(metric["avg_queue"]), st.level)
        st.high_streak = st.high_streak + 1 if st.level == "high" else 0
        st.low_streak = st.low_streak + 1 if st.level == "low" else 0

        # Komutları yalnızca bu servis verir: önceden komut verildiyse o plan esas alınır
        # (pencere tamponu yüzünden pencerelerdeki current_plan komutun gerisinde kalabilir).
        # Henüz komut yoksa SUMO'nun bildirdiği plan kullanılır.
        current = st.plan or metric.get("current_plan") or self.default_plan
        if st.high_streak >= self.needed:
            target = self.priority_plan(metric)
        elif st.low_streak >= self.needed:
            target = self.default_plan
        else:
            target = current

        if target == current or target not in self.plans:
            return None
        if sim_time - st.last_change < self.min_interval:
            return None

        st.plan = target
        st.last_change = sim_time
        return {
            "run_id": key[0],
            "junction_id": key[1],
            "new_plan": target,
            "old_plan": current,
            "level": st.level,
            "sim_time": sim_time,
            "source_ts_ms": int(metric.get("max_source_ts_ms") or now_ms),
            "decision_ts_ms": now_ms,
            "avg_queue": float(metric["avg_queue"]),
        }
