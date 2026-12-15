"""Kafka bağlantısı. KAFKA_ENABLED=0 iken aynı arayüzle hiçbir şey göndermeyen sürüm kullanılır
(SUMO tarafını Kafka olmadan denemek için)."""
import json
import logging

log = logging.getLogger("sumo_runner")


class KafkaBus:
    def __init__(self, bootstrap, topics, run_id):
        from confluent_kafka import Consumer, Producer  # Kafka'sız modda gerekmesin

        self.topics = topics
        self.producer = Producer({"bootstrap.servers": bootstrap, "linger.ms": 20})
        self.consumer = Consumer({
            "bootstrap.servers": bootstrap,
            "group.id": f"sumo-runner-{run_id}",   # her koşu kendi grubunu kullanır
            "auto.offset.reset": "latest",         # eski koşuların komutları okunmaz
            "enable.auto.commit": True,
        })
        self.consumer.subscribe([topics["commands"]])
        self.sent = 0

    def publish(self, topic_key, key, message):
        self.producer.produce(self.topics[topic_key], key=key,
                              value=json.dumps(message, ensure_ascii=False))
        self.producer.poll(0)
        self.sent += 1

    def poll_commands(self, max_messages=100):
        """Bekleyen komutları bloklamadan okur."""
        commands = []
        for msg in self.consumer.consume(num_messages=max_messages, timeout=0):
            if msg.error():
                log.warning("Kafka hatası: %s", msg.error())
                continue
            try:
                commands.append(json.loads(msg.value()))
            except ValueError:
                log.warning("Bozuk komut mesajı atlandı: %r", msg.value()[:200])
        return commands

    def close(self):
        self.producer.flush(10)
        self.consumer.close()


class NullBus:
    """Kafka'sız mod: mesajları sayar, komut gelmez."""

    def __init__(self):
        self.sent = 0
        self.pending = []   # testlerde komut enjekte etmek için

    def publish(self, topic_key, key, message):
        self.sent += 1

    def poll_commands(self, max_messages=100):
        out, self.pending = self.pending[:max_messages], self.pending[max_messages:]
        return out

    def close(self):
        pass
