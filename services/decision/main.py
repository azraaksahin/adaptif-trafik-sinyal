"""Karar servisi: Spark'ın ürettiği pencereli göstergelerden sinyal planı seçer.

Spark içinde kontrol YAPILMAZ; analiz ve kontrol katmanı ayrıdır.

Mantık (config.yaml -> decision):
  - Kuyruk uzunluğuna göre düzey: low / medium / high
  - Düzey düşerken 'hysteresis' kadar pay bırakılır (titremeyi önler)
  - 'high' en az 'consecutive_windows' ardışık pencere sürerse plan değiştirilir
  - İki değişiklik arasında en az 'min_control_interval' saniye beklenir

Girdi : 'junction-metrics'
Çıktı : 'signal-commands'
  { "run_id", "junction_id", "new_plan", "level", "sim_time",
    "source_ts_ms", "decision_ts_ms" }
"""

# TODO (Kişi A): eşik + hysteresis durum makinesi


def main() -> None:
    raise NotImplementedError("decision servisi henüz yazılmadı")


if __name__ == "__main__":
    main()
