"""Kavşak ölçümleri: her sinyalize kavşağın giriş şeritlerinden anlık göstergeler."""
from dataclasses import dataclass, field

import traci


@dataclass
class Junction:
    id: str
    name: str
    lanes: list = field(default_factory=list)       # kavşağa giren tüm şeritler
    side_lanes: set = field(default_factory=set)    # yan yön (önceliği düşük) şeritler


def load_junctions(net, junction_cfg):
    """config.yaml'daki kavşakları ağdan okur, giriş şeritlerini ana/yan diye ayırır.

    Ana yön: kavşağa giren kenarlar arasında yol önceliği en yüksek olanlar
    (sumo/build_tls.py ile aynı kural; planlardaki ana/yan ayrımıyla tutarlı).
    """
    junctions = []
    for j in junction_cfg:
        tls = net.getTLS(j["id"])
        lanes, prio = [], {}
        for in_lane, _, _ in tls.getConnections():
            lid = in_lane.getID()
            if lid not in prio:
                lanes.append(lid)
                prio[lid] = in_lane.getEdge().getPriority()
        top = max(prio.values())
        side = {lid for lid, p in prio.items() if p < top}
        junctions.append(Junction(id=j["id"], name=j["name"], lanes=lanes, side_lanes=side))
    return junctions


def measure(j: Junction):
    """Kavşağın giriş şeritlerindeki anlık durum.

    queue_len      duran (hızı < 0.1 m/s) araç sayısı
    queue_main/side  aynı değerin ana ve yan yöne ayrılmış hali (karar servisi hangi
                   yöne öncelik vereceğini buna göre seçer)
    mean_wait      şeritlerdeki araçların ortalama birikmiş bekleme süresi (s)
    mean_speed     araç sayısıyla ağırlıklı ortalama hız (m/s); araç yoksa hız limiti
    occupancy      şeritlerin ortalama doluluğu (0-100)
    vehicle_count  şeritlerdeki araç sayısı
    """
    queue_main = queue_side = vehicles = 0
    wait_sum = speed_sum = occ_sum = limit_sum = 0.0
    for lane in j.lanes:
        halting = traci.lane.getLastStepHaltingNumber(lane)
        n = traci.lane.getLastStepVehicleNumber(lane)
        if lane in j.side_lanes:
            queue_side += halting
        else:
            queue_main += halting
        vehicles += n
        wait_sum += traci.lane.getWaitingTime(lane)
        speed_sum += traci.lane.getLastStepMeanSpeed(lane) * n
        occ_sum += traci.lane.getLastStepOccupancy(lane)  # 0-1 arası
        limit_sum += traci.lane.getMaxSpeed(lane)
    k = len(j.lanes)
    return {
        "queue_len": queue_main + queue_side,
        "queue_main": queue_main,
        "queue_side": queue_side,
        "mean_wait": round(wait_sum / vehicles, 2) if vehicles else 0.0,
        "mean_speed": round(speed_sum / vehicles if vehicles else limit_sum / k, 2),
        "occupancy": round(100 * occ_sum / k, 2),
        "vehicle_count": vehicles,
    }
